import copy

import pytest

from app.queries import insights, library, top_items
from app.service import compare_snapshots
from tests.browser_server import BrowserSpotify


@pytest.fixture
def synced(vault, monkeypatch):
    monkeypatch.setattr(vault.auth, "client", lambda **kwargs: BrowserSpotify())
    job = vault.submit("sync", background=False)
    assert job["status"] == "succeeded", job
    return vault.database


def test_search_matches_artist_album_and_every_word(synced):
    assert library(synced, "songs", "test artist")["total"] == 1
    assert library(synced, "songs", "album")["total"] == 1
    assert library(synced, "songs", "artist missing")["total"] == 0
    song = library(synced, "songs")["items"][0]
    assert song["artists"] == "Test artist"
    assert song["album"] == "Test album"


def test_unknown_sort_falls_back_and_unknown_section_rejected(synced):
    assert library(synced, "songs", sort="; DROP TABLE tracks")["total"] == 1
    assert library(synced, "playlists", sort="largest")["items"][0]["name"] == "Test playlist"
    with pytest.raises(ValueError):
        library(synced, "nope")


def test_playlist_items_include_artists_and_order(synced):
    items = library(synced, "items", playlist_id="p1")["items"]
    assert [i["position"] for i in items] == [0, 1]
    assert library(synced, "items", "test song", playlist_id="p1")["total"] == 2


def test_top_items_include_artists_and_images(synced):
    track = top_items(synced, "tracks", "short_term")[0]
    assert track["artists"] == "Test artist" and track["images"] == []
    artist = top_items(synced, "artists", "short_term")[0]
    assert artist["name"] == "Test artist" and artist["genres"] == []


def test_insights_summarize_liked_songs(synced, client):
    result = insights(synced)
    assert result["summary"]["songs"] == 1
    assert result["summary"]["duration_ms"] == 184000
    # Playlist p1 holds the same liked track twice; the library total counts it once.
    assert result["summary"]["library_tracks"] == 1
    assert result["summary"]["library_duration_ms"] == 184000
    assert result["by_year"] == [{"label": "2026", "count": 1}]
    assert result["top_artists"][0]["name"] == "Test artist"
    assert client.get("/api/insights").json["summary"]["artists"] == 1


def test_compare_names_liked_song_changes():
    before = {"playlists": [], "saved_tracks": [{"spotify_id": "a", "name": "Alpha"}]}
    after = copy.deepcopy(before)
    after["saved_tracks"] = [{"spotify_id": "b", "name": "Beta"}]
    result = compare_snapshots(before, after)
    assert result["added_liked_songs"] == [{"id": "b", "name": "Beta"}]
    assert result["removed_liked_songs"] == [{"id": "a", "name": "Alpha"}]
