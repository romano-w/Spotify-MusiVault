"""Spotify MusiVault application package."""

from typing import Any


def create_app(config_object: Any = None):
    """Import the Flask application lazily.

    Backup and restore commands do not need Spotify or Flask configuration, so
    importing a utility module must not eagerly construct the web application.
    """

    from app.app import create_app as app_factory

    return app_factory(config_object)


__all__ = ["create_app"]
