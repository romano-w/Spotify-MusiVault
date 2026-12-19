from app.spotify_api_services import get_playlist_items, get_user_playlists


class FakeSpotify:
    def __init__(self):
        self.paths = []

    def _get(self, path, **params):
        self.paths.append((path, params))
        return {"items": [], "next": None}


def test_playlist_reads_use_current_2026_endpoints():
    spotify = FakeSpotify()

    assert get_user_playlists(spotify) == []
    assert get_playlist_items(spotify, "playlist-1") == []
    assert spotify.paths == [
        ("me/playlists", {"limit": 50}),
        ("playlists/playlist-1/items", {"limit": 50}),
    ]
