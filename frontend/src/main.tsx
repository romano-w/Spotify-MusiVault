import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Archive,
  AudioLines,
  FolderHeart,
  History,
  LayoutDashboard,
  RefreshCw,
  Settings,
  ShieldCheck,
  TrendingUp,
  X,
} from "lucide-react";
import { ago, api, Job, JOB_LABELS, setCsrf, Snapshot, Status } from "./api";
import { Empty, ProgressCard, Toast, Toasts } from "./components";
import { Overview } from "./pages/Overview";
import { Library } from "./pages/Library";
import { Statistics } from "./pages/Statistics";
import { TrendsPage } from "./pages/Trends";
import { Backups } from "./pages/Backups";
import { Recovery } from "./pages/Recovery";
import { SettingsPage } from "./pages/Settings";
import "./style.css";

const NAVIGATION = [
  { id: "overview", name: "Overview", icon: LayoutDashboard },
  { id: "library", name: "Library", icon: FolderHeart },
  { id: "statistics", name: "Statistics", icon: AudioLines },
  { id: "trends", name: "Trends", icon: TrendingUp },
  { id: "backups", name: "Backups", icon: Archive },
  { id: "recovery", name: "Recovery", icon: History },
  { id: "settings", name: "Settings", icon: Settings },
];
const SUBTITLES: Record<string, string> = {
  overview: "Keep the songs you love. Preserve the collections you create.",
  library: "Explore your saved collection, even when Spotify is offline.",
  statistics: "A closer look at your listening favorites and library.",
  trends: "How your taste has moved, month by month and year by year.",
  backups: "Verified snapshots. A little peace of mind.",
  recovery: "Bring your playlists back, one carefully reviewed step at a time.",
  settings: "Everything your local vault needs to stay connected.",
};
const fromHash = () => {
  const id = window.location.hash.replace(/^#\/?/, "");
  return NAVIGATION.some((n) => n.id === id) ? id : "overview";
};

function App() {
  const [tab, setTabState] = useState(fromHash);
  const [status, setStatus] = useState<Status>();
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [busy, setBusy] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const activeJob = useRef<string>();

  const toast = useCallback((message: string, tone: Toast["tone"] = "good") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, message, tone }]);
    setTimeout(
      () => setToasts((t) => t.filter((x) => x.id !== id)),
      tone === "bad" ? 10000 : 5000,
    );
  }, []);
  const dismiss = (id: number) =>
    setToasts((t) => t.filter((x) => x.id !== id));

  // Tabs live in the URL hash so refresh and back/forward keep your place.
  const setTab = useCallback((id: string) => {
    window.location.hash = "/" + id;
  }, []);
  useEffect(() => {
    const onHash = () => {
      setTabState(fromHash());
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [s, b, j] = await Promise.all([
        api<Status>("/status"),
        api<{ items: Snapshot[] }>("/snapshots"),
        api<{ items: Job[] }>("/jobs"),
      ]);
      setCsrf(s.csrf);
      setStatus(s);
      setSnapshots(b.items);
      setJobs(j.items);
      setOffline((was) => {
        if (was) setError("");
        return false;
      });
      if (s.auth_error) setError(s.auth_error);
      // Announce when a job that was running finishes, wherever the user is.
      const finished =
        activeJob.current &&
        !s.active_job &&
        j.items.find((x) => x.id === activeJob.current);
      if (finished) {
        const label = JOB_LABELS[finished.kind] || finished.kind;
        if (finished.status === "succeeded") toast(`${label} finished.`);
        else if (finished.status === "warning")
          toast(`${label} finished with warnings. See Backups.`, "info");
        else
          toast(
            `${label} ${finished.status}. ${finished.error || ""}`.trim(),
            "bad",
          );
      }
      activeJob.current = s.active_job?.id;
    } catch (e) {
      setOffline(true);
      setError((e as Error).message);
    }
  }, [toast]);

  // Poll quickly while a job runs, slowly when idle, and not at all in a hidden tab.
  const polling = status?.active_job ? 1500 : 10000;
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, polling);
    const onVisible = () =>
      document.visibilityState === "visible" && void refresh();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refresh, polling]);

  async function action(fn: () => Promise<unknown>, message = "") {
    setBusy(true);
    setError("");
    try {
      await fn();
      if (message) toast(message);
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const start = (kind: string, snapshot_id?: string) =>
    action(
      () => api("/jobs", { kind, snapshot_id }),
      `${JOB_LABELS[kind] || "Operation"} started. You can keep browsing.`,
    );
  const disabled = busy || !!status?.active_job || offline;
  const current = NAVIGATION.find((n) => n.id === tab)!;
  const syncHint = !status?.connected
    ? "Connect Spotify in Settings to sync"
    : status.active_job
      ? "An operation is already running"
      : "Collect your latest Spotify library and back it up";

  return (
    <div className="shell">
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <aside>
        <a className="brand" href="#/overview" aria-label="MusiVault home">
          <span className="brand-icon">
            <AudioLines />
          </span>
          MusiVault<span className="brand-dot">.</span>
        </a>
        <div className="nav-label">YOUR MUSIC, PRESERVED</div>
        <nav>
          {NAVIGATION.map(({ id, name, icon: Icon }) => (
            <button
              key={id}
              aria-current={tab === id ? "page" : undefined}
              className={tab === id ? "active" : ""}
              onClick={() => setTab(id)}
            >
              <Icon size={19} />
              {name}
              {id === "backups" && snapshots.length > 0 && (
                <span className="nav-count">{snapshots.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="aside-bottom">
          <div className="local-indicator">
            <span /> Local vault
          </div>
          <p>
            {status?.latest_sync
              ? `Synced ${ago(status.latest_sync.finished_at)}`
              : "Your collection stays with you."}
          </p>
          <div className="account">
            <span>
              {status?.account?.display_name?.slice(0, 1).toUpperCase() || "♪"}
            </span>
            <div>
              <strong>
                {status?.account?.display_name || "Your personal vault"}
              </strong>
              <small>
                {status?.connected
                  ? "Spotify connected"
                  : "Offline · local only"}
              </small>
            </div>
          </div>
        </div>
      </aside>
      <main id="content">
        <header>
          <div className="breadcrumb">
            Vault <span>/</span> <strong>{current.name}</strong>
          </div>
          <div className="header-actions">
            <span
              className={
                "status-dot " +
                (offline ? "bad" : status?.connected ? "good" : "idle")
              }
            />
            {offline
              ? "Server unavailable"
              : status?.connected
                ? "Spotify connected"
                : "Local mode"}
            <button
              className="icon-button"
              onClick={() => void refresh()}
              aria-label="Refresh dashboard"
              title="Refresh"
            >
              <RefreshCw size={16} />
            </button>
          </div>
        </header>
        <div className="content">
          {error && (
            <div className="alert" role="alert">
              <span>
                {offline
                  ? "Cannot reach the local server. Restart MusiVault to continue. "
                  : ""}
                {error}
              </span>
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                <X size={17} />
              </button>
            </div>
          )}
          <div className="page-title">
            <div>
              <div className="eyebrow">THE PERSONAL MUSIC ARCHIVE</div>
              <h1>
                {tab === "overview" ? "A home for your music." : current.name}
              </h1>
              <p>{SUBTITLES[tab]}</p>
            </div>
            {tab !== "settings" && (
              <span title={syncHint}>
                <button
                  className="primary"
                  disabled={disabled || !status?.connected}
                  onClick={() => void start("sync")}
                >
                  <RefreshCw
                    size={16}
                    className={status?.active_job ? "spin" : ""}
                  />
                  Sync now
                </button>
              </span>
            )}
          </div>
          {!status ? (
            <Empty title="Opening your vault…">
              {offline
                ? "Start the local server and try again."
                : "Loading your collection and backup status."}
            </Empty>
          ) : (
            <>
              {status.active_job && <ProgressCard job={status.active_job} />}
              {tab === "overview" && (
                <Overview
                  status={status}
                  snapshots={snapshots}
                  jobs={jobs}
                  go={setTab}
                />
              )}
              {tab === "library" && (
                <Library revision={status.latest_sync?.id} />
              )}
              {tab === "statistics" && (
                <Statistics
                  snapshots={snapshots}
                  action={action}
                  revision={status.latest_sync?.id}
                />
              )}
              {tab === "trends" && (
                <TrendsPage revision={status.latest_sync?.id} />
              )}
              {tab === "backups" && (
                <Backups
                  status={status}
                  snapshots={snapshots}
                  jobs={jobs}
                  disabled={disabled}
                  action={action}
                  start={start}
                />
              )}
              {tab === "recovery" && (
                <Recovery
                  snapshots={snapshots}
                  authorized={status.restore_authorized}
                  disabled={disabled}
                  action={action}
                />
              )}
              {tab === "settings" && (
                <SettingsPage
                  status={status}
                  disabled={disabled}
                  action={action}
                />
              )}
            </>
          )}
          <footer>
            <span>
              <ShieldCheck size={14} /> Your music. Your archive.
            </span>
            <span>MusiVault · Personal edition</span>
          </footer>
        </div>
      </main>
      <Toasts toasts={toasts} dismiss={dismiss} />
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
