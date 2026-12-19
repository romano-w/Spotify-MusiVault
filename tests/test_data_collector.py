import pytest

from app.data_collector import SpotifyDataCollector


class FailingExactStorage:
    def replace_playlist_items(self, playlist_id, items):
        raise RuntimeError("disk full")

    def link_playlist_tracks(self, playlist_id, items):  # pragma: no cover
        raise AssertionError("legacy write must not hide an exact-storage failure")


def test_exact_playlist_storage_failure_propagates():
    collector = SpotifyDataCollector.__new__(SpotifyDataCollector)
    collector.storage = FailingExactStorage()
    collector.stats = {"errors": 0}

    with pytest.raises(RuntimeError, match="disk full"):
        collector._process_playlist_tracks("playlist-1", [])
