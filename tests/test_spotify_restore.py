from app.spotify_restore import apply_restore_plan, build_restore_plan


class FakeSpotify:
    def __init__(self):
        self.calls = []

    def _post(self, path, payload):
        self.calls.append((path, payload))
        if path == "me/playlists":
            return {"id": "restored-1"}
        return {"snapshot_id": "new-snapshot"}


def test_restore_plan_is_safe_and_preserves_duplicates():
    reconstruction = {
        "playlists": [
            {
                "spotify_id": "old-1",
                "name": "My list",
                "public": False,
                "collaborative": False,
                "is_owned": True,
                "items": [
                    {"uri": "spotify:track:1", "restorable": True},
                    {"uri": "spotify:track:1", "restorable": True},
                    {"uri": "spotify:local:x", "restorable": False, "name": "Local"},
                ],
            },
            {"name": "Followed", "is_owned": False, "items": []},
        ]
    }

    plan = build_restore_plan(reconstruction)

    assert plan["counts"] == {"playlists": 1, "items": 2, "skipped_items": 1}
    assert plan["playlists"][0]["uris"] == ["spotify:track:1", "spotify:track:1"]
    assert plan["excluded_playlists"][0]["name"] == "Followed"


def test_apply_restore_uses_current_items_endpoint_and_batches():
    spotify = FakeSpotify()
    plan = {
        "playlists": [
            {
                "source_spotify_id": "old-1",
                "name": "My list",
                "description": "",
                "public": False,
                "collaborative": False,
                "uris": [f"spotify:track:{index}" for index in range(101)],
            }
        ]
    }

    result = apply_restore_plan(spotify, plan)

    assert result[0]["items"] == 101
    assert [call[0] for call in spotify.calls] == [
        "me/playlists",
        "playlists/restored-1/items",
        "playlists/restored-1/items",
    ]
    assert len(spotify.calls[1][1]["uris"]) == 100
    assert len(spotify.calls[2][1]["uris"]) == 1
