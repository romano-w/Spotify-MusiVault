"""Portable, integrity-checked backups for Spotify MusiVault."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import uuid
import zipfile
from collections.abc import Iterable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1
SNAPSHOT_PREFIX = "musivault-"


class SnapshotError(RuntimeError):
    """Raised when a snapshot cannot be created, verified, or restored."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return str(value)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _has_table(connection: sqlite3.Connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    return row is not None


def _rows(connection: sqlite3.Connection, sql: str, params: Iterable[Any] = ()):
    return [dict(row) for row in connection.execute(sql, tuple(params)).fetchall()]


def _playlist_items(connection: sqlite3.Connection, playlist_id: str) -> list[dict]:
    exact_capture = False
    if _has_table(connection, "playlist_captures"):
        exact_capture = (
            connection.execute(
                "SELECT 1 FROM playlist_captures "
                "WHERE playlist_id = ? AND items_captured_at IS NOT NULL",
                (playlist_id,),
            ).fetchone()
            is not None
        )
    if _has_table(connection, "playlist_items") and exact_capture:
        rows = _rows(
            connection,
            """
            SELECT pi.position, pi.track_id, pi.uri, pi.item_type, pi.name,
                   pi.added_at, pi.added_by_id, pi.is_local,
                   t.name AS track_name, t.uri AS track_uri, t.duration_ms,
                   t.external_ids, al.name AS album_name
            FROM playlist_items AS pi
            LEFT JOIN tracks AS t ON t.id = pi.track_id
            LEFT JOIN albums AS al ON al.id = t.album_id
            WHERE pi.playlist_id = ?
            ORDER BY pi.position
            """,
            (playlist_id,),
        )
    else:
        rows = _rows(
            connection,
            """
            SELECT pt.position, pt.track_id, t.uri, 'track' AS item_type,
                   t.name, pt.added_at, pt.added_by_id, t.is_local,
                   t.name AS track_name, t.uri AS track_uri, t.duration_ms,
                   t.external_ids, al.name AS album_name
            FROM playlist_tracks AS pt
            LEFT JOIN tracks AS t ON t.id = pt.track_id
            LEFT JOIN albums AS al ON al.id = t.album_id
            WHERE pt.playlist_id = ?
            ORDER BY pt.position
            """,
            (playlist_id,),
        )

    items = []
    for row in rows:
        artists = []
        if row.get("track_id"):
            artists = [
                artist["name"]
                for artist in _rows(
                    connection,
                    """
                    SELECT a.name
                    FROM artists AS a
                    JOIN track_artists AS ta ON ta.artist_id = a.id
                    WHERE ta.track_id = ?
                    ORDER BY a.name
                    """,
                    (row["track_id"],),
                )
            ]
        external_ids = row.get("external_ids")
        try:
            external_ids = json.loads(external_ids) if external_ids else {}
        except json.JSONDecodeError:
            external_ids = {}
        items.append(
            {
                "position": row["position"],
                "spotify_id": row.get("track_id"),
                "uri": row.get("uri") or row.get("track_uri"),
                "type": row.get("item_type") or "track",
                "name": row.get("name") or row.get("track_name"),
                "artists": artists,
                "album": row.get("album_name"),
                "duration_ms": row.get("duration_ms"),
                "external_ids": external_ids,
                "added_at": _iso(row.get("added_at")),
                "added_by_id": row.get("added_by_id"),
                "is_local": bool(row.get("is_local")),
                "restorable": bool(row.get("uri")) and not bool(row.get("is_local")),
            }
        )
    return items


