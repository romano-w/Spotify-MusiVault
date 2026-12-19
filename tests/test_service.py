import copy
import sqlite3
import time

import pytest
from filelock import FileLock

from app.auth import AuthRequired
from app.backup import load_reconstruction
from app.data_access import SpotifyDataStorage
from app.database import DatabaseManager, use_database
from app.service import Busy, Vault, compare_snapshots


class FakeSpotify:
    def current_user(self):
        return {"id": "listener", "display_name": "Test listener"}

    def _get(self, path, **kwargs):
        if path == "me/playlists":
            return {
                "items": [{"id": "p1", "name": "Test playlist", "owner": {"id": "listener"}}],
                "next": None,
            }
        if path == "playlists/p1/items":
            return {
                "items": [
                    {
                        "item": {
                            "id": "t1",
                            "name": "Test song",
                            "uri": "spotify:track:t1",
                            "type": "track",
                        }
                    }
                ]
                * 2,
                "next": None,
            }
        raise AssertionError(path)

    def current_user_saved_tracks(self, **kwargs):
        return {"items": [], "next": None}

    def current_user_top_tracks(self, **kwargs):
        return {"items": []}

    def current_user_top_artists(self, **kwargs):
        return {"items": []}

    def current_user_followed_artists(self, **kwargs):
        return {"artists": {"items": [], "next": None}}


def test_successful_staged_sync_preserves_duplicates(vault, monkeypatch):
    monkeypatch.setattr(vault.auth, "client", lambda **kwargs: FakeSpotify())
    job = vault.submit("sync", background=False)
    assert job["status"] == "succeeded", job
    doc = load_reconstruction(vault.snapshots()[0]["path"])
    assert len(doc["playlists"][0]["items"]) == 2
    assert vault.state.get("account", "owner")["spotify_id"] == "listener"


def test_failed_liked_collection_keeps_published_library(vault, monkeypatch):
    fake = FakeSpotify()
    monkeypatch.setattr(vault.auth, "client", lambda **kwargs: fake)
    assert vault.submit("sync", background=False)["status"] == "succeeded"
    before = vault.database.read_bytes()

    def fail(**kwargs):
        raise RuntimeError("Network lost")

    monkeypatch.setattr(fake, "current_user_saved_tracks", fail)
    result = vault.submit("sync", background=False)
    assert result["status"] == "failed"
    assert "incomplete" in result["error"]
    assert vault.database.read_bytes() == before
    assert len(vault.snapshots()) == 1


def test_empty_liked_collection_clears_old_inventory(vault, monkeypatch):
    with use_database(DatabaseManager(f"sqlite:///{vault.database}")):
        SpotifyDataStorage.store_user_data({"id": "listener"})
        SpotifyDataStorage.store_track_data({"id": "old", "name": "Old song"})
        SpotifyDataStorage.store_user_saved_tracks("listener", [{"track": {"id": "old"}}])
    monkeypatch.setattr(vault.auth, "client", lambda **kwargs: FakeSpotify())
    assert vault.submit("sync", background=False)["status"] == "succeeded"
    with sqlite3.connect(vault.database) as db:
        assert db.execute("SELECT COUNT(*) FROM saved_tracks").fetchone()[0] == 0


def test_overlap_and_restart_recovery(vault, config):
    with FileLock(vault.lock_path):
        with pytest.raises(Busy):
            vault.submit("backup")
    job = vault.state.create("job", kind="restore", status="running")
    Vault(config)
    assert vault.state.get("job", job["id"])["status"] == "interrupted"


def test_cloud_failure_preserves_local_snapshot(vault, monkeypatch):
    vault.config["MUSIVAULT_CLOUD_REMOTE"] = "gdrive:test"

    def fail(*args):
        raise RuntimeError("offline")

    monkeypatch.setattr("app.service.upload_with_rclone", fail)
    job = vault.submit("backup", background=False)
    assert job["status"] == "warning"
    assert job["result"]["local"] == "verified"
    assert vault.snapshots()[0]["cloud_status"] == "failed"


def test_account_binding_and_refresh(vault, monkeypatch):
    vault.auth.bind({"id": "one", "display_name": "One"})
    with pytest.raises(RuntimeError, match="different"):
        vault.auth.bind({"id": "two", "display_name": "Two"})
    vault.auth.save(
        {
            "access_token": "old",
            "refresh_token": "refresh",
            "expires_at": 1,
            "scope": "user-library-read",
        }
    )

    class OAuth:
        def refresh_access_token(self, token):
            assert token == "refresh"
            return {"access_token": "new", "expires_at": time.time() + 3600}

    monkeypatch.setattr(vault.auth, "oauth", lambda *args: OAuth())
    assert vault.auth.token() == "new"
    assert vault.auth.read()["refresh_token"] == "refresh"
    with pytest.raises(AuthRequired):
        vault.auth.token(restore=True)


def test_restore_plan_claim_is_single_use(vault):
    plan = vault.state.create("plan", plan={"playlists": []}, job_id=None)
    vault.state.claim_plan(plan["id"], "job-one")
    with pytest.raises(ValueError, match="already"):
        vault.state.claim_plan(plan["id"], "job-two")


def test_compare_duplicate_order_and_metadata():
    before = {
        "playlists": [
            {
                "spotify_id": "p",
                "name": "Before",
                "items": [{"uri": "a"}, {"uri": "b"}, {"uri": "a"}],
            }
        ],
        "saved_tracks": [],
    }
    after = copy.deepcopy(before)
    after["playlists"][0].update(name="After", items=[{"uri": "a"}, {"uri": "a"}, {"uri": "b"}])
    result = compare_snapshots(before, after)
    assert result["changed_playlists"][0]["items_changed"]
    assert result["changed_playlists"][0]["metadata_fields"] == ["name"]


def test_migration_preserves_legacy_data(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE legacy_marker (value TEXT)")
        db.execute("INSERT INTO legacy_marker VALUES ('preserve')")
    manager = DatabaseManager(f"sqlite:///{path}")
    manager.create_tables()
    assert len(list(tmp_path.glob("*.bak"))) == 1
    manager.create_tables()
    assert len(list(tmp_path.glob("*.bak"))) == 1
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT value FROM legacy_marker").fetchone()[0] == "preserve"
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
    manager.engine.dispose()


def test_profile_only_legacy_diagnostics_do_not_bind_vault(vault, config):
    with sqlite3.connect(vault.database) as db:
        db.execute("INSERT INTO users (id,display_name) VALUES ('test-one','Test User')")
        db.execute("INSERT INTO users (id,display_name) VALUES ('test-two','Another Test User')")
    reopened = Vault(config)
    assert reopened.state.get("account", "owner") is None


def test_startup_removes_stale_sync_staging(vault, config):
    stale = vault.state.directory / "tmpstale"
    stale.mkdir()
    (stale / "library.db").write_bytes(b"x" * 10)
    (stale / "library.db-journal").write_bytes(b"x")
    unrelated = vault.state.directory / "tmpkeep"
    unrelated.mkdir()
    (unrelated / "notes.txt").write_text("not ours")
    Vault(config)
    assert not stale.exists()
    assert unrelated.exists()


def test_startup_keeps_staging_while_an_operation_runs(vault, config):
    active = vault.state.directory / "tmpactive"
    active.mkdir()
    (active / "library.db").write_bytes(b"x")
    with FileLock(vault.lock_path):
        Vault(config)
    assert active.exists()
