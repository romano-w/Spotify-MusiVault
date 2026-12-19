import { useEffect, useMemo, useRef, useState } from "react";
import {
  CalendarDays,
  Flame,
  Mic2,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Trophy,
  X,
} from "lucide-react";
import { api, date, duration, plural, Row } from "../api";
import {
  Artwork,
  Empty,
  Segmented,
  Skeleton,
  SpotifyLink,
} from "../components";
import {
  Calendar,
  LineChart,
  Legend,
  Matrix,
  Point,
  Spark,
  Timeline,
} from "../charts";

type Trends = {
  years: string[];
  daily: { date: string; count: number }[];
  weekday_hour: number[][];
  by_year: {
    year: string;
    songs: number;
    new_artists: number;
    median_age: number | null;
    fresh_share: number | null;
    popularity: number | null;
  }[];
  journeys: {
    id: string;
    name: string;
    images: Row["images"];
    total: number;
    first_liked: string;
    by_year: number[];
  }[];
  genres: { name: string; total: number; share: number[]; counts: number[] }[];
};
type Drill = { title: string; params: Record<string, string> };

const TZ = String(-new Date().getTimezoneOffset());
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const monthName = (key: string) =>
  new Date(key + "-15T12:00:00Z").toLocaleString(undefined, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
const nextMonth = (key: string) => {
  const [y, m] = key.split("-").map(Number);
  return m === 12 ? `${y + 1}-01` : `${y}-${String(m + 1).padStart(2, "0")}`;
};
const nextDay = (day: string) => {
  const d = new Date(day + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
};
const hourLabel = (h: number) =>
  new Date(Date.UTC(2020, 0, 1, h)).toLocaleTimeString(undefined, {
    hour: "numeric",
    timeZone: "UTC",
  });

export function TrendsPage({ revision }: { revision?: string }) {
  const [data, setData] = useState<Trends>();
  const [error, setError] = useState("");
  const [range, setRange] = useState<"all" | "3y" | "1y">("all");
  const [metric, setMetric] = useState<"monthly" | "growth">("monthly");
  const [year, setYear] = useState<string>();
  const [genreMode, setGenreMode] = useState<"share" | "counts">("share");
  const [drill, setDrill] = useState<Drill>();

  useEffect(() => {
    api<Trends>(`/trends?tz=${TZ}`)
      .then((d) => {
        setData(d);
        setYear((y) => y || d.years.at(-1));
      })
      .catch((e) => setError(e.message));
  }, [revision]);

  const derived = useMemo(() => {
    if (!data?.daily.length) return undefined;
    const counts = new Map(data.daily.map((d) => [d.date, d.count]));
    // Every month from the first like to now, including empty ones.
    const monthly = new Map<string, number>();
    data.daily.forEach((d) => {
      const key = d.date.slice(0, 7);
      monthly.set(key, (monthly.get(key) || 0) + d.count);
    });
    const months: Point[] = [];
    const now = new Date();
    const last = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
    let running = 0;
    for (
      let key = data.daily[0].date.slice(0, 7);
      key <= last;
      key = nextMonth(key)
    ) {
      running += monthly.get(key) || 0;
      months.push({ key, label: monthName(key), value: monthly.get(key) || 0 });
    }
    const cumulative = months.map((m, i) => ({
      ...m,
      value: months.slice(0, i + 1).reduce((a, b) => a + b.value, 0),
    }));
    // Longest run of consecutive days with at least one like.
    let streak = 0,
      best = 0,
      bestEnd = "",
      previous = "";
    for (const d of data.daily) {
      streak = previous && nextDay(previous) === d.date ? streak + 1 : 1;
      if (streak > best) [best, bestEnd] = [streak, d.date];
      previous = d.date;
    }
    const busiest = months.reduce(
      (a, b) => (b.value > a.value ? b : a),
      months[0],
    );
    const today = new Date();
    const thisYear = String(today.getFullYear());
    const sameDayLastYear = `${today.getFullYear() - 1}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    const ytd = data.daily
      .filter((d) => d.date.startsWith(thisYear))
      .reduce((a, d) => a + d.count, 0);
    const lastYtd = data.daily
      .filter(
        (d) =>
          d.date.startsWith(String(today.getFullYear() - 1)) &&
          d.date <= sameDayLastYear,
      )
      .reduce((a, d) => a + d.count, 0);
    return {
      counts,
      months,
      cumulative,
      best,
      bestEnd,
      busiest,
      ytd,
      lastYtd,
      thisYear,
      total: running,
    };
  }, [data]);

  if (error)
    return (
      <p className="error-text" role="alert">
        {error}
      </p>
    );
  if (!data)
    return (
      <section className="panel">
        <Skeleton rows={8} />
      </section>
    );
  if (!derived)
    return (
      <Empty title="No listening history yet">
        Sync your library to see how your taste has changed over time.
      </Empty>
    );

  const visibleMonths = (
    metric === "monthly" ? derived.months : derived.cumulative
  ).slice(range === "all" ? 0 : range === "3y" ? -36 : -12);
  const latest = data.by_year.at(-1)!;
  const change = derived.lastYtd
    ? (derived.ytd - derived.lastYtd) / derived.lastYtd
    : null;
  const yearDrill = (y: string, extra: Record<string, string> = {}) => ({
    start: `${y}-01-01`,
    end: `${Number(y) + 1}-01-01`,
    ...extra,
  });
  const journeyMax = Math.max(1, ...data.journeys.flatMap((j) => j.by_year));

  return (
    <>
      <div className="stat-tiles trends-kpis">
        <div className="stat-tile">
          {change !== null && change < 0 ? (
            <TrendingDown size={17} />
          ) : (
            <TrendingUp size={17} />
          )}
          <strong>{derived.ytd.toLocaleString()}</strong>
          <small>
            liked in {derived.thisYear}
            {change !== null && (
              <span className={change >= 0 ? "positive" : "negative"}>
                {" "}
                · {change >= 0 ? "+" : "−"}
                {Math.abs(Math.round(change * 100))}% vs. this point last year
              </span>
            )}
          </small>
        </div>
        <button
          className="stat-tile"
          onClick={() =>
            setDrill({
              title: `Liked in ${derived.busiest.label}`,
              params: {
                start: `${derived.busiest.key}-01`,
                end: `${nextMonth(derived.busiest.key)}-01`,
              },
            })
          }
        >
          <Trophy size={17} />
          <strong>{derived.busiest.value.toLocaleString()}</strong>
          <small>in {derived.busiest.label}, your busiest month</small>
        </button>
        <div className="stat-tile">
          <Flame size={17} />
          <strong>{plural(derived.best, "day")}</strong>
          <small>
            longest daily streak, ending{" "}
            {date(derived.bestEnd + "T12:00:00Z", "day")}
          </small>
        </div>
        <div className="stat-tile">
          <Sparkles size={17} />
          <strong>
            {latest.fresh_share === null
              ? "—"
              : `${Math.round(latest.fresh_share * 100)}%`}
          </strong>
          <small>of {latest.year}’s likes came out within the past year</small>
        </div>
      </div>

      <section className="panel">
        <div className="toolbar">
          <div>
            <h2>Your library over time</h2>
            <p className="muted flush">
              {metric === "monthly"
                ? "Songs liked each month. Click a month to see what you were into."
                : `How your liked songs grew to ${derived.total.toLocaleString()}.`}
            </p>
          </div>
          <div className="actions">
            <Segmented
              label="Chart metric"
              value={metric}
              onChange={setMetric}
              options={[
                { value: "monthly", label: "Per month" },
                { value: "growth", label: "Total" },
              ]}
            />
            <Segmented
              label="Time range"
              value={range}
              onChange={setRange}
              options={[
                { value: "all", label: "All time" },
                { value: "3y", label: "3 years" },
                { value: "1y", label: "12 months" },
              ]}
            />
          </div>
        </div>
        <Timeline
          points={visibleMonths}
          mode={metric === "monthly" ? "bars" : "area"}
          unit={metric === "monthly" ? "songs liked" : "songs in total"}
          tickEvery={range === "1y" ? 1 : range === "3y" ? 3 : 12}
          formatTick={(p) =>
            range === "1y"
              ? new Date(p.key + "-15T12:00:00Z").toLocaleString(undefined, {
                  month: "short",
                  timeZone: "UTC",
                })
              : range === "3y"
                ? new Date(p.key + "-15T12:00:00Z").toLocaleString(undefined, {
                    month: "short",
                    year: "2-digit",
                    timeZone: "UTC",
                  })
                : p.key.slice(0, 4)
          }
          onSelect={(p) =>
            setDrill({
              title: `Liked in ${p.label}`,
              params: { start: `${p.key}-01`, end: `${nextMonth(p.key)}-01` },
            })
          }
        />
      </section>

      <section className="panel">
        <div className="toolbar">
          <div>
            <h2>
              <CalendarDays size={18} className="title-icon" /> Every day in{" "}
              {year}
            </h2>
            <p className="muted flush">
              {plural(
                data.daily.filter((d) => d.date.startsWith(year || "")).length,
                "day",
              )}{" "}
              with new likes. Click a day to see its songs.
            </p>
          </div>
          <Segmented
            label="Calendar year"
            value={year || ""}
            onChange={setYear}
            options={data.years.slice(-6).map((y) => ({ value: y, label: y }))}
          />
        </div>
        {year && (
          <Calendar
            year={Number(year)}
            counts={derived.counts}
            onSelect={(day) =>
              setDrill({
                title: `Liked on ${new Date(day + "T12:00:00Z").toLocaleDateString(undefined, { dateStyle: "long", timeZone: "UTC" })}`,
                params: { start: day, end: nextDay(day) },
              })
            }
          />
        )}
        <Legend />
      </section>

      <div className="two-columns">
        <section className="panel">
          <h2>When you find music</h2>
          <p className="muted flush">
            Likes by weekday and hour, in your local time.
          </p>
          <Matrix
            rows={WEEKDAYS}
            columns={Array.from({ length: 24 }, (_, h) => hourLabel(h))}
            columnEvery={6}
            rowWidth={40}
            values={data.weekday_hour}
            format={(v) => plural(v, "song")}
          />
          <Legend />
          <p className="muted">
            {(() => {
              const flat = data.weekday_hour.flatMap((row, d) =>
                row.map((v, h) => ({ v, d, h })),
              );
              const peak = flat.reduce((a, b) => (b.v > a.v ? b : a), flat[0]);
              const night = flat
                .filter((c) => c.h >= 22 || c.h < 5)
                .reduce((a, c) => a + c.v, 0);
              const all = flat.reduce((a, c) => a + c.v, 0) || 1;
              return `Peak: ${WEEKDAYS[peak.d]}s around ${hourLabel(peak.h)}. ${Math.round((night / all) * 100)}% of likes happen between 10 PM and 5 AM.`;
            })()}
          </p>
        </section>
        <section className="panel">
          <h2>Getting fresher?</h2>
          <p className="muted flush">
            Share of each year’s likes released in the prior 12 months.
          </p>
          <LineChart
            points={data.by_year.map((y) => ({
              label: y.year,
              value: y.fresh_share,
            }))}
            format={(v) => `${Math.round(v * 100)}%`}
            domain={[0, 1]}
          />
          <h3 className="chart-title spaced">Artists discovered each year</h3>
          <LineChart
            points={data.by_year.map((y) => ({
              label: y.year,
              value: y.new_artists,
            }))}
            format={(v) => Math.round(v).toLocaleString()}
          />
        </section>
      </div>

      {data.genres.length > 0 && (
        <section className="panel">
          <div className="toolbar">
            <div>
              <h2>Genre drift</h2>
              <p className="muted flush">
                Your top genres across the years. Click a cell for those songs.
              </p>
            </div>
            <Segmented
              label="Genre measure"
              value={genreMode}
              onChange={setGenreMode}
              options={[
                { value: "share", label: "Share of year" },
                { value: "counts", label: "Song count" },
              ]}
            />
          </div>
          <Matrix
            rows={data.genres.map((g) => g.name)}
            columns={data.years.map((y) => `’${y.slice(2)}`)}
            rowWidth={130}
            values={data.genres.map((g) =>
              genreMode === "share" ? g.share : g.counts,
            )}
            format={(v, r, c) =>
              `${plural(data.genres[r].counts[c], "song")} · ${Math.round(data.genres[r].share[c] * 100)}% of ${data.years[c]}`
            }
            onSelect={(r, c) =>
              setDrill({
                title: `${data.genres[r].name} in ${data.years[c]}`,
                params: yearDrill(data.years[c], {
                  genre: data.genres[r].name,
                }),
              })
            }
          />
          <Legend />
        </section>
      )}

      {data.journeys.length > 0 && (
        <section className="panel">
          <h2>Artist journeys</h2>
          <p className="muted flush">
            Your most-liked artists, year by year ({data.years[0]}–
            {data.years.at(-1)}). Same scale for every artist. Click one to see
            all their songs you’ve liked.
          </p>
          <div className="journeys">
            {data.journeys.map((j) => (
              <button
                key={j.id}
                className="journey"
                onClick={() =>
                  setDrill({
                    title: `Songs by ${j.name}`,
                    params: { artist: j.id },
                  })
                }
              >
                <div className="journey-head">
                  <Artwork images={j.images} size={36} round icon={Mic2} />
                  <div>
                    <strong>{j.name}</strong>
                    <small>
                      {plural(j.total, "song")} · since{" "}
                      {j.first_liked.slice(0, 4)}
                    </small>
                  </div>
                </div>
                <Spark
                  values={j.by_year}
                  labels={data.years}
                  max={journeyMax}
                  unit="songs liked"
                />
              </button>
            ))}
          </div>
        </section>
      )}

      {drill && <DrillPanel drill={drill} close={() => setDrill(undefined)} />}
    </>
  );
}

function DrillPanel({ drill, close }: { drill: Drill; close: () => void }) {
  const [songs, setSongs] = useState<{
    items: (Row & { liked?: string })[];
    total: number;
  }>();
  const [error, setError] = useState("");
  // Keep the latest close handler without refetching when the parent re-renders.
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    let active = true;
    setSongs(undefined);
    setError("");
    api<typeof songs>(
      `/trends/songs?${new URLSearchParams({ tz: TZ, ...drill.params })}`,
    )
      .then((d) => active && setSongs(d))
      .catch((e) => active && setError(e.message));
    const onKey = (e: KeyboardEvent) =>
      e.key === "Escape" && closeRef.current();
    window.addEventListener("keydown", onKey);
    return () => {
      active = false;
      window.removeEventListener("keydown", onKey);
    };
  }, [drill]);
  return (
    <div className="drawer-backdrop" onClick={close}>
      <div
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label={drill.title}
        onClick={(e) => e.stopPropagation()}
      >
        <header className="drawer-head">
          <div>
            <h2>{drill.title}</h2>
            <small>
              {songs
                ? songs.total > songs.items.length
                  ? `Newest ${songs.items.length} of ${songs.total.toLocaleString()} songs`
                  : plural(songs.total, "song")
                : "Loading…"}
            </small>
          </div>
          <button
            className="icon-button"
            aria-label="Close"
            onClick={close}
            autoFocus
          >
            <X size={18} />
          </button>
        </header>
        {error && <p className="error-text">{error}</p>}
        {!songs ? (
          <Skeleton rows={8} />
        ) : (
          <ol className="drawer-list">
            {songs.items.map((s) => (
              <li key={s.id}>
                <Artwork images={s.images} size={40} />
                <div>
                  <strong>{s.name}</strong>
                  <small>{s.artists}</small>
                </div>
                <small className="drawer-meta">
                  {/* Already in local time from the server; parse without a zone. */}
                  {s.liked
                    ? new Date(s.liked.replace(" ", "T")).toLocaleDateString(
                        undefined,
                        {
                          dateStyle: "medium",
                        },
                      )
                    : ""}
                  <br />
                  {duration(s.duration_ms)}
                </small>
                <SpotifyLink
                  url={s.spotify_url}
                  label={`Open ${s.name} in Spotify`}
                />
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}
