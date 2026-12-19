import copy
import json
import subprocess
import zipfile
from pathlib import Path

import pytest
from spotipy.exceptions import SpotifyException

from app.backup import SnapshotError, create_snapshot, upload_with_rclone, verify_snapshot
from app.retry_utils import retry_request
from app.spotify_api_services import get_user_playlists
from app.spotify_restore import apply_restore_plan
from tests.test_backup import _database


def test_pagination_collects_every_page_and_rejects_missing_page():
    class Client:
        def _get(self, *args, **kwargs):
            return {"items": [{"id": "one"}], "next": "next"}

        def next(self, page):
            return {"items": [{"id": "two"}], "next": None}

    client = Client()
    assert [p["id"] for p in get_user_playlists(client)] == ["one", "two"]
    client.next = lambda _: None
    with pytest.raises(RuntimeError, match="incomplete"):
        get_user_playlists(client)


def test_retry_honors_full_retry_after(monkeypatch):
    waits = []
    monkeypatch.setattr("app.retry_utils._sleep_with_jitter", waits.append)
    calls = []

    def read():
        calls.append(1)
        if len(calls) == 1:
            raise SpotifyException(429, -1, "rate limit", headers={"Retry-After": "120"})
        return "ok"

    assert retry_request(read)() == "ok"
    assert waits == [120]


def test_recovery_persists_uncertain_write_and_never_retries():
    calls = []
    checkpoints = []

    class Client:
        def _post(self, path, payload):
            calls.append(path)
            if path == "me/playlists":
                return {"id": "created"}
            raise TimeoutError("uncertain outcome")

    plan = {"playlists": [{"name": "Recovery", "uris": ["spotify:track:one"]}]}
    with pytest.raises(TimeoutError):
        apply_restore_plan(
            Client(), plan, checkpoint=lambda rows: checkpoints.append(copy.deepcopy(rows))
        )
    assert calls == ["me/playlists", "playlists/created/items"]
    assert checkpoints[-1][0]["restored_spotify_id"] == "created"
    assert checkpoints[-1][0]["pending_offset"] == 0


def test_rejected_snapshot_never_publishes_or_prunes(tmp_path, monkeypatch):
    db = tmp_path / "data.db"
    _database(db)
    directory = tmp_path / "snapshots"
    previous = create_snapshot(db, directory)

    def fail(_):
        raise SnapshotError("injected verification failure")

    monkeypatch.setattr("app.backup.verify_snapshot", fail)
    with pytest.raises(SnapshotError):
        create_snapshot(db, directory, retention=1)
    assert list(directory.iterdir()) == [previous]


def test_archive_extra_members_rejected(tmp_path):
    db = tmp_path / "data.db"
    _database(db)
    archive = create_snapshot(db, tmp_path / "snapshots")
    with zipfile.ZipFile(archive, "a") as file:
        file.writestr("../outside", "bad")
    with pytest.raises(SnapshotError, match="members"):
        verify_snapshot(archive)


def test_cloud_same_size_wrong_content_rejected(tmp_path, monkeypatch):
    db = tmp_path / "data.db"
    _database(db)
    snapshot = create_snapshot(db, tmp_path / "snapshots")

    def fake_run(command, **kwargs):
        if command[1] == "lsjson":
            return subprocess.CompletedProcess(
                command, 0, stdout=json.dumps([{"Size": snapshot.stat().st_size}])
            )
        if command[2].startswith("gdrive:"):
            Path(command[3]).write_bytes(b"X" * snapshot.stat().st_size)
        return subprocess.CompletedProcess(command, 0, stdout="")

    monkeypatch.setattr("app.backup.subprocess.run", fake_run)
    with pytest.raises(SnapshotError, match="checksum"):
        upload_with_rclone(snapshot, "gdrive:test")


def test_failed_reverification_marks_snapshot_untrusted(vault):
    vault.submit("backup", background=False)
    snapshot = vault.snapshots()[0]
    Path(snapshot["path"]).write_bytes(b"corrupted")
    job = vault.submit("verify", {"snapshot_id": snapshot["id"]}, background=False)
    assert job["status"] == "failed"
    assert vault.snapshot(snapshot["id"])["local_status"] == "failed"
