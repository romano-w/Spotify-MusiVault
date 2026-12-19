import os

import pytest

from app.backup import SnapshotError, copy_to_folder, create_snapshot, prune_folder_snapshots
from app.settings import settings
from tests.test_backup import _database


@pytest.fixture
def snapshot(tmp_path):
    database = tmp_path / "library.db"
    _database(database)
    return create_snapshot(database, tmp_path / "local")


def test_copy_matches_source_and_leaves_no_temp_files(snapshot, tmp_path):
    folder = tmp_path / "Drive" / "MusiVault Backups"
    copied = copy_to_folder(snapshot, folder)
    assert copied.read_bytes() == snapshot.read_bytes()
    assert copied.stat().st_mtime == pytest.approx(snapshot.stat().st_mtime, abs=1)
    assert [p.name for p in folder.iterdir()] == [snapshot.name]


def test_corrupted_copy_is_rejected(snapshot, tmp_path, monkeypatch):
    def corrupt(source, destination):
        with open(destination, "wb") as handle:
            handle.write(b"partial")

    monkeypatch.setattr("app.backup.shutil.copy2", corrupt)
    folder = tmp_path / "Drive"
    with pytest.raises(SnapshotError, match="checksum"):
        copy_to_folder(snapshot, folder)
    assert list(folder.iterdir()) == []


def test_unavailable_drive_reports_clearly(snapshot, tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("file in the way")
    with pytest.raises(SnapshotError, match="unavailable"):
        copy_to_folder(snapshot, blocker / "Backups")


def test_prune_keeps_newest_and_ignores_other_files(tmp_path):
    folder = tmp_path / "Drive"
    folder.mkdir()
    for age in range(5):
        archive = folder / f"musivault-2026010{age}T000000.000000Z.zip"
        archive.write_bytes(b"x")
        os.utime(archive, (1_000_000 + age, 1_000_000 + age))
    (folder / "my-notes.zip").write_bytes(b"keep me")
    (folder / "musivault-notes.txt").write_text("keep me")
    removed = prune_folder_snapshots(folder, keep=2)
    assert sorted(p.name[10:18] for p in removed) == ["20260100", "20260101", "20260102"]
    assert sorted(p.name for p in folder.iterdir()) == [
        "musivault-20260103T000000.000000Z.zip",
        "musivault-20260104T000000.000000Z.zip",
        "musivault-notes.txt",
        "my-notes.zip",
    ]


def test_backup_copies_to_folder_and_prunes_old_copies(vault, tmp_path):
    folder = tmp_path / "Drive"
    vault.config.update(MUSIVAULT_CLOUD_FOLDER=str(folder), MUSIVAULT_CLOUD_RETENTION=2)
    for _ in range(3):
        job = vault.submit("backup", background=False)
        assert job["status"] == "succeeded", job
        assert job["result"]["cloud"] == "verified"
    assert len(list(folder.glob("musivault-*.zip"))) == 2
    statuses = sorted(s["cloud_status"] for s in vault.snapshots())
    assert statuses == ["pruned", "verified", "verified"]


def test_missing_drive_keeps_local_backup(vault, tmp_path):
    blocker = tmp_path / "offline"
    blocker.write_text("x")
    vault.config["MUSIVAULT_CLOUD_FOLDER"] = str(blocker / "Backups")
    job = vault.submit("backup", background=False)
    assert job["status"] == "warning"
    assert job["result"]["local"] == "verified"
    assert vault.snapshots()[0]["cloud_status"] == "failed"


def test_cloud_folder_must_be_absolute(config):
    with pytest.raises(ValueError, match="absolute"):
        settings({**config, "MUSIVAULT_CLOUD_FOLDER": "relative/backups"})
    resolved = settings(
        {
            **config,
            "MUSIVAULT_CLOUD_FOLDER": "",
            "MUSIVAULT_RETENTION": 7,
            "MUSIVAULT_CLOUD_RETENTION": "",
        }
    )
    assert resolved["MUSIVAULT_CLOUD_RETENTION"] == 7
