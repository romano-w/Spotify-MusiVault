"""Local-only Flask API and production React host."""

import hmac
import secrets
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, redirect, request, send_file, send_from_directory, session
from werkzeug.exceptions import HTTPException

from app.auth import WRITE_SCOPES, AuthRequired
from app.backup import SnapshotError, load_reconstruction, restore_database, verify_snapshot
from app.queries import insights, library, top_items, totals
from app.service import Busy, Vault, compare_snapshots
from app.settings import PACKAGED, RESOURCES, save_client_id, settings
from app.trends import trend_songs, trends


def create_app(config_object=None):
    config = settings(config_object)
    app = Flask(__name__, static_folder=None)
    app.config.update(config)
    vault = Vault(config)
    app.extensions["vault"] = vault
    secret = vault.state.get("setting", "session_secret")
    if not secret:
        secret = vault.state.put(
            "setting", {"id": "session_secret", "value": secrets.token_hex(32)}
        )
    # A placeholder copied from .env.example would be a publicly known signing key.
    configured = str(config.get("APP_SECRET_KEY") or "")
    if len(configured) < 16 or configured.startswith(("replace_", "your_")):
        configured = ""
    app.secret_key = configured or secret["value"]
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=512 * 1024**2,
    )
    frontend = RESOURCES / "frontend" / "dist"

    @app.before_request
    def protect():
        if urlparse("http://" + request.host).hostname not in ("127.0.0.1", "localhost", "::1"):
            abort(403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            if origin and origin != request.host_url.rstrip("/"):
                abort(403)
            expected = session.get("csrf", "")
            if not expected or not hmac.compare_digest(
                expected, request.headers.get("X-CSRF-Token", "")
            ):
                abort(403)

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https://*.scdn.co https://*.spotifycdn.com data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(Exception)
    def error(exc):
        if isinstance(exc, HTTPException):
            return jsonify(error=exc.description), exc.code
        status = (
            401
            if isinstance(exc, AuthRequired)
            else (
                409
                if isinstance(exc, Busy)
                else 400 if isinstance(exc, ValueError | SnapshotError) else 500
            )
        )
        return (
            jsonify(
                error=(
                    str(exc)
                    if status != 500
                    else "The operation could not be completed. Check setup and retry."
                )
            ),
            status,
        )

    @app.get("/api/status")
    def status():
        session.setdefault("csrf", secrets.token_urlsafe(32))
        token = vault.auth.read() or {}
        jobs = vault.state.list("job")
        return jsonify(
            csrf=session["csrf"],
            configured=vault.auth.ready(),
            connected=bool(token),
            restore_authorized=set(WRITE_SCOPES.split()).issubset(
                set(token.get("scope", "").split())
            ),
            account=vault.state.get("account", "owner"),
            totals=totals(vault.database),
            active_job=next((j for j in jobs if j["status"] in ("queued", "running")), None),
            latest_sync=next(
                (
                    j
                    for j in jobs
                    if j["kind"] == "sync" and j["status"] in ("succeeded", "warning")
                ),
                None,
            ),
            latest_scheduled=next((j for j in jobs if j.get("source") == "cli"), None),
            setup={
                "redirect_uri": config["SPOTIFY_REDIRECT_URI"],
                "database": str(vault.database),
                "backups": str(vault.backups),
                "retention": config["MUSIVAULT_RETENTION"],
                "cloud_remote": config["MUSIVAULT_CLOUD_REMOTE"],
                "cloud_folder": config["MUSIVAULT_CLOUD_FOLDER"],
                "cloud_retention": config["MUSIVAULT_CLOUD_RETENTION"],
                "rclone_installed": bool(shutil.which("rclone")),
                "packaged": PACKAGED,
            },
            auth_error=session.pop("auth_error", None),
        )

    @app.get("/login")
    def login():
        restore = request.args.get("restore") == "1"
        nonce, url = vault.auth.begin(restore)
        session["oauth"] = {"state": nonce, "restore": restore, "at": time.time()}
        return redirect(url)

    @app.get("/callback")
    @app.get("/authorize")
    def callback():
        pending = session.pop("oauth", {})
        if (
            not pending
            or time.time() - pending.get("at", 0) > 600
            or not hmac.compare_digest(pending.get("state", ""), request.args.get("state", ""))
        ):
            session["auth_error"] = (
                "Spotify sign-in expired or failed its state check. Connect again."
            )
        elif request.args.get("error") or not request.args.get("code"):
            session["auth_error"] = (
                "Spotify authorization was declined. Your local data is still available."
            )
        else:
            try:
                vault.auth.exchange(request.args["code"], pending["restore"])
            except Exception:
                session["auth_error"] = (
                    "Could not connect Spotify. Check developer settings and use the account that owns this vault."
                )
        return redirect("/")

    @app.post("/api/client-id")
    def client_id():
        vault.auth.configure(save_client_id((request.get_json() or {}).get("client_id")))
        return jsonify(ok=True)

    @app.post("/api/disconnect")
    def disconnect():
        with vault.auth.lock:
            vault.auth.path.unlink(missing_ok=True)
        return jsonify(ok=True)

    def page():
        return max(0, int(request.args.get("offset", 0))), min(
            100, max(1, int(request.args.get("limit", 50)))
        )

    @app.get("/api/library/<kind>")
    def get_library(kind):
        offset, limit = page()
        return jsonify(
            library(
                vault.database,
                kind,
                request.args.get("q", ""),
                request.args.get("sort", "name"),
                offset,
                limit,
                request.args.get("playlist_id"),
            )
        )

    @app.get("/api/statistics")
    def statistics():
        return jsonify(
            items=top_items(
                vault.database,
                request.args.get("kind", "tracks"),
                request.args.get("period", "medium_term"),
            )
        )

    @app.get("/api/insights")
    def library_insights():
        return jsonify(insights(vault.database))

    @app.get("/api/trends")
    def listening_trends():
        return jsonify(trends(vault.database, request.args.get("tz", 0)))

    @app.get("/api/trends/songs")
    def listening_trend_songs():
        return jsonify(
            trend_songs(
                vault.database,
                request.args.get("tz", 0),
                start=request.args.get("start"),
                end=request.args.get("end"),
                artist_id=request.args.get("artist"),
                genre=request.args.get("genre"),
            )
        )

    @app.get("/api/jobs")
    def jobs():
        offset, limit = page()
        entries = vault.state.list("job")
        return jsonify(items=entries[offset : offset + limit], total=len(entries))

    @app.get("/api/jobs/<identifier>")
    def job(identifier):
        entry = vault.state.get("job", identifier)
        if not entry:
            abort(404)
        return jsonify(entry)

    @app.post("/api/jobs")
    def start_job():
        data = request.get_json() or {}
        kind = data.get("kind")
        if kind not in ("sync", "backup", "upload", "verify"):
            raise ValueError("Unknown operation.")
        if kind == "sync":
            vault.auth.client()
        if kind in ("upload", "verify"):
            vault.snapshot(data.get("snapshot_id"))
        return jsonify(vault.submit(kind, data)), 202

    @app.get("/api/snapshots")
    def snapshots():
        return jsonify(
            items=[{k: v for k, v in s.items() if k != "path"} for s in vault.snapshots()]
        )

    @app.get("/api/snapshots/<identifier>/download")
    def download(identifier):
        entry = vault.snapshot(identifier)
        verify_snapshot(entry["path"])
        return send_file(entry["path"], as_attachment=True, download_name=entry["name"])

    @app.get("/api/snapshots/<identifier>/database")
    def database_export(identifier):
        import io
        import zipfile

        entry = vault.snapshot(identifier)
        verify_snapshot(entry["path"])
        with zipfile.ZipFile(entry["path"]) as archive:
            data = io.BytesIO(archive.read("musivault.sqlite3"))
        return send_file(data, as_attachment=True, download_name="recovered.sqlite3")

    @app.post("/api/snapshots/import")
    def import_snapshot():
        uploaded = request.files.get("file")
        if not uploaded:
            raise ValueError("Choose a snapshot ZIP file.")
        with tempfile.TemporaryDirectory(dir=vault.backups) as directory:
            path = Path(directory) / "import.zip"
            uploaded.save(path)
            verify_snapshot(path)
            restore_database(path, Path(directory) / "check.db")
            document = load_reconstruction(path)
            if not isinstance(document.get("playlists"), list) or not isinstance(
                document.get("saved_tracks"), list
            ):
                raise ValueError("Invalid recovery document.")
            destination = vault.backups / f"musivault-import-{uuid.uuid4().hex}.zip"
            path.replace(destination)
            entry = vault.register_snapshot(destination)
        return jsonify(id=entry["id"]), 201

    @app.get("/api/snapshots/compare")
    def compare():
        left = load_reconstruction(vault.snapshot(request.args.get("before"))["path"])
        right = load_reconstruction(vault.snapshot(request.args.get("after"))["path"])
        return jsonify(compare_snapshots(left, right))

    @app.get("/api/snapshots/<identifier>/playlists")
    def snapshot_playlists(identifier):
        document = load_reconstruction(vault.snapshot(identifier)["path"])
        return jsonify(
            items=[
                {**p, "item_count": len(p["items"]), "items": None} for p in document["playlists"]
            ]
        )

    @app.post("/api/restore-plans")
    def preview():
        data = request.get_json() or {}
        return (
            jsonify(
                vault.preview(
                    data.get("snapshot_id"),
                    data.get("playlist_ids"),
                    bool(data.get("include_collaborative")),
                )
            ),
            201,
        )

    @app.post("/api/restore-plans/<identifier>/apply")
    def apply(identifier):
        if (request.get_json() or {}).get("confirm") is not True:
            raise ValueError("Confirm creation of new Spotify playlists.")
        vault.auth.client(restore=True)
        return jsonify(vault.submit("restore", {"plan_id": identifier})), 202

    @app.get("/")
    @app.get("/<path:path>")
    def frontend_file(path=""):
        if path.startswith("api/"):
            abort(404)
        if not (frontend / "index.html").is_file():
            return (
                "<h1>MusiVault</h1><p>Build the dashboard: cd frontend &amp;&amp; npm ci &amp;&amp; npm run build</p>",
                503,
            )
        if path and (frontend / path).is_file():
            return send_from_directory(frontend, path)
        return send_from_directory(frontend, "index.html")

    return app