def build_reconstruction(connection: sqlite3.Connection) -> dict:
    """Build a provider-readable recovery document from an SQLite snapshot."""

    connection.row_factory = sqlite3.Row
    users = _rows(
        connection,
        "SELECT id, display_name, uri FROM users ORDER BY id",
    )
    has_captures = _has_table(connection, "playlist_captures") and bool(
        connection.execute("SELECT 1 FROM playlist_captures LIMIT 1").fetchone()
    )
    if has_captures:
        playlists = _rows(
            connection,
            """
            SELECT p.id, p.name, p.description, p.public, p.collaborative,
                   p.snapshot_id, p.uri, p.spotify_url, pc.account_user_id,
                   pc.source_owner_id, pc.is_owned, pc.active,
                   pc.items_captured_at, pc.item_count
            FROM playlists AS p
            JOIN playlist_captures AS pc ON pc.playlist_id = p.id
            WHERE pc.active = 1
            ORDER BY p.name, p.id
            """,
        )
    else:
        playlists = _rows(
            connection,
            """
            SELECT id, name, description, public, collaborative, snapshot_id,
                   uri, spotify_url, owner_id AS account_user_id,
                   NULL AS source_owner_id, NULL AS is_owned, 1 AS active,
                   updated_at AS items_captured_at, NULL AS item_count
            FROM playlists
            ORDER BY name, id
            """,
        )

    reconstructed = []
    for playlist in playlists:
        items = _playlist_items(connection, playlist["id"])
        reconstructed.append(
            {
                "spotify_id": playlist["id"],
                "uri": playlist.get("uri"),
                "spotify_url": playlist.get("spotify_url"),
                "name": playlist["name"],
                "description": playlist.get("description"),
                "public": playlist.get("public"),
                "collaborative": bool(playlist.get("collaborative")),
                "snapshot_id": playlist.get("snapshot_id"),
                "account_user_id": playlist.get("account_user_id"),
                "source_owner_id": playlist.get("source_owner_id"),
                "is_owned": (
                    bool(playlist["is_owned"]) if playlist.get("is_owned") is not None else None
                ),
                "items_captured_at": _iso(playlist.get("items_captured_at")),
                "items": items,
            }
        )

    saved_tracks = _rows(
        connection,
        """
        SELECT st.user_id, st.added_at, t.id AS spotify_id, t.uri, t.name
        FROM saved_tracks AS st
        JOIN tracks AS t ON t.id = st.track_id
        ORDER BY st.user_id, st.added_at, st.id
        """,
    )
    for track in saved_tracks:
        track["added_at"] = _iso(track.get("added_at"))

    return {
        "format": "spotify-musivault-reconstruction",
        "format_version": FORMAT_VERSION,
        "created_at": _iso(_utc_now()),
        "users": users,
        "playlists": reconstructed,
        "saved_tracks": saved_tracks,
        "counts": {
            "playlists": len(reconstructed),
            "playlist_items": sum(len(p["items"]) for p in reconstructed),
            "saved_tracks": len(saved_tracks),
        },
    }


def _copy_sqlite(source: Path, destination: Path) -> None:
    source_uri = f"file:{source.as_posix()}?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as source_connection:
        integrity = source_connection.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise SnapshotError(f"Source database failed integrity check: {integrity}")
        with closing(sqlite3.connect(str(destination))) as destination_connection:
            source_connection.backup(destination_connection)


def prune_local_snapshots(backup_dir: Path, keep: int) -> list[Path]:
    """Remove only old MusiVault archives after a verified snapshot exists."""

    if keep < 1:
        raise ValueError("Retention must keep at least one snapshot.")
    snapshots = []
    for path in backup_dir.glob(f"{SNAPSHOT_PREFIX}*.zip"):
        try:
            manifest = verify_snapshot(path)
            snapshots.append((manifest["created_at"], path))
        except SnapshotError:
            continue
    snapshots = [path for _, path in sorted(snapshots, reverse=True)]
    removed = []
    for path in snapshots[keep:]:
        path.unlink()
        removed.append(path)
    return removed


