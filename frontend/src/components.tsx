import React, { useEffect, useState } from "react";
import {
  Check,
  CircleAlert,
  Copy,
  Disc3,
  ExternalLink,
  LoaderCircle,
  Music2,
  X,
  type LucideIcon,
} from "lucide-react";
import { ago, date, Image, Job, JOB_LABELS, pickImage, plural } from "./api";

export function SpotifyLink({
  url,
  label = "Open in Spotify",
}: {
  url?: string;
  label?: string;
}) {
  return url?.startsWith("https://open.spotify.com/") ? (
    <a
      className="icon-button"
      href={url}
      target="_blank"
      rel="noreferrer"
      aria-label={label}
      title={label}
    >
      <ExternalLink size={15} />
    </a>
  ) : null;
}

/** Cover art with a graceful placeholder when missing or blocked. */
export function Artwork({
  images,
  size = 40,
  round = false,
  icon: Icon = Music2,
}: {
  images?: Image[];
  size?: number;
  round?: boolean;
  icon?: LucideIcon;
}) {
  const url = pickImage(images, size);
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [url]);
  return (
    <div
      className={"art" + (round ? " round" : "")}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {url && !failed ? (
        <img src={url} alt="" loading="lazy" onError={() => setFailed(true)} />
      ) : (
        <Icon size={Math.max(14, Math.round(size * 0.42))} />
      )}
    </div>
  );
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <Disc3 size={36} />
      <h3>{title}</h3>
      <p>
        {children ||
          "Your collection will appear here after a successful sync."}
      </p>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="empty" role="status">
      <LoaderCircle className="spin" />
      {label}
    </div>
  );
}

export function Skeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div className="skeleton" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton-row">
          <span className="skeleton-art" />
          <span
            className="skeleton-line"
            style={{ width: `${45 + ((i * 17) % 35)}%` }}
          />
        </div>
      ))}
    </div>
  );
}

type Tone = "good" | "warn" | "bad" | "neutral";
export function Badge({
  children,
  good = false,
  tone,
}: {
  children: React.ReactNode;
  good?: boolean;
  tone?: Tone;
}) {
  const resolved = tone || (good ? "good" : "neutral");
  return (
    <span className={"badge " + resolved}>
      {resolved === "good" && <Check size={12} />}
      {resolved === "bad" && <CircleAlert size={12} />}
      {children}
    </span>
  );
}

export const jobTone = (status: string): Tone =>
  status === "succeeded"
    ? "good"
    : status === "warning"
      ? "warn"
      : status === "failed" || status === "interrupted"
        ? "bad"
        : "neutral";

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div className="tabs" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          className={value === o.value ? "selected" : ""}
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function CopyCode({ children }: { children: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="copy-code">
      <code>{children}</code>
      <button
        className="icon-button"
        aria-label="Copy to clipboard"
        title="Copy"
        onClick={() =>
          void navigator.clipboard?.writeText(children).then(() => {
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          })
        }
      >
        {copied ? <Check size={15} /> : <Copy size={15} />}
      </button>
    </div>
  );
}

export function ProgressCard({ job }: { job: Job }) {
  const percent = job.total
    ? Math.min(100, Math.round((job.current / job.total) * 100))
    : null;
  return (
    <div className="progress-card" role="status">
      <LoaderCircle className="spin" size={20} />
      <div className="progress-body">
        <div className="progress-line">
          <strong>
            {JOB_LABELS[job.kind] || job.kind} · <span>{job.phase}</span>
          </strong>
          <small>
            {job.total
              ? `${job.current.toLocaleString()} of ${job.total.toLocaleString()}`
              : "Working in the background. You can keep browsing."}
          </small>
        </div>
        <div
          className={
            "progress-track" + (percent === null ? " indeterminate" : "")
          }
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent ?? undefined}
        >
          <span
            style={percent === null ? undefined : { width: `${percent}%` }}
          />
        </div>
      </div>
    </div>
  );
}

