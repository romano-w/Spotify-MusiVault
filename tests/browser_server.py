"""Real HTTP/API test host with an isolated vault and a deterministic Spotify double."""

import secrets
import tempfile
import time
from pathlib import Path

from waitress import serve

import app.settings
from app import create_app
from app.auth import READ_SCOPES, WRITE_SCOPES, AuthRequired
from tests.test_service import FakeSpotify


class BrowserSpotify(FakeSpotify):
    def __init__(self):
        self.next_playlist = 0

    def current_user_saved_tracks(self, **kwargs):
        return {
            "items": [
                {
                    "track": {
                        "id": "t1",
                        "name": "Test song",
                        "uri": "spotify:track:t1",
                        "duration_ms": 184000,
                        "artists": [{"id": "a1", "name": "Test artist"}],
                        "album": {"id": "al1", "name": "Test album", "artists": []},
                    },
                    "added_at": "2026-08-01T12:00:00Z",
                }
            ],
            "next": None,
        }

    def current_user_top_tracks(self, **kwargs):
        return {"items": [self.current_user_saved_tracks()["items"][0]["track"]]}

    def current_user_top_artists(self, **kwargs):
        return {"items": [{"id": "a1", "name": "Test artist"}]}

    def current_user_followed_artists(self, **kwargs):
        return {"artists": {"items": [{"id": "a1", "name": "Test artist"}], "next": None}}

    def _post(self, path, payload):
        if path == "me/playlists":
            self.next_playlist += 1
            return {"id": f"recovered-{self.next_playlist}"}
        return {"snapshot_id": "restored"}


def main():
    with tempfile.TemporaryDirectory(prefix="musivault-browser-") as directory:
        root = Path(directory)
        app.settings.ROOT = root  # Saving a Client ID must not edit the developer's real .env.
        server = create_app(
            {
                "SPOTIFY_CLIENT_ID": "browser-test",
                "SPOTIFY_CLIENT_SECRET": "browser-test",
                "SPOTIFY_REDIRECT_URI": "http://127.0.0.1:8899/callback",
                "APP_SECRET_KEY": "browser-test",
                "MUSIVAULT_DATABASE_PATH": str(root / "library.db"),
                "MUSIVAULT_STATE_DIR": str(root / "state"),
                "MUSIVAULT_BACKUP_DIR": str(root / "backups"),
                "SPOTIFY_CACHE_PATH": str(root / "token.json"),
                "MUSIVAULT_CLOUD_REMOTE": "",
                "MUSIVAULT_CLOUD_FOLDER": "",
            }
        )
        vault = server.extensions["vault"]
        fake = BrowserSpotify()

        def exchange(code, restore=False):
            vault.auth.bind(fake.current_user())
            vault.auth.save(
                {
                    "access_token": "test",
                    "expires_at": time.time() + 3600,
                    "scope": READ_SCOPES + " " + WRITE_SCOPES,
                }
            )
            return fake.current_user()

        def client(restore=False):
            if not vault.auth.read():
                raise AuthRequired("Connect Spotify to continue.")
            return fake

        vault.auth.exchange = exchange
        vault.auth.client = client

        def begin(restore=False):
            nonce = secrets.token_urlsafe(32)
            return nonce, f"http://127.0.0.1:8899/callback?code=test&state={nonce}"

        vault.auth.begin = begin
        serve(server, host="127.0.0.1", port=8899, threads=6)


if __name__ == "__main__":
    main()
