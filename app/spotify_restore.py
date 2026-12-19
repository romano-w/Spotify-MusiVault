"""Recreate Spotify playlists from a verified MusiVault reconstruction document."""

from __future__ import annotations

from typing import Any


def build_restore_plan(
    reconstruction: dict,
    *,
    include_collaborative: bool = False,
    include_legacy_unknown: bool = False,
) -> dict:
    """Return exactly what can and cannot be recreated without changing Spotify."""

    planned = []
    excluded = []
    for playlist in reconstruction.get("playlists", []):
        owned = playlist.get("is_owned")
        collaborative = bool(playlist.get("collaborative"))
        eligible = owned is True
        if include_collaborative and collaborative:
            eligible = True
        if include_legacy_unknown and owned is None:
            eligible = True
        if not eligible:
            excluded.append({"name": playlist.get("name"), "reason": "not confirmed as owned"})
            continue

        restorable = []
        skipped = []
        for item in playlist.get("items", []):
            uri = item.get("uri")
            if (
                item.get("restorable")
                and isinstance(uri, str)
                and uri.startswith(("spotify:track:", "spotify:episode:"))
            ):
                restorable.append(uri)
            else:
                skipped.append(
                    {
                        "position": item.get("position"),
                        "name": item.get("name"),
                        "uri": uri,
                        "reason": "local, unavailable, or missing Spotify URI",
                    }
                )
        planned.append(
            {
                "source_spotify_id": playlist.get("spotify_id"),
                "name": playlist.get("name") or "Recovered playlist",
                "description": playlist.get("description") or "",
                "public": bool(playlist.get("public")) and not collaborative,
                "collaborative": collaborative,
                "uris": restorable,
                "skipped_items": skipped,
            }
        )

    return {
        "playlists": planned,
        "excluded_playlists": excluded,
        "counts": {
            "playlists": len(planned),
            "items": sum(len(p["uris"]) for p in planned),
            "skipped_items": sum(len(p["skipped_items"]) for p in planned),
        },
    }


def _post(spotify_client: Any, path: str, payload: dict) -> dict:
    poster = getattr(spotify_client, "_post", None)
    if poster is None:
        raise RuntimeError("The Spotify client does not support direct Web API requests.")
    return poster(path, payload=payload)


def apply_restore_plan(
    spotify_client: Any, plan: dict, *, checkpoint=None, progress=None
) -> list[dict]:
    """Create new playlists and add restorable items in API-sized batches."""

    restored = []
    for playlist in plan.get("playlists", []):
        if progress:
            progress("restoring playlists", len(restored), len(plan["playlists"]))
        collaborative = bool(playlist.get("collaborative"))
        public = bool(playlist.get("public")) and not collaborative
        entry = {
            "source_spotify_id": playlist.get("source_spotify_id"),
            "name": playlist["name"],
            "items": 0,
            "status": "creating; outcome may be uncertain if interrupted",
        }
        restored.append(entry)
        if checkpoint:
            checkpoint(restored)
        created = _post(
            spotify_client,
            "me/playlists",
            {
                "name": playlist["name"],
                "description": playlist.get("description", ""),
                "public": public,
                "collaborative": collaborative,
            },
        )
        playlist_id = created["id"]
        entry.update(restored_spotify_id=playlist_id, status="adding items")
        if checkpoint:
            checkpoint(restored)
        uris = playlist.get("uris", [])
        for offset in range(0, len(uris), 100):
            entry.update(
                pending_offset=offset,
                status="adding items; pending batch may be uncertain if interrupted",
            )
            if checkpoint:
                checkpoint(restored)
            _post(
                spotify_client,
                f"playlists/{playlist_id}/items",
                {"uris": uris[offset : offset + 100]},
            )
            entry.update(items=min(offset + 100, len(uris)), pending_offset=None)
            if checkpoint:
                checkpoint(restored)
        entry.update(status="complete")
        if checkpoint:
            checkpoint(restored)
    return restored