def create_snapshot(
    database_path: os.PathLike[str] | str,
    backup_dir: os.PathLike[str] | str,
    *,
    retention: int = 30,
) -> Path:
    """Create an atomic ZIP containing SQLite, recovery JSON, and checksums."""

    database_path = Path(database_path).expanduser().resolve()
    backup_dir = Path(backup_dir).expanduser().resolve()
    if not database_path.is_file():
        raise SnapshotError(f"Database does not exist: {database_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)

    stamp = _utc_now().strftime("%Y%m%dT%H%M%S.%fZ")
    final_path = backup_dir / f"{SNAPSHOT_PREFIX}{stamp}.zip"
    temporary_archive = backup_dir / f".{final_path.name}.{uuid.uuid4().hex}.tmp"

    try:
        with tempfile.TemporaryDirectory(dir=str(backup_dir)) as temp_name:
            temp_dir = Path(temp_name)
            database_copy = temp_dir / "musivault.sqlite3"
            _copy_sqlite(database_path, database_copy)

            with closing(sqlite3.connect(str(database_copy))) as connection:
                reconstruction = build_reconstruction(connection)
            reconstruction_bytes = json.dumps(
                reconstruction, indent=2, sort_keys=True, ensure_ascii=False
            ).encode("utf-8")

            manifest = {
                "format": "spotify-musivault-snapshot",
                "format_version": FORMAT_VERSION,
                "created_at": reconstruction["created_at"],
                "counts": reconstruction["counts"],
                "files": {
                    "musivault.sqlite3": {
                        "sha256": _sha256_file(database_copy),
                        "size": database_copy.stat().st_size,
                    },
                    "reconstruction.json": {
                        "sha256": _sha256_bytes(reconstruction_bytes),
                        "size": len(reconstruction_bytes),
                    },
                },
            }
            manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")

            with zipfile.ZipFile(
                temporary_archive, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.write(database_copy, "musivault.sqlite3")
                archive.writestr("reconstruction.json", reconstruction_bytes)
                archive.writestr("manifest.json", manifest_bytes)

        verify_snapshot(temporary_archive)
        os.replace(temporary_archive, final_path)
        prune_local_snapshots(backup_dir, retention)
        return final_path
    finally:
        if temporary_archive.exists():
            temporary_archive.unlink()


def verify_snapshot(snapshot_path: os.PathLike[str] | str) -> dict:
    """Validate the archive structure and SHA-256 checksums."""

    snapshot_path = Path(snapshot_path).expanduser().resolve()
    try:
        with zipfile.ZipFile(snapshot_path, "r") as archive:
            names = archive.namelist()
            if len(names) != 3 or set(names) != {
                "manifest.json",
                "musivault.sqlite3",
                "reconstruction.json",
            }:
                raise SnapshotError("Unexpected archive members.")
            if sum(info.file_size for info in archive.infolist()) > 2 * 1024**3:
                raise SnapshotError("Snapshot exceeds the 2 GiB expanded size limit.")
            if archive.getinfo("manifest.json").file_size > 1024**2:
                raise SnapshotError("Manifest exceeds size limit.")
            if archive.testzip() is not None:
                raise SnapshotError("ZIP integrity check failed.")
            manifest = json.loads(archive.read("manifest.json"))
            if not isinstance(manifest, dict):
                raise SnapshotError("Manifest must be an object.")
            if manifest.get("format") != "spotify-musivault-snapshot":
                raise SnapshotError("Unrecognized snapshot format.")
            if manifest.get("format_version") != FORMAT_VERSION:
                raise SnapshotError("Unsupported snapshot format version.")
            files = manifest.get("files", {})
            required = {"musivault.sqlite3", "reconstruction.json"}
            if set(files) != required:
                raise SnapshotError("Snapshot manifest has missing or unexpected files.")
            for name, expected in files.items():
                if not isinstance(expected, dict):
                    raise SnapshotError("Invalid checksum entry.")
                data = archive.read(name)
                if len(data) != expected["size"]:
                    raise SnapshotError(f"Size mismatch for {name}.")
                if _sha256_bytes(data) != expected["sha256"]:
                    raise SnapshotError(f"Checksum mismatch for {name}.")
            document = json.loads(archive.read("reconstruction.json"))
            if (
                not isinstance(document, dict)
                or document.get("format") != "spotify-musivault-reconstruction"
                or document.get("format_version") != FORMAT_VERSION
            ):
                raise SnapshotError("Invalid reconstruction format.")
            if not isinstance(document.get("playlists"), list) or not isinstance(
                document.get("saved_tracks"), list
            ):
                raise SnapshotError("Reconstruction inventories must be lists.")
            for playlist in document["playlists"]:
                if (
                    not isinstance(playlist, dict)
                    or not isinstance(playlist.get("spotify_id"), str)
                    or not isinstance(playlist.get("items"), list)
                ):
                    raise SnapshotError("Invalid reconstructed playlist.")
                for item in playlist["items"]:
                    if not isinstance(item, dict) or (
                        item.get("uri") is not None and not isinstance(item["uri"], str)
                    ):
                        raise SnapshotError("Invalid reconstructed item.")
            return manifest
    except (KeyError, TypeError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, SnapshotError):
            raise
        raise SnapshotError(f"Invalid snapshot: {exc}") from exc


def load_reconstruction(snapshot_path: os.PathLike[str] | str) -> dict:
    verify_snapshot(snapshot_path)
    with zipfile.ZipFile(Path(snapshot_path), "r") as archive:
        return json.loads(archive.read("reconstruction.json"))


def restore_database(
    snapshot_path: os.PathLike[str] | str,
    destination: os.PathLike[str] | str,
    *,
    overwrite: bool = False,
) -> Path:
    """Restore the SQLite member atomically to an explicit destination."""

    verify_snapshot(snapshot_path)
    destination = Path(destination).expanduser().resolve()
    if destination.exists() and not overwrite:
        raise SnapshotError(f"Destination exists; pass overwrite explicitly: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.tmp"
    try:
        with zipfile.ZipFile(Path(snapshot_path), "r") as archive:
            with archive.open("musivault.sqlite3") as source, temporary.open("wb") as target:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    target.write(chunk)
        with closing(sqlite3.connect(str(temporary))) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise SnapshotError(f"Restored database failed integrity check: {result}")
        os.replace(temporary, destination)
        return destination
    finally:
        if temporary.exists():
            temporary.unlink()


def copy_to_folder(snapshot_path: os.PathLike[str] | str, folder: os.PathLike[str] | str) -> Path:
    """Copy a verified snapshot into a synced folder (e.g. Google Drive) and check it.

    The copy is written under a temporary name and only renamed into place once its
    SHA-256 matches, so the sync client never uploads a partial archive.
    """

    snapshot_path = Path(snapshot_path).expanduser().resolve()
    verify_snapshot(snapshot_path)
    folder = Path(folder).expanduser()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SnapshotError(
            f"Cloud folder is unavailable: {folder}. Is the sync app running?"
        ) from exc
    destination = folder / snapshot_path.name
    temporary = folder / f".{snapshot_path.name}.{uuid.uuid4().hex}.tmp"
    try:
        # copy2 keeps the snapshot's modification time, which retention uses for ordering.
        shutil.copy2(snapshot_path, temporary)
        if _sha256_file(temporary) != _sha256_file(snapshot_path):
            raise SnapshotError("Cloud folder copy failed its checksum.")
        os.replace(temporary, destination)
    except OSError as exc:
        raise SnapshotError(f"Could not copy snapshot to cloud folder: {exc}") from exc
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination


def prune_folder_snapshots(folder: os.PathLike[str] | str, keep: int) -> list[Path]:
    """Delete all but the newest `keep` MusiVault archives in a cloud folder.

    Only files named like MusiVault snapshots are considered, so other files in the
    folder are never touched. Ordering uses modification time (preserved by copy_to_folder),
    which avoids downloading every archive from a streaming drive just to read its manifest.
    """

    if keep < 1:
        raise ValueError("Retention must keep at least one snapshot.")
    folder = Path(folder).expanduser()
    archives = sorted(
        (p for p in folder.glob(f"{SNAPSHOT_PREFIX}*.zip") if p.is_file()),
        key=lambda p: (p.stat().st_mtime, p.name),
        reverse=True,
    )
    removed = []
    for path in archives[keep:]:
        path.unlink()
        removed.append(path)
    return removed


def upload_with_rclone(
    snapshot_path: os.PathLike[str] | str,
    remote_directory: str,
    *,
    executable: str = "rclone",
) -> str:
    """Upload one snapshot and verify its remote size using an rclone remote."""

    snapshot_path = Path(snapshot_path).expanduser().resolve()
    verify_snapshot(snapshot_path)
    if ":" not in remote_directory:
        raise SnapshotError("Cloud destination must be an rclone remote, e.g. gdrive:MusiVault.")
    remote_path = f"{remote_directory.rstrip('/')}/{snapshot_path.name}"
    try:
        subprocess.run(
            [executable, "copyto", str(snapshot_path), remote_path],
            check=True,
            capture_output=True,
            text=True,
            timeout=3600,
        )
        completed = subprocess.run(
            [executable, "lsjson", remote_path, "--files-only"],
            check=True,
            capture_output=True,
            text=True,
            timeout=3600,
        )
    except FileNotFoundError as exc:
        raise SnapshotError("rclone is not installed or is not on PATH.") from exc
    except subprocess.CalledProcessError as exc:
        message = (exc.stderr or exc.stdout or str(exc)).strip()
        raise SnapshotError(f"Cloud upload failed: {message}") from exc

    try:
        listing = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise SnapshotError("Cloud upload verification returned invalid JSON.") from exc
    entry = listing[0] if isinstance(listing, list) and listing else listing
    if not isinstance(entry, dict) or entry.get("Size") != snapshot_path.stat().st_size:
        raise SnapshotError("Cloud upload size verification failed.")
    # A downloaded copy works even when the remote cannot expose a compatible hash.
    with tempfile.TemporaryDirectory() as temp_name:
        downloaded = Path(temp_name) / "remote.zip"
        try:
            subprocess.run(
                [executable, "copyto", remote_path, str(downloaded)],
                check=True,
                capture_output=True,
                text=True,
                timeout=3600,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise SnapshotError("Cloud download verification failed.") from exc
        if not downloaded.exists() or _sha256_file(downloaded) != _sha256_file(snapshot_path):
            raise SnapshotError("Cloud content checksum mismatch.")
    return remote_path
