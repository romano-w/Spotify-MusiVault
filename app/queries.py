"""Bounded read-only queries for the offline dashboard."""

import json
import sqlite3
from contextlib import closing

TRACK_ARTISTS = """(SELECT group_concat(ar.name, ', ') FROM artists ar
    JOIN track_artists ta ON ar.id=ta.artist_id WHERE ta.track_id=t.id)"""

# Each section declares its base query, the text searched, and its allowed sort orders.
SECTIONS = {
    "songs": {
        # Group artists once; a per-row subquery is ~2x slower across a large library.
        "sql": """SELECT t.id,t.name,t.spotify_url,t.duration_ms,t.explicit,a.name AS album,
                 a.images,st.added_at,c.artists
                 FROM saved_tracks st JOIN tracks t ON t.id=st.track_id
                 LEFT JOIN albums a ON a.id=t.album_id
                 LEFT JOIN (SELECT ta.track_id, group_concat(ar.name, ', ') AS artists
                            FROM track_artists ta JOIN artists ar ON ar.id=ta.artist_id
                            GROUP BY ta.track_id) c ON c.track_id=t.id""",
        "search": "COALESCE(name,'') || ' ' || COALESCE(artists,'') || ' ' || COALESCE(album,'')",
        "sorts": {
            "name": "name COLLATE NOCASE",
            "newest": "added_at DESC",
            "oldest": "added_at",
            "artist": "artists COLLATE NOCASE, name COLLATE NOCASE",
            "longest": "duration_ms DESC",
        },
    },
    "playlists": {
        "sql": """SELECT p.id,p.name,p.spotify_url,p.images,p.description,p.public,p.collaborative,
                 pc.is_owned,pc.items_captured_at,pc.item_count FROM playlists p
                 JOIN playlist_captures pc ON pc.playlist_id=p.id WHERE pc.active=1""",
        "search": "COALESCE(name,'') || ' ' || COALESCE(description,'')",
        "sorts": {
            "name": "name COLLATE NOCASE",
            "largest": "COALESCE(item_count, -1) DESC",
            "owned": "is_owned DESC, name COLLATE NOCASE",
        },
    },
    "artists": {
        "sql": """SELECT a.id,a.name,a.spotify_url,a.images,a.genres FROM artists a
                 JOIN user_followed_artists u ON u.artist_id=a.id""",
        "search": "COALESCE(name,'') || ' ' || COALESCE(genres,'')",
        "sorts": {"name": "name COLLATE NOCASE"},
    },
    "items": {
        "sql": f"""SELECT pi.id,pi.name,pi.position,pi.is_local,pi.uri,pi.added_at,t.spotify_url,
                 t.duration_ms,t.explicit,a.images,a.name AS album,{TRACK_ARTISTS} AS artists
                 FROM playlist_items pi
                 LEFT JOIN tracks t ON t.id=pi.track_id LEFT JOIN albums a ON a.id=t.album_id
                 WHERE pi.playlist_id=?""",
        "search": "COALESCE(name,'') || ' ' || COALESCE(artists,'') || ' ' || COALESCE(album,'')",
        "sorts": {"position": "position"},
    },
}


def query(path, sql, params=()):
    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, params)]


def _decode(row, *keys):
    for key in keys:
        try:
            row[key] = json.loads(row.get(key) or "[]") or []
        except (TypeError, ValueError):
            row[key] = []
    return row


def library(path, kind, search="", sort="name", offset=0, limit=50, playlist_id=None):
    section = SECTIONS.get(kind)
    if section is None:
        raise ValueError("Unknown library section.")
    params = [playlist_id] if kind == "items" else []
    sql = f"SELECT * FROM ({section['sql']})"
    terms = search.strip()[:200].split()
    if terms:
        # Every word must match somewhere (title, artist, album, genre, or description).
        sql += " WHERE " + " AND ".join(f"({section['search']}) LIKE ?" for _ in terms)
        params.extend(f"%{term}%" for term in terms)
    total = query(path, f"SELECT COUNT(*) AS total FROM ({sql})", params)[0]["total"]
    order = section["sorts"].get(sort) or next(iter(section["sorts"].values()))
    rows = query(path, sql + f" ORDER BY {order},id LIMIT ? OFFSET ?", [*params, limit, offset])
    for row in rows:
        _decode(row, "images", *(["genres"] if kind == "artists" else []))
    return {"items": rows, "total": total, "offset": offset, "limit": limit}


