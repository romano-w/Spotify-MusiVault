"""Command-line automation for Spotify MusiVault."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from app.backup import (
    SnapshotError,
    load_reconstruction,
    restore_database,
    verify_snapshot,
)
from app.spotify_restore import build_restore_plan


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def _default_database() -> Path:
    configured = os.getenv("MUSIVAULT_DATABASE_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / "spotify_data.db"


def _default_backup_dir() -> Path:
    configured = os.getenv("MUSIVAULT_BACKUP_DIR", "backups")
    return Path(configured).expanduser().resolve()


def _command_auth(_args) -> int:
    return _command_serve(argparse.Namespace(no_browser=False, login=True))


def _command_backup(args) -> int:
    return _run_job(args, "backup")


def _command_sync(args) -> int:
    return _run_job(args, "sync")


def _vault(args=None):
    from app.service import Vault
    from app.settings import settings

    overrides = {}
    if args is not None and hasattr(args, "database"):
        overrides.update(
            MUSIVAULT_DATABASE_PATH=str(args.database),
            MUSIVAULT_BACKUP_DIR=str(args.backup_dir),
            MUSIVAULT_RETENTION=args.retention,
        )
        if args.cloud_remote:
            overrides["MUSIVAULT_CLOUD_REMOTE"] = args.cloud_remote
    return Vault(settings(overrides))


def _run_job(args, kind):
    result = _vault(args).submit(kind, {"source": "cli"}, background=False)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "succeeded" else 1


def _already_running(port: int) -> bool:
    """True when a MusiVault server already answers on this loopback port."""
    import json as _json
    from urllib.error import URLError
    from urllib.request import urlopen

    try:
        with urlopen(f"http://127.0.0.1:{port}/api/status", timeout=1.5) as response:
            return "csrf" in _json.loads(response.read().decode("utf-8"))
    except (OSError, URLError, ValueError):
        return False


def _command_serve(args):
    import threading
    import webbrowser
    from urllib.parse import urlparse

    from waitress import serve

    from app import create_app
    from app.settings import RESOURCES, settings

    config = settings()
    uri = urlparse(config["SPOTIFY_REDIRECT_URI"])
    if uri.scheme != "http" or uri.hostname != "127.0.0.1" or uri.path != "/callback":
        raise ValueError(
            "For the local app, use http://127.0.0.1:8888/callback (or another loopback port)."
        )
    port = uri.port or 8888
    url = f"http://127.0.0.1:{port}" + ("/login" if getattr(args, "login", False) else "/")
    if _already_running(port):
        # A second launch (e.g. double-clicking the shortcut again) just opens the dashboard.
        print(f"MusiVault is already running at http://127.0.0.1:{port}.")
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    if not (RESOURCES / "frontend" / "dist" / "index.html").exists():
        raise ValueError("Build the dashboard first: cd frontend; npm ci; npm run build")
    app = create_app(config)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"MusiVault running at http://127.0.0.1:{port}. Press Ctrl+C to stop.")
    serve(app, host="127.0.0.1", port=port, threads=6)
    return 0


def _command_check(_args) -> int:
    """Confirm an installation works without signing in or touching the library."""
    import requests

    from app.settings import RESOURCES, ROOT

    dashboard = (RESOURCES / "frontend" / "dist" / "index.html").is_file()
    try:
        # Any HTTP reply, including "not authorized", proves the secure connection works.
        requests.get("https://api.spotify.com/v1/me", timeout=15)
        online = True
    except requests.RequestException:
        online = False
    print(f"Data folder: {ROOT}")
    print(f"Dashboard files: {'found' if dashboard else 'MISSING'}")
    print(f"Spotify reachable: {'yes' if online else 'NO'}")
    return 0 if dashboard and online else 1


def _command_verify(args) -> int:
    manifest = verify_snapshot(args.snapshot)
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


def _command_restore_database(args) -> int:
    restored = restore_database(args.snapshot, args.destination, overwrite=args.overwrite)
    print(f"Database restored and verified: {restored}")
    return 0


def _command_restore_playlists(args) -> int:
    reconstruction = load_reconstruction(args.snapshot)
    plan = build_restore_plan(
        reconstruction,
        include_collaborative=args.include_collaborative,
        include_legacy_unknown=args.include_legacy_unknown,
    )
    summary = plan["counts"]
    print(
        f"Restore plan: {summary['playlists']} playlists, {summary['items']} items, "
        f"{summary['skipped_items']} unrestorable items."
    )
    for playlist in plan["playlists"]:
        print(f"  {playlist['name']}: {len(playlist['uris'])} items")
    if not args.apply:
        print("Dry run only. Pass --apply to create these as new Spotify playlists.")
        return 0
    vault = _vault()
    snapshot = vault.register_snapshot(args.snapshot)
    record = vault.state.create("plan", snapshot_id=snapshot["id"], plan=plan, job_id=None)
    result = vault.submit("restore", {"plan_id": record["id"], "source": "cli"}, background=False)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "succeeded" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="musivault", description="Back up and reconstruct Spotify music data."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve", help="Open the local MusiVault dashboard.")
    serve.add_argument("--no-browser", action="store_true")
    serve.set_defaults(handler=_command_serve)

    check = subparsers.add_parser("check", help="Check the installation and connection.")
    check.set_defaults(handler=_command_check)

    auth = subparsers.add_parser("auth", help="Authorize once and cache a refresh token.")
    auth.set_defaults(handler=_command_auth)

    def add_backup_options(command):
        command.add_argument("--database", type=Path, default=_default_database())
        command.add_argument("--backup-dir", type=Path, default=_default_backup_dir())
        command.add_argument(
            "--retention",
            type=_positive_int,
            default=int(os.getenv("MUSIVAULT_RETENTION", "30")),
        )
        command.add_argument("--cloud-remote")

    backup = subparsers.add_parser("backup", help="Snapshot the existing local database.")
    add_backup_options(backup)
    backup.set_defaults(handler=_command_backup)

    sync = subparsers.add_parser(
        "sync", help="Collect Spotify data, snapshot it locally, then upload it."
    )
    add_backup_options(sync)
    sync.set_defaults(handler=_command_sync)

    verify = subparsers.add_parser("verify", help="Verify a snapshot's checksums.")
    verify.add_argument("snapshot", type=Path)
    verify.set_defaults(handler=_command_verify)

    restore_db = subparsers.add_parser(
        "restore-database", help="Restore SQLite from a verified snapshot."
    )
    restore_db.add_argument("snapshot", type=Path)
    restore_db.add_argument("destination", type=Path)
    restore_db.add_argument("--overwrite", action="store_true")
    restore_db.set_defaults(handler=_command_restore_database)

    restore_spotify = subparsers.add_parser(
        "restore-playlists", help="Plan or apply playlist reconstruction in Spotify."
    )
    restore_spotify.add_argument("snapshot", type=Path)
    restore_spotify.add_argument("--apply", action="store_true")
    restore_spotify.add_argument("--include-collaborative", action="store_true")
    restore_spotify.add_argument("--include-legacy-unknown", action="store_true")
    restore_spotify.set_defaults(handler=_command_restore_playlists)
    return parser


def run(argv: list[str] | None = None) -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from app.settings import settings

    config = settings()
    for key in ("MUSIVAULT_DATABASE_PATH", "MUSIVAULT_BACKUP_DIR", "SPOTIFY_CACHE_PATH"):
        os.environ[key] = config[key]
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (RuntimeError, SnapshotError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
