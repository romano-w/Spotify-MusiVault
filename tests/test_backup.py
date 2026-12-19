import json
import shutil
import sqlite3
import subprocess
import zipfile

import pytest

from app.backup import (
    SnapshotError,
    create_snapshot,
    load_reconstruction,
    restore_database,
    upload_with_rclone,
    verify_snapshot,
)


def _database(path):
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, display_name TEXT, uri TEXT);
        CREATE TABLE artists (id TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE albums (id TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE tracks (
            id TEXT PRIMARY KEY, name TEXT, uri TEXT, duration_ms INTEGER,
            external_ids TEXT, album_id TEXT, is_local INTEGER
        );
        CREATE TABLE track_artists (track_id TEXT, artist_id TEXT);
        CREATE TABLE playlists (
            id TEXT PRIMARY KEY, name TEXT, description TEXT, public INTEGER,
            collaborative INTEGER, snapshot_id TEXT, uri TEXT, spotify_url TEXT,
            owner_id TEXT, updated_at TEXT
        );
        CREATE TABLE playlist_captures (
            playlist_id TEXT PRIMARY KEY, account_user_id TEXT,
            source_owner_id TEXT, is_owned INTEGER, active INTEGER,
            items_captured_at TEXT, item_count INTEGER
        );
        CREATE TABLE playlist_items (
            id INTEGER PRIMARY KEY, playlist_id TEXT, position INTEGER,
            track_id TEXT, uri TEXT, item_type TEXT, name TEXT, added_at TEXT,
            added_by_id TEXT, is_local INTEGER
        );
        CREATE TABLE playlist_tracks (
            playlist_id TEXT, track_id TEXT, added_at TEXT,
            added_by_id TEXT, position INTEGER
        );
        CREATE TABLE saved_tracks (
            id INTEGER PRIMARY KEY, user_id TEXT, track_id TEXT, added_at TEXT
        );
        INSERT INTO users VALUES ('user-1', 'Listener', 'spotify:user:user-1');
        INSERT INTO artists VALUES ('artist-1', 'Artist');
        INSERT INTO albums VALUES ('album-1', 'Album');
        INSERT INTO tracks VALUES (
            'track-1', 'Song', 'spotify:track:track-1', 123000,
            '{"isrc":"TEST1"}', 'album-1', 0
        );
        INSERT INTO track_artists VALUES ('track-1', 'artist-1');
        INSERT INTO playlists VALUES (
            'playlist-1', 'Duplicates', 'Recovery test', 0, 0, 'snapshot-1',
            'spotify:playlist:playlist-1', 'https://open.spotify.com/playlist/playlist-1',
            'user-1', '2026-08-01T00:00:00'
        );
        INSERT INTO playlist_captures VALUES (
            'playlist-1', 'user-1', 'user-1', 1, 1,
            '2026-08-01T00:00:00', 2
        );
        INSERT INTO playlist_items VALUES (
            1, 'playlist-1', 0, 'track-1', 'spotify:track:track-1',
            'track', 'Song', '2026-01-01T00:00:00', 'user-1', 0
        );
        INSERT INTO playlist_items VALUES (
            2, 'playlist-1', 1, 'track-1', 'spotify:track:track-1',
            'track', 'Song', '2026-01-01T00:00:00', 'user-1', 0
        );
        INSERT INTO saved_tracks VALUES (
            1, 'user-1', 'track-1', '2026-01-01T00:00:00'
        );
        """
    )
    connection.commit()
    connection.close()


def test_snapshot_preserves_duplicates_and_restores_database(tmp_path):
    database = tmp_path / "source.db"
    _database(database)

    snapshot = create_snapshot(database, tmp_path / "backups", retention=2)
    manifest = verify_snapshot(snapshot)
    reconstruction = load_reconstruction(snapshot)

    assert manifest["counts"] == {
        "playlists": 1,
        "playlist_items": 2,
        "saved_tracks": 1,
    }
    assert [item["position"] for item in reconstruction["playlists"][0]["items"]] == [
        0,
        1,
    ]
    assert [item["uri"] for item in reconstruction["playlists"][0]["items"]] == [
        "spotify:track:track-1",
        "spotify:track:track-1",
    ]

    restored = restore_database(snapshot, tmp_path / "restored.db")
    with sqlite3.connect(restored) as connection:
        assert connection.execute("SELECT COUNT(*) FROM playlist_items").fetchone()[0] == 2


def test_restore_refuses_to_overwrite(tmp_path):
    database = tmp_path / "source.db"
    destination = tmp_path / "existing.db"
    _database(database)
    destination.write_bytes(b"keep me")
    snapshot = create_snapshot(database, tmp_path / "backups")

    with pytest.raises(SnapshotError, match="Destination exists"):
        restore_database(snapshot, destination)
    assert destination.read_bytes() == b"keep me"


def test_verify_detects_modified_reconstruction(tmp_path):
    database = tmp_path / "source.db"
    _database(database)
    snapshot = create_snapshot(database, tmp_path / "backups")
    corrupt = tmp_path / "corrupt.zip"

    with zipfile.ZipFile(snapshot, "r") as source, zipfile.ZipFile(corrupt, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "reconstruction.json":
                document = json.loads(data)
                document["playlists"][0]["name"] = "tampered"
                data = json.dumps(document).encode()
            target.writestr(name, data)

    with pytest.raises(SnapshotError, match="mismatch"):
        verify_snapshot(corrupt)


def test_cloud_upload_uses_rclone_and_verifies_size(tmp_path, monkeypatch):
    database = tmp_path / "source.db"
    _database(database)
    snapshot = create_snapshot(database, tmp_path / "backups")
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[1] == "copyto" and command[2].startswith("gdrive:"):
            shutil.copyfile(snapshot, command[3])
        if command[1] == "lsjson":
            return subprocess.CompletedProcess(
                command,
                0,
                stdout=json.dumps([{"Size": snapshot.stat().st_size}]),
                stderr="",
            )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("app.backup.subprocess.run", fake_run)

    remote = upload_with_rclone(snapshot, "gdrive:Spotify-MusiVault")

    assert remote == f"gdrive:Spotify-MusiVault/{snapshot.name}"
    assert calls[0] == ["rclone", "copyto", str(snapshot), remote]
    assert calls[1] == ["rclone", "lsjson", remote, "--files-only"]