def totals(path):
    tables = {
        "liked_songs": "saved_tracks",
        "followed_artists": "user_followed_artists",
        "tracks": "tracks",
        "albums": "albums",
    }
    result = {
        name: query(path, f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
        for name, table in tables.items()
    }
    result["playlists"] = query(path, "SELECT COUNT(*) AS n FROM playlist_captures WHERE active=1")[
        0
    ]["n"]
    return result


def top_items(path, kind, period):
    if kind not in ("tracks", "artists") or period not in (
        "short_term",
        "medium_term",
        "long_term",
    ):
        raise ValueError("Invalid top-items selection.")
    if kind == "tracks":
        sql = f"""SELECT t.id,t.name,t.spotify_url,t.duration_ms,u.rank,u.created_at,
                  al.name AS album,al.images,{TRACK_ARTISTS} AS artists
                  FROM user_top_tracks u JOIN tracks t ON t.id=u.track_id
                  LEFT JOIN albums al ON al.id=t.album_id
                  WHERE u.time_range=? ORDER BY u.rank LIMIT 50"""
    else:
        sql = """SELECT t.id,t.name,t.spotify_url,t.images,t.genres,u.rank,u.created_at
                 FROM user_top_artists u JOIN artists t ON t.id=u.artist_id
                 WHERE u.time_range=? ORDER BY u.rank LIMIT 50"""
    return [_decode(row, "images", "genres") for row in query(path, sql, (period,))]


def insights(path):
    """Aggregate facts about the liked-songs library for the Statistics page."""
    summary = query(
        path,
        """SELECT COUNT(*) AS songs, COALESCE(SUM(t.duration_ms),0) AS duration_ms,
           COALESCE(SUM(t.explicit),0) AS explicit, COUNT(DISTINCT t.album_id) AS albums,
           MIN(st.added_at) AS first_added, MAX(st.added_at) AS last_added
           FROM saved_tracks st JOIN tracks t ON t.id=st.track_id""",
    )[0]
    summary["artists"] = query(
        path,
        """SELECT COUNT(DISTINCT ta.artist_id) AS n FROM saved_tracks st
           JOIN track_artists ta ON ta.track_id=st.track_id""",
    )[0]["n"]
    # Whole library: liked songs plus songs in active playlists, each track counted once.
    library_total = query(
        path,
        """SELECT COUNT(*) AS tracks, COALESCE(SUM(duration_ms),0) AS duration_ms
           FROM tracks WHERE id IN (
             SELECT track_id FROM saved_tracks
             UNION
             SELECT pi.track_id FROM playlist_items pi
             JOIN playlist_captures pc ON pc.playlist_id=pi.playlist_id
             WHERE pc.active=1 AND pi.track_id IS NOT NULL)""",
    )[0]
    summary["library_tracks"] = library_total["tracks"]
    summary["library_duration_ms"] = library_total["duration_ms"]
    by_year = query(
        path,
        """SELECT substr(added_at,1,4) AS label, COUNT(*) AS count FROM saved_tracks
           WHERE added_at IS NOT NULL GROUP BY label ORDER BY label""",
    )
    by_decade = query(
        path,
        """SELECT (CAST(substr(a.release_date,1,4) AS INTEGER)/10)*10 AS decade, COUNT(*) AS count
           FROM saved_tracks st JOIN tracks t ON t.id=st.track_id JOIN albums a ON a.id=t.album_id
           WHERE length(a.release_date)>=4 AND CAST(substr(a.release_date,1,4) AS INTEGER)>1900
           GROUP BY decade ORDER BY decade""",
    )
    top_artists = [
        _decode(row, "images")
        for row in query(
            path,
            """SELECT ar.id,ar.name,ar.spotify_url,ar.images,COUNT(*) AS count
               FROM saved_tracks st JOIN track_artists ta ON ta.track_id=st.track_id
               JOIN artists ar ON ar.id=ta.artist_id
               GROUP BY ar.id ORDER BY count DESC, ar.name COLLATE NOCASE LIMIT 10""",
        )
    ]
    genres = {}
    for row in query(
        path,
        """SELECT a.genres FROM artists a JOIN user_followed_artists u ON u.artist_id=a.id
           WHERE a.genres IS NOT NULL""",
    ):
        for genre in _decode(row, "genres")["genres"]:
            if isinstance(genre, str):
                genres[genre] = genres.get(genre, 0) + 1
    return {
        "summary": summary,
        "by_year": by_year,
        "by_decade": [{"label": f"{row['decade']}s", "count": row["count"]} for row in by_decade],
        "top_artists": top_artists,
        "top_genres": [
            {"name": name, "count": count}
            for name, count in sorted(genres.items(), key=lambda g: (-g[1], g[0]))[:12]
        ],
    }
