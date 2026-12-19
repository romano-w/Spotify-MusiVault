import { useEffect, useState } from "react";
import {
  Archive,
  ArrowRight,
  AudioLines,
  Clock3,
  Cloud,
  FolderHeart,
  Heart,
  History,
  Mic2,
  ShieldCheck,
} from "lucide-react";
import {
  ago,
  api,
  cloudTarget,
  date,
  days,
  hours,
  Insights,
  Job,
  Page,
  plural,
  Row,
  Snapshot,
  Status,
} from "../api";
import { Artwork, Badge, JobList, SpotifyLink } from "../components";

export function Overview({
  status,
  snapshots,
  jobs,
  go,
}: {
  status: Status;
  snapshots: Snapshot[];
  jobs: Job[];
  go: (tab: string) => void;
}) {
  const revision = status.latest_sync?.id;
  const [recent, setRecent] = useState<Row[]>([]);
  const [favorites, setFavorites] = useState<Row[]>([]);
  const [insights, setInsights] = useState<Insights>();
  useEffect(() => {
    let active = true;
    Promise.all([
      api<Page>("/library/songs?sort=newest&limit=8"),
      api<{ items: Row[] }>("/statistics?kind=artists&period=short_term"),
      api<Insights>("/insights"),
    ])
      .then(([songs, artists, summary]) => {
        if (!active) return;
        setRecent(songs.items);
        setFavorites(artists.items.slice(0, 6));
        setInsights(summary);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [revision]);

  const hasLibrary =
    (status.totals.liked_songs || 0) + (status.totals.playlists || 0) > 0;
  const latest = snapshots[0];
  const metrics = [
    { key: "liked_songs", name: "Liked songs", icon: Heart, tab: "library" },
    { key: "playlists", name: "Playlists", icon: FolderHeart, tab: "library" },
    {
      key: "followed_artists",
      name: "Followed artists",
      icon: Mic2,
      tab: "library",
    },
    { key: "backups", name: "Local snapshots", icon: Archive, tab: "backups" },
  ];
  return (
    <>
      <section className="hero">
        <div>
          <span className="hero-label">
            <ShieldCheck size={15} /> MADE TO KEEP
          </span>
          <h2>
            Your taste evolves.
            <br />
            Your collection stays.
          </h2>
          <p>
            {status.latest_sync
              ? `Last collected ${ago(status.latest_sync.finished_at)}. Your local library is ready to explore.`
              : hasLibrary
                ? `Your archive holds ${status.totals.liked_songs.toLocaleString()} liked songs${latest ? `, last backed up ${ago(latest.captured_at)}` : ""}. Browse it anytime, even offline.`
                : "Connect your Spotify account, collect your library, and make your first verified backup."}
          </p>
          <div className="hero-actions">
            {hasLibrary || status.connected ? (
              <button className="light" onClick={() => go("library")}>
                Explore your library
                <ArrowRight size={17} />
              </button>
            ) : (
              <button
                className="light"
                onClick={() => window.location.assign("/login")}
                disabled={!status.configured}
              >
                Connect Spotify
                <ArrowRight size={17} />
              </button>
            )}
            {!status.configured && (
              <button className="text-button" onClick={() => go("settings")}>
                Finish setup in Settings →
              </button>
            )}
            {status.configured && !status.connected && hasLibrary && (
              <a className="text-button" href="/login">
                Connect Spotify to refresh →
              </a>
            )}
          </div>
        </div>
        <div className="record-scene" aria-hidden="true">
          <div className="record-sleeve">
            <span>
              THE
              <br />
              COLLECTION
            </span>
            <small>VOL. 001 — YOURS, ALWAYS.</small>
          </div>
          <div className="vinyl">
            <div className="vinyl-label">
              <AudioLines size={35} />
              <span>MUSIVAULT</span>
              <i />
            </div>
          </div>
        </div>
      </section>
      <div className="metrics">
        <button
          className="metric featured"
          onClick={() => go("statistics")}
          title="Liked songs plus every song in your playlists, each counted once"
        >
          <div>
            <span>Hours of music</span>
            <Clock3 size={18} />
          </div>
          <strong>
            {insights
              ? Math.round(
                  insights.summary.library_duration_ms / 3600000,
                ).toLocaleString()
              : "—"}
          </strong>
          <small>
            {insights?.summary.library_tracks
              ? `${plural(insights.summary.library_tracks, "song")} · ${days(insights.summary.library_duration_ms)}`
              : "Across your whole library"}
          </small>
        </button>
        {metrics.map(({ key, name, icon: Icon, tab }) => (
          <button className="metric" key={key} onClick={() => go(tab)}>
            <div>
              <span>{name}</span>
              <Icon size={18} />
            </div>
            <strong>
              {(key === "backups"
                ? snapshots.length
                : status.totals[key] || 0
              ).toLocaleString()}
            </strong>
            <small>
              {key === "backups"
                ? latest
                  ? `Latest ${ago(latest.captured_at)}`
                  : "No archive yet"
                : key === "liked_songs" && insights?.summary.duration_ms
                  ? `${hours(insights.summary.duration_ms)} of liked music`
                  : key === "playlists" && status.totals.tracks
                    ? `${status.totals.tracks.toLocaleString()} unique tracks`
                    : "In your collected library"}
            </small>
          </button>
        ))}
      </div>
      {recent.length > 0 && (
        <section className="panel">
          <div className="section-heading">
            <h2>Recently liked</h2>
            <button
              className="text-button inline"
              onClick={() => go("library")}
            >
              See all <ArrowRight size={14} />
            </button>
          </div>
          <div className="shelf">
            {recent.map((r) => (
              <a
                key={r.id}
                className="shelf-item"
                href={r.spotify_url}
                target="_blank"
                rel="noreferrer"
                title={`${r.name} — ${r.artists || ""}`}
              >
                <Artwork images={r.images} size={132} />
                <strong>{r.name}</strong>
                <small>{r.artists}</small>
                <small className="shelf-date">
                  <Clock3 size={11} /> {ago(r.added_at)}
                </small>
              </a>
            ))}
          </div>
        </section>
      )}
      <div className="two-columns">
        <section className="panel">
          <div className="section-heading">
            <h2>Backup health</h2>
            <ShieldCheck size={19} />
          </div>
          <div className="health-row">
            <span className="health-icon">
              <Archive size={22} />
            </span>
            <div>
              <strong>Local archive</strong>
              <small title={latest ? date(latest.captured_at) : undefined}>
                {latest
                  ? `Captured ${ago(latest.captured_at)}`
                  : "Create your first snapshot"}
              </small>
            </div>
            <Badge
              tone={
                !latest
                  ? "warn"
                  : latest.local_status === "failed"
                    ? "bad"
                    : "good"
              }
            >
              {latest?.local_status === "failed"
                ? "Verification failed"
                : latest
                  ? "Verified"
                  : "No backup"}
            </Badge>
          </div>
          <div className="health-row">
            <span className="health-icon">
              <Cloud size={22} />
            </span>
            <div>
              <strong>Cloud copy</strong>
              <small>
                {cloudTarget(status.setup) ||
                  "Optional Google Drive replication"}
              </small>
            </div>
            <Badge
              tone={
                !cloudTarget(status.setup)
                  ? "neutral"
                  : latest?.cloud_status === "verified"
                    ? "good"
                    : latest?.cloud_status === "failed"
                      ? "bad"
                      : "warn"
              }
            >
              {cloudTarget(status.setup)
                ? latest?.cloud_status || "Not uploaded"
                : "Not configured"}
            </Badge>
          </div>
          <button className="text-button" onClick={() => go("backups")}>
            Manage backups <ArrowRight size={15} />
          </button>
        </section>
        <section className="panel">
          <div className="section-heading">
            <h2>{favorites.length ? "On repeat lately" : "Recent activity"}</h2>
            {favorites.length ? (
              <button
                className="text-button inline"
                onClick={() => go("statistics")}
              >
                All favorites <ArrowRight size={14} />
              </button>
            ) : (
              <History size={18} />
            )}
          </div>
          {favorites.length ? (
            <div className="artist-grid">
              {favorites.map((a) => (
                <div key={a.id} className="artist-chip">
                  <Artwork images={a.images} size={56} round icon={Mic2} />
                  <div>
                    <strong>{a.name}</strong>
                    <small>
                      #{a.rank} · {a.genres?.[0] || "artist"}
                    </small>
                  </div>
                  <SpotifyLink
                    url={a.spotify_url}
                    label={`Open ${a.name} in Spotify`}
                  />
                </div>
              ))}
            </div>
          ) : (
            <JobList jobs={jobs.slice(0, 3)} compact />
          )}
        </section>
      </div>
      {favorites.length > 0 && (
        <section className="panel">
          <div className="section-heading">
            <h2>Recent activity</h2>
            <History size={18} />
          </div>
          <JobList jobs={jobs.slice(0, 3)} compact />
        </section>
      )}
    </>
  );
}
