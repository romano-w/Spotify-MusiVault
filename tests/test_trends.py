import sqlite3

import pytest

from app.trends import trend_songs, trends
from tests.test_queries import synced  # noqa: F401  (fixture)


def test_trends_bucket_in_local_time(synced):  # noqa: F811
    # Liked 2026-08-01 12:00 UTC: 13:00 in UTC+1 and 23:00 the day before in UTC-13.
    plus_one = trends(synced, 60)
    assert plus_one["daily"] == [{"date": "2026-08-01", "count": 1}]
    assert plus_one["weekday_hour"][6][13] == 1  # Saturday
    minus_thirteen = trends(synced, -13 * 60)
    assert minus_thirteen["daily"] == [{"date": "2026-07-31", "count": 1}]


def test_trends_summaries(synced):  # noqa: F811
    result = trends(synced, 0)
    year = result["by_year"][0]
    assert year["year"] == "2026" and year["songs"] == 1 and year["new_artists"] == 1
    assert result["journeys"][0]["name"] == "Test artist"
    assert result["journeys"][0]["by_year"] == [1]


def test_genres_share_and_drilldown(synced):  # noqa: F811
    with sqlite3.connect(synced) as db:
        db.execute("""UPDATE artists SET genres='["test pop"]' WHERE id='a1'""")
    genre = trends(synced, 0)["genres"][0]
    assert genre == {"name": "test pop", "total": 1, "share": [1.0], "counts": [1]}
    songs = trend_songs(synced, 0, genre="test pop", start="2026-01-01", end="2027-01-01")
    assert [s["name"] for s in songs["items"]] == ["Test song"]


def test_drilldown_filters(synced, client):  # noqa: F811
    assert trend_songs(synced, 0, start="2026-08-01", end="2026-08-02")["total"] == 1
    assert trend_songs(synced, 0, start="2026-08-02", end="2026-08-03")["total"] == 0
    assert trend_songs(synced, 0, artist_id="a1")["items"][0]["artists"] == "Test artist"
    with pytest.raises(ValueError):
        trend_songs(synced, 0)
    assert client.get("/api/trends/songs?artist=a1&tz=abc").json["total"] == 1
    assert client.get("/api/trends?tz=99999").status_code == 200
