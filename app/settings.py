"""One configuration and path policy for CLI, server, and scheduled tasks."""

import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv, set_key

# The Windows installer ships a frozen build: program files there are replaced on
# every upgrade, so personal data must live in a separate per-user folder.
PACKAGED = bool(getattr(sys, "frozen", False))
RESOURCES = Path(getattr(sys, "_MEIPASS", "")) if PACKAGED else Path(__file__).resolve().parents[1]


def data_root():
    configured = os.environ.get("MUSIVAULT_HOME")
    if configured:
        return Path(configured).expanduser().resolve()
    if PACKAGED:
        return Path(os.environ["LOCALAPPDATA"]) / "MusiVault"
    return RESOURCES


ROOT = data_root()


def save_client_id(client_id):
    """Store a Client ID typed into the dashboard. Sign-in then uses PKCE, so no secret."""
    client_id = str(client_id or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{32}", client_id):
        raise ValueError("A Spotify Client ID is 32 letters and numbers. Check it and try again.")
    ROOT.mkdir(parents=True, exist_ok=True)
    env = ROOT / ".env"
    env.touch(exist_ok=True)
    values = {"SPOTIFY_CLIENT_ID": client_id, "SPOTIFY_CLIENT_SECRET": ""}
    for key, value in values.items():
        set_key(env, key, value, quote_mode="never")
    return values


def settings(overrides=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load_dotenv(ROOT / ".env")
    values = dict(os.environ)
    values.update(overrides or {})
    defaults = {
        "MUSIVAULT_DATABASE_PATH": "spotify_data.db",
        "MUSIVAULT_BACKUP_DIR": "backups",
        "MUSIVAULT_STATE_DIR": ".musivault",
        "SPOTIFY_CACHE_PATH": ".musivault/spotify-token.json",
        "SPOTIFY_REDIRECT_URI": "http://127.0.0.1:8888/callback",
        "MUSIVAULT_RETENTION": 30,
        "MUSIVAULT_CLOUD_REMOTE": "",
        # A folder kept in sync by a desktop app, e.g. G:/My Drive/MusiVault Backups.
        "MUSIVAULT_CLOUD_FOLDER": "",
        "MUSIVAULT_CLOUD_RETENTION": "",
    }
    for key, default in defaults.items():
        values.setdefault(key, default)
    for key in (
        "MUSIVAULT_DATABASE_PATH",
        "MUSIVAULT_BACKUP_DIR",
        "MUSIVAULT_STATE_DIR",
        "SPOTIFY_CACHE_PATH",
    ):
        path = Path(values[key]).expanduser()
        values[key] = str((ROOT / path).resolve() if not path.is_absolute() else path.resolve())
    values["MUSIVAULT_RETENTION"] = int(values["MUSIVAULT_RETENTION"])
    if values["MUSIVAULT_RETENTION"] < 1:
        raise ValueError("Retention must be at least 1.")
    folder = str(values["MUSIVAULT_CLOUD_FOLDER"] or "").strip()
    # Absolute only: a relative path would silently land inside the project, not the cloud.
    if folder and not Path(folder).expanduser().is_absolute():
        raise ValueError("MUSIVAULT_CLOUD_FOLDER must be an absolute path.")
    values["MUSIVAULT_CLOUD_FOLDER"] = str(Path(folder).expanduser()) if folder else ""
    values["MUSIVAULT_CLOUD_RETENTION"] = int(
        values["MUSIVAULT_CLOUD_RETENTION"] or values["MUSIVAULT_RETENTION"]
    )
    if values["MUSIVAULT_CLOUD_RETENTION"] < 1:
        raise ValueError("Cloud retention must be at least 1.")
    return values
