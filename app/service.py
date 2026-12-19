"""Shared jobs and recovery services for the browser and CLI."""

import json
import shutil
import sqlite3
import tempfile
import threading
import uuid
from contextlib import closing
from pathlib import Path

from filelock import FileLock, Timeout

from app.auth import AuthRequired, AuthService
from app.backup import (
    copy_to_folder,
    create_snapshot,
    load_reconstruction,
    prune_folder_snapshots,
    upload_with_rclone,
    verify_snapshot,
)
from app.database import DatabaseManager, use_database
from app.state import State, now


class Busy(RuntimeError):
    pass


class Vault:
    def __init__(self, config):
        self.config = config
        self.state = State(config["MUSIVAULT_STATE_DIR"])
        self.database = Path(config["MUSIVAULT_DATABASE_PATH"])
        self.backups = Path(config["MUSIVAULT_BACKUP_DIR"])
        self.backups.mkdir(parents=True, exist_ok=True)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = str(self.database) + ".operation.lock"
        self.auth = AuthService(config, self.state)
        # Migration and interruption detection must never race another process's job.
        try:
            with FileLock(self.lock_path, timeout=0):
                manager = DatabaseManager(f"sqlite:///{self.database}")
                try:
                    manager.create_tables()
                finally:
                    manager.engine.dispose()
                self.recover_interrupted()
                self._remove_stale_staging()
                self._adopt_legacy_account()
        except Timeout:
            pass

    def _adopt_legacy_account(self):
        if self.state.get("account", "owner"):
            return
        with closing(sqlite3.connect(self.database)) as db:
            ids = [
                row[0]
                for row in db.execute("SELECT DISTINCT account_user_id FROM playlist_captures")
            ]
            if not ids:
                # Historical diagnostic scripts inserted profile-only test users. They
                # do not establish vault ownership; use actual library memberships.
                ids = [
                    row[0]
                    for row in db.execute(
                        "SELECT user_id FROM saved_tracks UNION SELECT user_id FROM user_top_tracks "
                        "UNION SELECT user_id FROM user_top_artists UNION SELECT user_id FROM user_followed_artists "
                        "UNION SELECT owner_id FROM playlists WHERE owner_id IS NOT NULL"
                    )
                ]
            if len(ids) == 1:
                row = db.execute("SELECT display_name FROM users WHERE id=?", (ids[0],)).fetchone()
                self.state.bind_account({"id": ids[0], "display_name": row[0] or ids[0]})
            elif len(ids) > 1:
                raise RuntimeError(
                    "Existing database contains multiple accounts; choose a separate database path for this personal vault."
                )

    def _remove_stale_staging(self):
        """Delete staging copies left by a sync that was killed (e.g. by sleep or power loss).

        Only called while holding the operation lock, so no sync can be using them.
        """
        for path in self.state.directory.glob("tmp*"):
            # A sync staging folder holds only library.db and its SQLite side files.
            if path.is_dir() and all(f.name.startswith("library.db") for f in path.iterdir()):
                shutil.rmtree(path, ignore_errors=True)

    def recover_interrupted(self):
        for job in self.state.list("job"):
            if job["status"] in ("queued", "running"):
                self.state.update(
                    "job",
                    job["id"],
                    status="interrupted",
                    finished_at=now(),
                    error="The previous process stopped. Review recovery results before retrying.",
                )

    def submit(self, kind, payload=None, background=True):
        # Hold a non-thread-local lock across submission and worker execution.
        lock = FileLock(self.lock_path, timeout=0, thread_local=False)
        try:
            lock.acquire()
        except Timeout as exc:
            raise Busy("Another MusiVault operation is running.") from exc
        try:
            self.recover_interrupted()
            job = self.state.create(
                "job",
                kind=kind,
                status="queued",
                phase="queued",
                current=0,
                total=0,
                warnings=[],
                result=None,
                source=(payload or {}).get("source", "web"),
            )
            if kind == "restore":
                self.state.claim_plan(payload["plan_id"], job["id"])
            if background:
                threading.Thread(
                    target=self._execute, args=(job, payload or {}, lock), daemon=True
                ).start()
                return job
            self._execute(job, payload or {}, lock)
            return self.state.get("job", job["id"])
        except Exception:
            if "job" in locals():
                self.state.update(
                    "job",
                    job["id"],
                    status="failed",
                    error="Operation could not be submitted.",
                    finished_at=now(),
                )
            lock.release()
            raise

    def _execute(self, job, payload, lock):
        identifier = job["id"]

        def progress(phase, current=0, total=0):
            self.state.update("job", identifier, phase=phase, current=current, total=total)

        try:
            self.state.update("job", identifier, status="running", started_at=now())
            if job["kind"] == "sync":
                result = self.sync(progress)
            elif job["kind"] == "backup":
                result = self.backup(progress)
            elif job["kind"] == "upload":
                snapshot = self.snapshot(payload["snapshot_id"])
                progress("cloud upload")
                result = self.upload(snapshot)
            elif job["kind"] == "verify":
                snapshot = self.snapshot(payload["snapshot_id"])
                progress("verifying")
                try:
                    result = verify_snapshot(snapshot["path"])
                except Exception:
                    self.state.update("snapshot", snapshot["id"], local_status="failed")
                    raise
                self.state.update(
                    "snapshot", snapshot["id"], verified_at=now(), local_status="verified"
                )
            elif job["kind"] == "restore":
                result = self.restore(payload["plan_id"], identifier, progress)
            else:
                raise ValueError("Unknown operation.")
            warnings = result.get("warnings", []) if isinstance(result, dict) else []
            self.state.update(
                "job",
                identifier,
                status="warning" if warnings else "succeeded",
                phase="complete",
                finished_at=now(),
                result=result,
                warnings=warnings,
            )
        except Exception as exc:
            # Do not persist raw HTTP responses or credentials in diagnostics.
            message = (
                str(exc)
                if isinstance(exc, AuthRequired | ValueError | Busy)
                else "Operation failed. Check connection, permissions, available disk space, and any recovery results before retrying."
            )
            self.state.update(
                "job",
                identifier,
                status="failed",
                finished_at=now(),
                error=message,
                error_type=type(exc).__name__,
            )
        finally:
            lock.release()

    def sync(self, progress):
        from app.data_collector import SpotifyDataCollector

        client = self.auth.client()
        self.auth.bind(client.current_user())
        with tempfile.TemporaryDirectory(dir=self.state.directory) as directory:
            staged = Path(directory) / "library.db"
            # Clone current data so optional statistics failures retain the last available data.
            with (
                closing(sqlite3.connect(self.database)) as source,
                closing(sqlite3.connect(staged)) as target,
            ):
                source.backup(target)
            manager = DatabaseManager(f"sqlite:///{staged}")
            try:
                with use_database(manager):
                    report = SpotifyDataCollector(client, progress).collect_all_user_data()
                if not report.get("success") or not report.get("reconstructable"):
                    raise ValueError(
                        "Required library collection was incomplete. Your previous library and backups are intact."
                    )
                progress("publishing library")
                # SQLite backup commits the replacement as a transaction, without renaming an open Windows file.
                with (
                    closing(sqlite3.connect(staged)) as source,
                    closing(sqlite3.connect(self.database, timeout=30)) as target,
                ):
                    source.backup(target)
            finally:
                manager.engine.dispose()
        result = self.backup(progress)
        if report.get("total_errors"):
            result.setdefault("warnings", []).append(
                "Some optional metadata/statistics could not refresh; previously collected data may be shown."
            )
        return result

    def backup(self, progress):
        progress("creating verified snapshot")
        path = create_snapshot(
            self.database, self.backups, retention=self.config["MUSIVAULT_RETENTION"]
        )
        snapshot = self.register_snapshot(path)
        result = {
            "snapshot_id": snapshot["id"],
            "local": "verified",
            "cloud": "not configured",
            "warnings": [],
        }
        if self.cloud_configured:
            progress("cloud upload")
            try:
                self.upload(snapshot)
                result["cloud"] = "verified"
            except Exception:
                result["cloud"] = "failed"
                result["warnings"].append(
                    "Local backup is verified. Cloud upload failed; retry it from Backups."
                )
        return result

    @property
    def cloud_configured(self):
        return bool(self.config["MUSIVAULT_CLOUD_FOLDER"] or self.config["MUSIVAULT_CLOUD_REMOTE"])

    def upload(self, snapshot):
        folder = self.config["MUSIVAULT_CLOUD_FOLDER"]
        remote = self.config["MUSIVAULT_CLOUD_REMOTE"]
        if not folder and not remote:
            raise ValueError(
                "Set MUSIVAULT_CLOUD_FOLDER (or an rclone MUSIVAULT_CLOUD_REMOTE) first."
            )
        try:
            if folder:
                path = str(copy_to_folder(snapshot["path"], folder))
            else:
                path = upload_with_rclone(snapshot["path"], remote)
        except Exception:
            self.state.update("snapshot", snapshot["id"], cloud_status="failed")
            raise
        self.state.update(
            "snapshot", snapshot["id"], cloud_status="verified", cloud_path=path, uploaded_at=now()
        )
        result = {"snapshot_id": snapshot["id"], "cloud": "verified"}
        if folder:
            result["cloud_pruned"] = self._prune_cloud_folder(folder)
        return result

    def _prune_cloud_folder(self, folder):
        """Keep the newest cloud copies; record which snapshots lost theirs."""
        removed = {
            str(p) for p in prune_folder_snapshots(folder, self.config["MUSIVAULT_CLOUD_RETENTION"])
        }
        for entry in self.state.list("snapshot"):
            if entry.get("cloud_path") in removed:
                self.state.update("snapshot", entry["id"], cloud_status="pruned")
        return len(removed)

    def register_snapshot(self, path):
        path = Path(path).resolve()
        manifest = verify_snapshot(path)
        for entry in self.state.list("snapshot"):
            if entry["path"] == str(path):
                return entry
        return self.state.create(
            "snapshot",
            id=uuid.uuid5(uuid.NAMESPACE_URL, path.as_uri()).hex,
            path=str(path),
            name=path.name,
            captured_at=manifest["created_at"],
            counts=manifest["counts"],
            size=path.stat().st_size,
            verified_at=now(),
            local_status="verified",
            cloud_status="not uploaded",
        )

    def snapshots(self):
        known = {entry["path"] for entry in self.state.list("snapshot")}
        for path in self.backups.glob("musivault-*.zip"):
            if str(path.resolve()) not in known:
                try:
                    self.register_snapshot(path)
                except Exception:
                    pass
        return [entry for entry in self.state.list("snapshot") if Path(entry["path"]).is_file()]

    def snapshot(self, identifier):
        entry = self.state.get("snapshot", identifier)
        if not entry or not Path(entry["path"]).is_file():
            raise ValueError("Snapshot not found or already pruned.")
        return entry

    def preview(self, identifier, selected=None, collaborative=False):
        from app.spotify_restore import build_restore_plan

        snapshot = self.snapshot(identifier)
        document = load_reconstruction(snapshot["path"])
        plan = build_restore_plan(document, include_collaborative=collaborative)
        if selected is not None:
            if not isinstance(selected, list) or not selected:
                raise ValueError("Select at least one playlist.")
            plan["playlists"] = [p for p in plan["playlists"] if p["source_spotify_id"] in selected]
        if not plan["playlists"]:
            raise ValueError("No eligible playlists in this selection.")
        plan["counts"] = {
            "playlists": len(plan["playlists"]),
            "items": sum(len(p["uris"]) for p in plan["playlists"]),
            "skipped_items": sum(len(p["skipped_items"]) for p in plan["playlists"]),
        }
        return self.state.create("plan", snapshot_id=identifier, plan=plan, job_id=None)

    def restore(self, plan_id, job_id, progress):
        from app.spotify_restore import apply_restore_plan

        record = self.state.get("plan", plan_id)
        verify_snapshot(self.snapshot(record["snapshot_id"])["path"])
        client = self.auth.client(restore=True)
        self.auth.bind(client.current_user())

        def checkpoint(results):
            self.state.update("job", job_id, result={"playlists": results})

        return {
            "playlists": apply_restore_plan(
                client, record["plan"], checkpoint=checkpoint, progress=progress
            )
        }


