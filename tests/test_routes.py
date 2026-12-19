import io
import time
from urllib.parse import parse_qs, urlparse


def test_setup_and_offline_library(client):
    status = client.get("/api/status")
    assert status.status_code == 200
    assert status.json["connected"] is False
    assert status.json["totals"]["liked_songs"] == 0
    assert client.get("/api/library/songs").json["items"] == []
    assert "secret" not in str(status.json).lower()


def test_login_uses_exact_callback_and_read_scopes(client):
    response = client.get("/login")
    query = parse_qs(urlparse(response.headers["Location"]).query)
    assert query["redirect_uri"] == ["http://127.0.0.1:8888/callback"]
    assert "playlist-modify-private" not in query["scope"][0]


def test_callback_state_and_denial(client, monkeypatch, vault):
    calls = []
    monkeypatch.setattr(vault.auth, "exchange", lambda *args: calls.append(args))
    client.get("/login")
    client.get("/callback?code=bad&state=wrong")
    assert calls == []
    assert "state check" in client.get("/api/status").json["auth_error"]
    client.get("/login")
    with client.session_transaction() as session:
        state = session["oauth"]["state"]
    client.get(f"/callback?error=access_denied&state={state}")
    assert "declined" in client.get("/api/status").json["auth_error"]


def test_callback_does_not_collect(client, monkeypatch, vault):
    calls = []
    monkeypatch.setattr(vault.auth, "exchange", lambda *args: calls.append(args))
    client.get("/login")
    with client.session_transaction() as session:
        state = session["oauth"]["state"]
    assert client.get(f"/callback?code=valid&state={state}").status_code == 302
    assert calls == [("valid", False)]
    assert vault.state.list("job") == []


def test_csrf_host_and_origin_guards(client, csrf):
    assert client.post("/api/jobs", json={"kind": "backup"}).status_code == 403
    assert client.get("/api/status", headers={"Host": "evil.example"}).status_code == 403
    assert (
        client.post(
            "/api/jobs", json={"kind": "backup"}, headers={**csrf, "Origin": "https://evil.example"}
        ).status_code
        == 403
    )


def test_job_snapshot_download_import_and_verify(client, csrf, vault):
    response = client.post("/api/jobs", json={"kind": "backup"}, headers=csrf)
    assert response.status_code == 202
    for _ in range(100):
        job = client.get("/api/jobs/" + response.json["id"]).json
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.02)
    assert job["status"] == "succeeded", job
    snapshots = client.get("/api/snapshots").json["items"]
    assert len(snapshots) == 1
    assert "path" not in snapshots[0]
    identifier = snapshots[0]["id"]
    download = client.get(f"/api/snapshots/{identifier}/download")
    assert download.status_code == 200
    assert client.get(f"/api/snapshots/{identifier}/database").data.startswith(b"SQLite format 3")
    result = client.post(
        "/api/snapshots/import",
        headers=csrf,
        data={"file": (io.BytesIO(download.data), "../../anything.zip")},
    )
    assert result.status_code == 201
    assert vault.snapshot(result.json["id"])["path"].startswith(str(vault.backups))


def test_import_bad_archive_and_invalid_ids(client, csrf):
    assert (
        client.post(
            "/api/snapshots/import", headers=csrf, data={"file": (io.BytesIO(b"bad"), "bad.zip")}
        ).status_code
        == 400
    )
    assert client.get("/api/snapshots/unknown/download").status_code == 400
    assert client.get("/api/library/songs?limit=100000").json["limit"] == 100
    assert client.get("/api/statistics?kind=unknown").status_code == 400


def test_sync_requires_connection(client, csrf):
    assert client.post("/api/jobs", headers=csrf, json={"kind": "sync"}).status_code == 401


def test_placeholder_secret_key_is_replaced(config):
    from app import create_app

    app = create_app({**config, "APP_SECRET_KEY": "replace_with_a_random_secret"})
    assert app.secret_key != "replace_with_a_random_secret"
    assert len(app.secret_key) >= 32


def test_serve_reuses_running_server(monkeypatch):
    from spotify_musivault import cli

    opened = []
    monkeypatch.setattr(cli, "_already_running", lambda port: True)
    monkeypatch.setattr("webbrowser.open", opened.append)
    monkeypatch.setattr("waitress.serve", lambda *a, **k: (_ for _ in ()).throw(AssertionError()))
    assert cli._command_serve(type("Args", (), {"no_browser": False, "login": False})()) == 0
    assert opened == ["http://127.0.0.1:8888/"]


def test_already_running_is_false_when_nothing_listens():
    from spotify_musivault.cli import _already_running

    assert _already_running(1) is False


def test_client_id_setup_uses_pkce_without_a_secret(config, tmp_path, monkeypatch):
    from app import create_app

    # Never write to the developer's real .env.
    monkeypatch.setattr("app.settings.ROOT", tmp_path)
    app = create_app({**config, "SPOTIFY_CLIENT_ID": "", "SPOTIFY_CLIENT_SECRET": ""})
    auth = app.extensions["vault"].auth
    client = app.test_client()
    status = client.get("/api/status").json
    headers = {"X-CSRF-Token": status["csrf"]}
    assert status["configured"] is False
    assert client.get("/login").status_code == 401
    assert client.post("/api/client-id", json={"client_id": "a" * 32}).status_code == 403
    bad = client.post("/api/client-id", json={"client_id": "nope\nX=1"}, headers=headers)
    assert bad.status_code == 400
    assert not (tmp_path / ".env").exists()

    auth.save({"access_token": "from another app"})
    good = client.post("/api/client-id", json={"client_id": " " + "a" * 32}, headers=headers)
    assert good.status_code == 200
    assert "SPOTIFY_CLIENT_ID=" + "a" * 32 in (tmp_path / ".env").read_text()
    assert client.get("/api/status").json["configured"] is True
    assert auth.read() is None
    query = parse_qs(urlparse(client.get("/login").headers["Location"]).query)
    assert query["code_challenge_method"] == ["S256"]


def test_pkce_exchange_and_refresh_keep_rotated_token(config, monkeypatch, vault):
    import spotipy
    from spotipy.oauth2 import SpotifyPKCE

    vault.config["SPOTIFY_CLIENT_SECRET"] = ""
    sent = []

    def respond(self, method, url, data=None, **kwargs):
        sent.append(data)

        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                number = len(sent)
                return {
                    "access_token": f"access-{number}",
                    "refresh_token": f"refresh-{number}",
                    "expires_in": 0,
                    "scope": "user-library-read",
                }

        return Response()

    monkeypatch.setattr("requests.Session.request", respond)
    monkeypatch.setattr("requests.Session.post", lambda s, url, **k: respond(s, "POST", url, **k))
    monkeypatch.setattr(
        spotipy.Spotify, "current_user", lambda self: {"id": "me", "display_name": "Me"}
    )
    vault.auth.begin()
    verifier = vault.auth.verifier
    assert isinstance(vault.auth.oauth(), SpotifyPKCE)
    vault.auth.exchange("code")
    assert sent[0]["code_verifier"] == verifier
    assert "client_secret" not in sent[0]
    assert vault.auth.token() == "access-2"
    assert sent[1]["refresh_token"] == "refresh-1"
    assert vault.auth.read()["refresh_token"] == "refresh-2"
