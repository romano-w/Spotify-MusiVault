"""Shared Spotify authorization; only an opaque session identifier reaches the browser."""

import json
import os
import secrets
import time
from pathlib import Path

import spotipy
from filelock import FileLock
from spotipy.cache_handler import MemoryCacheHandler
from spotipy.oauth2 import SpotifyOAuth, SpotifyPKCE

READ_SCOPES = "playlist-read-private playlist-read-collaborative user-top-read user-follow-read user-library-read"
WRITE_SCOPES = "playlist-modify-private playlist-modify-public"


class AuthRequired(RuntimeError):
    pass


class AuthService:
    def __init__(self, config, state):
        self.config = config
        self.state = state
        self.path = Path(config["SPOTIFY_CACHE_PATH"])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = FileLock(str(self.path) + ".lock", timeout=30)
        self.verifier = None  # PKCE proof for the sign-in in progress; never sent to the browser.

    def _credential(self, key):
        value = str(self.config.get(key) or "")
        return "" if value.startswith("your_") else value

    def ready(self):
        return bool(self._credential("SPOTIFY_CLIENT_ID"))

    def configure(self, values):
        """Switch Spotify apps. Tokens belong to the app that issued them, so drop the old one."""
        with self.lock:
            if values["SPOTIFY_CLIENT_ID"] != self._credential("SPOTIFY_CLIENT_ID"):
                self.path.unlink(missing_ok=True)
            self.config.update(values)

    def read(self):
        try:
            token = json.loads(self.path.read_text(encoding="utf-8"))
            return (
                token
                if isinstance(token, dict) and isinstance(token.get("access_token"), str)
                else None
            )
        except (OSError, ValueError):
            return None

    def save(self, token):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(token), encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, self.path)

    def oauth(self, restore=False):
        if not self.ready():
            raise AuthRequired("Add your Spotify Client ID in Settings first.")
        options = {
            "client_id": self._credential("SPOTIFY_CLIENT_ID"),
            "redirect_uri": self.config["SPOTIFY_REDIRECT_URI"],
            "scope": READ_SCOPES + (" " + WRITE_SCOPES if restore else ""),
            "cache_handler": MemoryCacheHandler(),
            "open_browser": False,
            "requests_timeout": 30,
        }
        secret = self._credential("SPOTIFY_CLIENT_SECRET")
        if secret:
            return SpotifyOAuth(client_secret=secret, **options)
        return SpotifyPKCE(**options)

    def begin(self, restore=False):
        nonce = secrets.token_urlsafe(32)
        oauth = self.oauth(restore)
        url = oauth.get_authorize_url(state=nonce)
        self.verifier = getattr(oauth, "code_verifier", None)
        return nonce, url

    def exchange(self, code, restore=False):
        oauth = self.oauth(restore)
        if isinstance(oauth, SpotifyPKCE):
            if not self.verifier:
                raise AuthRequired("Spotify sign-in expired. Connect again.")
            oauth.code_verifier = self.verifier
            oauth.code_challenge = oauth._get_code_challenge()
            self.verifier = None
            oauth.get_access_token(code, check_cache=False)
            token = oauth.cache_handler.get_cached_token()
        else:
            token = oauth.get_access_token(code, check_cache=False)
        profile = spotipy.Spotify(
            auth=token["access_token"], requests_timeout=30, retries=0
        ).current_user()
        self.bind(profile)
        with self.lock:
            self.save(token)
        return profile

    def bind(self, profile):
        self.state.bind_account(
            {"id": profile["id"], "display_name": profile.get("display_name") or profile["id"]}
        )

    def token(self, restore=False):
        with self.lock:
            token = self.read()
            if not token:
                raise AuthRequired("Connect Spotify to continue.")
            scopes = set(token.get("scope", "").split())
            if restore and not set(WRITE_SCOPES.split()).issubset(scopes):
                raise AuthRequired("Authorize playlist recovery from Settings first.")
            if token.get("expires_at", 0) <= time.time() + 60:
                try:
                    refreshed = self.oauth(restore).refresh_access_token(token["refresh_token"])
                    refreshed.setdefault("refresh_token", token["refresh_token"])
                    refreshed.setdefault("scope", token.get("scope", ""))
                    self.save(refreshed)
                    token = refreshed
                except Exception as exc:
                    raise AuthRequired(
                        "Spotify authorization expired or was revoked. Reconnect Spotify."
                    ) from exc
            return token["access_token"]

    def get_access_token(self, as_dict=False):
        token = self.token()
        return {"access_token": token} if as_dict else token

    def client(self, restore=False):
        self.token(restore)
        return SpotifyClient(self)


class SpotifyClient(spotipy.Spotify):
    """Refresh on each request; retry reads only so uncertain writes aren't repeated."""

    def __init__(self, auth):
        super().__init__(auth_manager=auth, requests_timeout=30, retries=0, status_retries=0)

    def _get(self, url, args=None, payload=None, **kwargs):
        from app.retry_utils import retry_request

        return retry_request(super()._get)(url, args=args, payload=payload, **kwargs)
