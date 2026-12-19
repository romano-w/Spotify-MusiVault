import { useEffect, useState } from "react";
import {
  ArrowRight,
  Clock3,
  Disc3,
  Mic2,
  Music2,
  ShieldAlert,
} from "lucide-react";
import {
  Action,
  api,
  date,
  days,
  hours,
  Insights,
  PERIODS,
  plural,
  Row,
  Snapshot,
  Comparison,
} from "../api";
import {
  Artwork,
  BarList,
  Columns,
  Empty,
  Segmented,
  Skeleton,
  SpotifyLink,
} from "../components";

export function Statistics({
  snapshots,
  action,
  revision,
}: {
  snapshots: Snapshot[];
  action: Action;
  revision?: string;
}) {
  const [period, setPeriod] = useState("short_term");
  const [kind, setKind] = useState<"tracks" | "artists">("tracks");
  const [items, setItems] = useState<Row[]>();
  const [error, setError] = useState("");
  const [insights, setInsights] = useState<Insights>();

  useEffect(() => {
    let active = true;
    setItems(undefined);
    api<{ items: Row[] }>(`/statistics?kind=${kind}&period=${period}`)
      .then((d) => {
        if (!active) return;
        setItems(d.items);
        setError("");
      })
      .catch((e) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [period, kind, revision]);

  useEffect(() => {
    api<Insights>("/insights")
      .then(setInsights)
      .catch(() => undefined);
  }, [revision]);

  const summary = insights?.summary;
  return (
    <>
      <section className="panel">
        <div className="toolbar">
          <div>
            <h2>Your favorites, on repeat.</h2>
            <p className="muted flush">
              Spotify’s own rankings, not play counts.
              {items?.[0]?.created_at &&
                ` Captured ${date(items[0].created_at, "day")}.`}
            </p>
          </div>
          <div className="actions">
            <Segmented
              label="Top item type"
              value={kind}
              onChange={setKind}
              options={[
                { value: "tracks", label: "Tracks" },
                { value: "artists", label: "Artists" },
              ]}
            />
            <Segmented
              label="Time range"
              value={period}
              onChange={setPeriod}
              options={PERIODS}
            />
          </div>
        </div>
        {error && (
          <p role="alert" className="error-text">
            {error}
          </p>
        )}
        {!items ? (
          <Skeleton rows={4} />
        ) : !items.length ? (
          <Empty title="Discover your favorites">
            Sync your library to capture Spotify’s top tracks and artists.
          </Empty>
        ) : (
          <>
            <div className="podium">
              {items.slice(0, 3).map((r) => (
                <div className="podium-item" key={r.id}>
                  <Artwork
                    images={r.images}
                    size={160}
                    round={kind === "artists"}
                    icon={kind === "artists" ? Mic2 : Music2}
                  />
                  <span className="podium-rank">{r.rank}</span>
                  <strong>{r.name}</strong>
                  <small>
                    {kind === "tracks"
                      ? r.artists
                      : r.genres?.slice(0, 2).join(" · ") || "Artist"}
                  </small>
                </div>
              ))}
            </div>
            <ol className="rankings">
              {items.slice(3).map((r) => (
                <li className="ranking" key={r.id}>
                  <span className="rank">
                    {String(r.rank).padStart(2, "0")}
                  </span>
                  <Artwork
                    images={r.images}
                    size={40}
                    round={kind === "artists"}
                    icon={kind === "artists" ? Mic2 : Music2}
                  />
                  <div>
                    <strong>{r.name}</strong>
                    <small>
                      {kind === "tracks"
                        ? r.artists
                        : r.genres?.slice(0, 3).join(" · ") || "—"}
                    </small>
                  </div>
                  <SpotifyLink
                    url={r.spotify_url}
                    label={`Open ${r.name} in Spotify`}
                  />
                </li>
              ))}
            </ol>
          </>
        )}
      </section>

      {summary && summary.songs > 0 && (
        <section className="panel">
          <div className="section-heading">
            <div>
              <h2>Inside your liked songs</h2>
              <p className="muted flush">
                Collected since {date(summary.first_added, "day")}. With
                playlists included, your whole library runs{" "}
                {hours(summary.library_duration_ms)} across{" "}
                {plural(summary.library_tracks, "unique song")}.
              </p>
            </div>
          </div>
          <div className="stat-tiles">
            <div className="stat-tile">
              <Clock3 size={17} />
              <strong>{hours(summary.duration_ms)}</strong>
              <small>of liked music · {days(summary.duration_ms)}</small>
            </div>
            <div className="stat-tile">
              <Mic2 size={17} />
              <strong>{summary.artists.toLocaleString()}</strong>
              <small>different artists</small>
            </div>
            <div className="stat-tile">
              <Disc3 size={17} />
              <strong>{summary.albums.toLocaleString()}</strong>
              <small>albums represented</small>
            </div>
            <div className="stat-tile">
              <ShieldAlert size={17} />
              <strong>
                {Math.round((summary.explicit / summary.songs) * 100)}%
              </strong>
              <small>marked explicit</small>
            </div>
          </div>
          <div className="two-columns">
            <div>
              <h3 className="chart-title">Songs liked per year</h3>
              <Columns items={insights.by_year} unit="song" />
            </div>
            <div>
              <h3 className="chart-title">Release decade</h3>
              <Columns items={insights.by_decade} unit="song" />
            </div>
          </div>
          <div className="two-columns spaced">
            <div>
              <h3 className="chart-title">Most-liked artists</h3>
              <BarList
                items={insights.top_artists.map((a) => ({
                  key: a.id,
                  value: a.count || 0,
                  title: `${a.name}: ${plural(a.count || 0, "liked song")}`,
                  label: (
                    <>
                      <Artwork images={a.images} size={24} round icon={Mic2} />
                      <span className="truncate">{a.name}</span>
                    </>
                  ),
                }))}
              />
            </div>
            <div>
              <h3 className="chart-title">Genres you follow</h3>
              {insights.top_genres.length ? (
                <div className="genre-cloud">
                  {insights.top_genres.map((g, i) => (
                    <span
                      key={g.name}
                      className="chip"
                      style={{ fontSize: `${Math.max(11, 16 - i * 0.5)}px` }}
                      title={`${plural(g.count, "followed artist")}`}
                    >
                      {g.name} <small>{g.count}</small>
                    </span>
                  ))}
                </div>
              ) : (
                <p className="muted">
                  Genres appear once you follow artists on Spotify.
                </p>
              )}
            </div>
          </div>
        </section>
      )}

      <Compare snapshots={snapshots} action={action} />
    </>
  );
}

function Compare({
  snapshots,
  action,
}: {
  snapshots: Snapshot[];
  action: Action;
}) {
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [comparison, setComparison] = useState<Comparison>();

  // Default to the two most recent snapshots so a comparison is one click away.
  useEffect(() => {
    if (!before && !after && snapshots.length >= 2) {
      setBefore(snapshots[1].id);
      setAfter(snapshots[0].id);
    }
  }, [snapshots, before, after]);

  const run = () =>
    action(async () => {
      // Always diff from the older snapshot to the newer one, whichever order was picked.
      const [a, b] = [before, after]
        .map((id) => snapshots.find((s) => s.id === id)!)
        .sort((x, y) => x.captured_at.localeCompare(y.captured_at));
      setComparison(
        await api<Comparison>(
          `/snapshots/compare?before=${a.id}&after=${b.id}`,
        ),
      );
    });

  const option = (s: Snapshot) => (
    <option value={s.id} key={s.id}>
      {date(s.captured_at)} · {plural(s.counts.saved_tracks, "song")}
    </option>
  );
  return (
    <section className="panel">
      <h2>How your library changed</h2>
      <p className="muted">
        Compare two snapshots. Playlist order and duplicate songs are included.
      </p>
      {snapshots.length < 2 ? (
        <p className="muted">
          You need at least two snapshots to compare. Each sync creates one.
        </p>
      ) : (
        <div className="toolbar compare-bar">
          <select
            aria-label="Earlier snapshot"
            value={before}
            onChange={(e) => {
              setBefore(e.target.value);
              setComparison(undefined);
            }}
          >
            <option value="">Earlier snapshot</option>
            {snapshots.map(option)}
          </select>
          <ArrowRight size={18} className="muted" />
          <select
            aria-label="Later snapshot"
            value={after}
            onChange={(e) => {
              setAfter(e.target.value);
              setComparison(undefined);
            }}
          >
            <option value="">Later snapshot</option>
            {snapshots.map(option)}
          </select>
          <button
            disabled={!before || !after || before === after}
            onClick={() => void run()}
          >
            Compare snapshots
          </button>
        </div>
      )}
      {comparison && (
        <div className="comparison">
          <div className="stat-tiles">
            <div className="stat-tile">
              <strong className="positive">
                +{comparison.added_liked_songs.length}
              </strong>
              <small>Liked songs added</small>
            </div>
            <div className="stat-tile">
              <strong className="negative">
                −{comparison.removed_liked_songs.length}
              </strong>
              <small>Liked songs removed</small>
            </div>
            <div className="stat-tile">
              <strong>{comparison.changed_playlists.length}</strong>
              <small>Playlists changed</small>
            </div>
            <div className="stat-tile">
              <strong>
                +{comparison.added_playlists.length} / −
                {comparison.removed_playlists.length}
              </strong>
              <small>Playlists added / removed</small>
            </div>
          </div>
          <p>
            Playlists added: {comparison.added_playlists.join(", ") || "None"}
          </p>
          <p>
            Playlists removed:{" "}
            {comparison.removed_playlists.join(", ") || "None"}
          </p>
          {(
            [
              {
                label: "Liked songs added",
                songs: comparison.added_liked_songs,
              },
              {
                label: "Liked songs removed",
                songs: comparison.removed_liked_songs,
              },
            ] as const
          ).map(
            ({ label, songs }) =>
              songs.length > 0 && (
                <details key={label}>
                  <summary>
                    {label} ({songs.length.toLocaleString()})
                  </summary>
                  <ul className="diff-list">
                    {songs.map((s) => (
                      <li key={s.id}>{s.name}</li>
                    ))}
                  </ul>
                </details>
              ),
          )}
          {comparison.changed_playlists.map((p) => (
            <details key={p.id}>
              <summary>
                {p.name} ·{" "}
                {p.items_changed ? "Contents changed" : "Details changed"}
                {p.items_changed &&
                  ` (${p.before_items.length} → ${p.after_items.length} songs)`}
              </summary>
              <p>Changed details: {p.metadata_fields.join(", ") || "None"}</p>
              <div className="two-columns">
                <div>
                  <h3>Before</h3>
                  <ol>
                    {p.before_items.map((i, n) => (
                      <li key={n}>{i.name || i.uri || "Unavailable item"}</li>
                    ))}
                  </ol>
                </div>
                <div>
                  <h3>After</h3>
                  <ol>
                    {p.after_items.map((i, n) => (
                      <li key={n}>{i.name || i.uri || "Unavailable item"}</li>
                    ))}
                  </ol>
                </div>
              </div>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}