def compare_snapshots(left, right):
    """Compare actual ordered entries; duplicates remain significant."""
    before = {p["spotify_id"]: p for p in left["playlists"]}
    after = {p["spotify_id"]: p for p in right["playlists"]}
    changed = []
    for key in before.keys() & after.keys():
        a, b = before[key], after[key]
        fields = [
            field
            for field in ("name", "description", "public", "collaborative")
            if a.get(field) != b.get(field)
        ]

        def sequence(p):
            return [(i.get("uri"), i.get("name"), i.get("is_local")) for i in p["items"]]

        if fields or sequence(a) != sequence(b):
            changed.append(
                {
                    "id": key,
                    "name": b["name"],
                    "metadata_fields": fields,
                    "items_changed": sequence(a) != sequence(b),
                    "before_items": a["items"],
                    "after_items": b["items"],
                }
            )

    def saved(doc):
        return {
            i.get("spotify_id") or i.get("uri") or json.dumps(i, sort_keys=True): i
            for i in doc.get("saved_tracks", [])
        }

    def describe(tracks, keys):
        entries = [{"id": key, "name": str(tracks[key].get("name") or key)} for key in keys]
        return sorted(entries, key=lambda e: (e["name"].casefold(), e["id"]))

    old_saved, new_saved = saved(left), saved(right)
    return {
        "added_playlists": sorted((after[k]["name"] or "") for k in after.keys() - before.keys()),
        "removed_playlists": sorted(
            (before[k]["name"] or "") for k in before.keys() - after.keys()
        ),
        "changed_playlists": sorted(changed, key=lambda p: (p["name"] or "").casefold()),
        "added_liked_songs": describe(new_saved, new_saved.keys() - old_saved.keys()),
        "removed_liked_songs": describe(old_saved, old_saved.keys() - new_saved.keys()),
    }
