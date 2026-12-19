"""Time-based analytics over liked songs for the Trends page.

All bucketing happens in the viewer's local time: callers pass the browser's UTC offset
in minutes, which is applied to the naive UTC timestamps stored by the collector.
"""

import json
import statistics
from collections import Counter, defaultdict

from app.queries import TRACK_ARTISTS, _decode, query

MAX_OFFSET = 14 * 60
DRILL_LIMIT = 300


def _offset(minutes):
    try:
        value = int(minutes)
    except (TypeError, ValueError):
        value = 0
    return f"{max(-MAX_OFFSET, min(MAX_OFFSET, value)):+d} minutes"


def _liked(path, offset):
    """One row per liked song with its local like time, release year, and popularity."""
    return query(
        path,
        # Partial release dates get a mid-period day so ages aren't biased early.
        """SELECT st.track_id AS id, datetime(st.added_at, ?) AS liked,
                  julianday(datetime(st.added_at, ?)) - julianday(CASE
                    WHEN length(a.release_date)=4 THEN a.release_date || '-07-01'
                    WHEN length(a.release_date)=7 THEN a.release_date || '-15'
                    ELSE a.release_date END) AS age_days,
                  t.popularity
           FROM saved_tracks st JOIN tracks t ON t.id=st.track_id
           LEFT JOIN albums a ON a.id=t.album_id
           WHERE st.added_at IS NOT NULL""",
        (offset, offset),
    )


def trends(path, tz_minutes=0):
    offset = _offset(tz_minutes)
    liked = _liked(path, offset)
    daily = Counter(row["liked"][:10] for row in liked)
    weekday_hour = [[0] * 24 for _ in range(7)]
    for row in query(
        path,
        """SELECT CAST(strftime('%w', datetime(added_at, ?)) AS INTEGER) AS dow,
                  CAST(strftime('%H', datetime(added_at, ?)) AS INTEGER) AS hour,
                  COUNT(*) AS n
           FROM saved_tracks WHERE added_at IS NOT NULL GROUP BY dow, hour""",
        (offset, offset),
    ):
        weekday_hour[row["dow"]][row["hour"]] = row["n"]

    # Per-year song age (years between release and like) and today's popularity.
    ages, popularity = defaultdict(list), defaultdict(list)
    for row in liked:
        year = int(row["liked"][:4])
        # Negative ages are pre-saves of unreleased songs; count them as brand new.
        if row["age_days"] is not None:
            ages[year].append(max(0.0, row["age_days"]) / 365.25)
        if row["popularity"]:
            popularity[year].append(row["popularity"])

    # Artists per liked song, used for journeys, discovery, and genres.
    artist_rows = query(
        path,
        """SELECT st.track_id, datetime(st.added_at, ?) AS liked, ar.id, ar.name,
                  ar.images, ar.genres
           FROM saved_tracks st JOIN track_artists ta ON ta.track_id=st.track_id
           JOIN artists ar ON ar.id=ta.artist_id
           WHERE st.added_at IS NOT NULL""",
        (offset,),
    )
    artists, first_seen, per_artist_year = {}, {}, defaultdict(Counter)
    song_genres = defaultdict(set)
    for row in artist_rows:
        year = row["liked"][:4]
        artists.setdefault(row["id"], row)
        per_artist_year[row["id"]][year] += 1
        if row["id"] not in first_seen or row["liked"] < first_seen[row["id"]]:
            first_seen[row["id"]] = row["liked"]
        try:
            genres = json.loads(row["genres"] or "[]") or []
        except ValueError:
            genres = []
        song_genres[(row["track_id"], year)].update(g for g in genres if isinstance(g, str))

    years = sorted({row["liked"][:4] for row in liked})
    totals = {name: sum(c.values()) for name, c in per_artist_year.items()}
    journeys = []
    for artist_id in sorted(totals, key=lambda a: (-totals[a], artists[a]["name"].casefold()))[:12]:
        row = _decode(dict(artists[artist_id]), "images")
        journeys.append(
            {
                "id": artist_id,
                "name": row["name"],
                "images": row["images"],
                "total": totals[artist_id],
                "first_liked": first_seen[artist_id],
                "by_year": [per_artist_year[artist_id][y] for y in years],
            }
        )

    discovered = Counter(liked_at[:4] for liked_at in first_seen.values())
    genre_year = defaultdict(Counter)
    for (_, year), genres in song_genres.items():
        for genre in genres:
            genre_year[genre][year] += 1
    top_genres = sorted(genre_year, key=lambda g: (-sum(genre_year[g].values()), g))[:12]
    songs_per_year = Counter(row["liked"][:4] for row in liked)

    return {
        "years": years,
        "daily": [{"date": day, "count": count} for day, count in sorted(daily.items())],
        "weekday_hour": weekday_hour,
        "by_year": [
            {
                "year": year,
                "songs": songs_per_year[year],
                "new_artists": discovered[year],
                "median_age": (
                    round(statistics.median(ages[int(year)]), 2) if ages[int(year)] else None
                ),
                "fresh_share": (
                    round(sum(a < 1 for a in ages[int(year)]) / len(ages[int(year)]), 3)
                    if ages[int(year)]
                    else None
                ),
                "popularity": (
                    round(statistics.mean(popularity[int(year)]), 1)
                    if popularity[int(year)]
                    else None
                ),
            }
            for year in years
        ],
        "journeys": journeys,
        "genres": [
            {
                "name": genre,
                "total": sum(genre_year[genre].values()),
                # Share of that year's liked songs, so busy years don't dominate.
                "share": [
                    round(genre_year[genre][y] / songs_per_year[y], 4) if songs_per_year[y] else 0
                    for y in years
                ],
                "counts": [genre_year[genre][y] for y in years],
            }
            for genre in top_genres
        ],
    }


def trend_songs(path, tz_minutes=0, start=None, end=None, artist_id=None, genre=None):
    """Songs behind a chart mark: a date range, an artist, and/or a genre."""
    offset = _offset(tz_minutes)
    clauses, params = [], [offset]
    if start:
        clauses.append("liked >= ?")
        params.append(str(start)[:19])
    if end:
        clauses.append("liked < ?")
        params.append(str(end)[:19])
    if artist_id:
        clauses.append("id IN (SELECT track_id FROM track_artists WHERE artist_id=?)")
        params.append(str(artist_id))
    if genre:
        clauses.append(
            """id IN (SELECT ta.track_id FROM track_artists ta JOIN artists ar
               ON ar.id=ta.artist_id, json_each(CASE WHEN json_valid(ar.genres)
               THEN ar.genres ELSE '[]' END) g WHERE g.value=?)"""
        )
        params.append(str(genre))
    if not clauses:
        raise ValueError("Choose a period, artist, or genre.")
    base = f"""SELECT t.id,t.name,t.spotify_url,t.duration_ms,t.explicit,a.name AS album,
                      a.images,datetime(st.added_at, ?) AS liked,{TRACK_ARTISTS} AS artists
               FROM saved_tracks st JOIN tracks t ON t.id=st.track_id
               LEFT JOIN albums a ON a.id=t.album_id"""
    where = " AND ".join(clauses)
    total = query(path, f"SELECT COUNT(*) AS n FROM ({base}) WHERE {where}", params)[0]["n"]
    rows = query(
        path,
        f"SELECT * FROM ({base}) WHERE {where} ORDER BY liked DESC LIMIT {DRILL_LIMIT}",
        params,
    )
    return {"items": [_decode(row, "images") for row in rows], "total": total}