export function JobList({
  jobs,
  compact = false,
}: {
  jobs: Job[];
  compact?: boolean;
}) {
  if (!jobs.length)
    return (
      <p className="muted">
        No operations yet. Your first sync starts the story.
      </p>
    );
  return (
    <div className="job-list">
      {jobs.map((j) => {
        const seconds =
          j.started_at && j.finished_at
            ? Math.max(
                1,
                Math.round(
                  (Date.parse(j.finished_at) - Date.parse(j.started_at)) / 1000,
                ),
              )
            : null;
        return (
          <div className="job" key={j.id}>
            <div className="job-line">
              <span className={"job-dot " + j.status} />
              <strong>{JOB_LABELS[j.kind] || j.kind}</strong>
              <Badge tone={jobTone(j.status)}>{j.status}</Badge>
              {j.source === "cli" && <Badge>scheduled / CLI</Badge>}
              <small title={date(j.created_at)}>
                {ago(j.created_at)}
                {seconds !== null &&
                  ` · ${seconds >= 60 ? `${Math.round(seconds / 60)} min` : `${seconds}s`}`}
              </small>
            </div>
            {j.error && <p className="error-text">{j.error}</p>}
            {!compact && j.warnings?.map((w) => <p key={w}>{w}</p>)}
            {compact && j.warnings?.length > 0 && (
              <p>{plural(j.warnings.length, "warning")}</p>
            )}
            {!compact &&
              j.result?.playlists?.map((p, i) => (
                <p key={i} className="job-playlist">
                  {p.name}: {p.status} · {plural(p.items, "item")}
                  {p.restored_spotify_id && (
                    <SpotifyLink
                      url={`https://open.spotify.com/playlist/${p.restored_spotify_id}`}
                      label={`Open recovered ${p.name} in Spotify`}
                    />
                  )}
                </p>
              ))}
          </div>
        );
      })}
    </div>
  );
}

export type Toast = {
  id: number;
  message: string;
  tone: "good" | "bad" | "info";
};
export function Toasts({
  toasts,
  dismiss,
}: {
  toasts: Toast[];
  dismiss: (id: number) => void;
}) {
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={"toast " + t.tone}
          role={t.tone === "bad" ? "alert" : "status"}
        >
          {t.tone === "good" ? (
            <Check size={16} />
          ) : t.tone === "bad" ? (
            <CircleAlert size={16} />
          ) : null}
          <span>{t.message}</span>
          <button
            aria-label="Dismiss notification"
            onClick={() => dismiss(t.id)}
          >
            <X size={15} />
          </button>
        </div>
      ))}
    </div>
  );
}

/** Horizontal single-series bars: label, thin rounded bar, value as text. */
export function BarList({
  items,
  format = (n) => n.toLocaleString(),
}: {
  items: {
    key: string;
    label: React.ReactNode;
    value: number;
    title?: string;
  }[];
  format?: (n: number) => string;
}) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ol className="bar-list">
      {items.map((i) => (
        <li key={i.key} title={i.title}>
          <div className="bar-label">{i.label}</div>
          <div className="bar-track">
            <span style={{ width: `${Math.max(2, (i.value / max) * 100)}%` }} />
          </div>
          <span className="bar-value">{format(i.value)}</span>
        </li>
      ))}
    </ol>
  );
}

/** Vertical single-series columns with a hover tooltip and labelled axis. */
export function Columns({
  items,
  unit,
}: {
  items: { label: string; count: number }[];
  unit: string;
}) {
  const [hover, setHover] = useState<number>();
  const max = Math.max(1, ...items.map((i) => i.count));
  const peak = items.findIndex((i) => i.count === max);
  if (!items.length) return <p className="muted">Not enough data yet.</p>;
  return (
    <div className="columns" onMouseLeave={() => setHover(undefined)}>
      <div className="columns-plot">
        {items.map((i, n) => (
          <div
            key={i.label}
            className={"column" + (hover === n ? " active" : "")}
            onMouseEnter={() => setHover(n)}
            onFocus={() => setHover(n)}
            onBlur={() => setHover(undefined)}
            tabIndex={0}
            aria-label={`${i.label}: ${plural(i.count, unit)}`}
          >
            {(hover === n || (hover === undefined && n === peak)) && (
              <span className="column-tip">{i.count.toLocaleString()}</span>
            )}
            <span
              className="column-bar"
              style={{ height: `${Math.max(2, (i.count / max) * 100)}%` }}
            />
          </div>
        ))}
      </div>
      <div className="columns-axis" aria-hidden="true">
        {items.map((i) => (
          <span key={i.label}>{i.label.replace(/^(\d\d)(\d\d)$/, "’$2")}</span>
        ))}
      </div>
    </div>
  );
}
