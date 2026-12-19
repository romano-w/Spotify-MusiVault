import pytest

from app import create_app


@pytest.fixture
def config(tmp_path):
    return {
        "TESTING": True,
        "SPOTIFY_CLIENT_ID": "dummy",
        "SPOTIFY_CLIENT_SECRET": "dummy",
        "APP_SECRET_KEY": "test-session-secret",
        "SPOTIFY_REDIRECT_URI": "http://127.0.0.1:8888/callback",
        "MUSIVAULT_DATABASE_PATH": str(tmp_path / "library.db"),
        "MUSIVAULT_BACKUP_DIR": str(tmp_path / "backups"),
        "MUSIVAULT_STATE_DIR": str(tmp_path / "state"),
        "SPOTIFY_CACHE_PATH": str(tmp_path / "token.json"),
        "MUSIVAULT_CLOUD_REMOTE": "",
        # Never inherit a real synced folder from the developer's .env.
        "MUSIVAULT_CLOUD_FOLDER": "",
        "MUSIVAULT_CLOUD_RETENTION": 30,
        "MUSIVAULT_RETENTION": 30,
    }


@pytest.fixture
def app(config):
    return create_app(config)


@pytest.fixture
def client(app):
    with app.test_client() as client:
        yield client


@pytest.fixture
def vault(app):
    return app.extensions["vault"]


@pytest.fixture
def csrf(client):
    return {"X-CSRF-Token": client.get("/api/status").json["csrf"]}
