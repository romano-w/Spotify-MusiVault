export type Job = {
  id: string;
  kind: string;
  status: string;
  phase: string;
  source?: string;
  created_at: string;
  started_at?: string;
  finished_at?: string;
  current: number;
  total: number;
  error?: string;
  warnings: string[];
  result?: {
    cloud?: string;
    playlists?: {
      name: string;
      status: string;
      items: number;
      restored_spotify_id?: string;
    }[];
  };
};
export type Status = {
  csrf: string;
  configured: boolean;
  connected: boolean;
  restore_authorized: boolean;
  account?: { display_name: string };
  totals: Record<string, number>;
  active_job?: Job;
  latest_sync?: Job;
  latest_scheduled?: Job;
  auth_error?: string;
  setup: {
    redirect_uri: string;
    database: string;
    backups: string;
    retention: number;
    cloud_remote: string;
    cloud_folder: string;
    cloud_retention: number;
    rclone_installed: boolean;
    packaged: boolean;
  };
};

/** Where cloud copies go: a synced folder takes precedence over an rclone remote. */
export const cloudTarget = (setup: Status["setup"]) =>
  setup.cloud_folder || setup.cloud_remote;
export type Image = {
  url: string;
  width?: number | null;
  height?: number | null;
};
export type Row = {
  id: string;
  name: string;
  spotify_url?: string;
  images?: Image[];
  genres?: string[];
  artists?: string;
  album?: string;
  description?: string;
  duration_ms?: number;
  explicit?: boolean | number;
  added_at?: string;
  is_owned?: boolean;
  collaborative?: boolean;
  items_captured_at?: string;
  item_count?: number;
  position?: number;
  is_local?: boolean;
  rank?: number;
  count?: number;
  created_at?: string;
};
export type Page = {
  items: Row[];
  total: number;
  offset: number;
  limit: number;
};
export type Snapshot = {
  id: string;
  name: string;
  captured_at: string;
  verified_at?: string;
  size: number;
  cloud_status: string;
  local_status?: string;
  counts: { playlists: number; playlist_items: number; saved_tracks: number };
};
export type Recoverable = {
  spotify_id: string;
  name: string;
  is_owned: boolean;
  collaborative: boolean;
  item_count: number;
};
export type Plan = {
  id: string;
  plan: {
    playlists: {
      source_spotify_id: string;
      name: string;
      public: boolean;
      uris: string[];
      skipped_items: { name: string; reason: string }[];
    }[];
    counts: { playlists: number; items: number; skipped_items: number };
  };
};
export type Comparison = {
  added_playlists: string[];
  removed_playlists: string[];
  added_liked_songs: { id: string; name: string }[];
  removed_liked_songs: { id: string; name: string }[];
  changed_playlists: {
    id: string;
    name: string;
    metadata_fields: string[];
    items_changed: boolean;
    before_items: { name: string; uri: string }[];
    after_items: { name: string; uri: string }[];
  }[];
};
export type Insights = {
  summary: {
    songs: number;
    duration_ms: number;
    explicit: number;
    albums: number;
    artists: number;
    library_tracks: number;
    library_duration_ms: number;
    first_added?: string;
    last_added?: string;
  };
  by_year: { label: string; count: number }[];
  by_decade: { label: string; count: number }[];
  top_artists: Row[];
  top_genres: { name: string; count: number }[];
};
export type Action = (
  fn: () => Promise<unknown>,
  message?: string,
) => Promise<void>;

let csrf = "";
export const setCsrf = (token: string) => {
  csrf = token;
};

export async function api<T>(path: string, data?: unknown): Promise<T> {
  const options: RequestInit =
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "X-CSRF-Token": csrf,
            ...(!(data instanceof FormData) && {
              "Content-Type": "application/json",
            }),
          },
          body: data instanceof FormData ? data : JSON.stringify(data),
        };
  const response = await fetch("/api" + path, options);
  let result: { error?: string } & Record<string, unknown> = {};
  try {
    result = await response.json();
  } catch {
    // A proxy, crash page, or empty body is not JSON; report the HTTP status instead.
    if (!response.ok)
      throw new Error(
        `The server responded with ${response.status}. Please retry.`,
      );
  }
  if (!response.ok)
    throw new Error(result.error || "Something went wrong. Please retry.");
  return result as T;
}

export const query = (params: Record<string, string | number | undefined>) =>
  new URLSearchParams(
    Object.entries(params)
      .filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => [k, String(v)]),
  ).toString();

// SQLite stores naive UTC timestamps ("2026-09-09 03:12:11.000000"); read them as UTC.
const parse = (value: string) =>
  new Date(
    /[zZ]|[+-]\d\d:?\d\d$/.test(value) ? value : value.replace(" ", "T") + "Z",
  );

export const date = (value?: string, style: "full" | "day" = "full") =>
  value
    ? parse(value).toLocaleString(
        undefined,
        style === "day"
          ? { dateStyle: "medium" }
          : { dateStyle: "medium", timeStyle: "short" },
      )
    : "Not yet";

export function ago(value?: string) {
  if (!value) return "never";
  const seconds = (Date.now() - parse(value).getTime()) / 1000;
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["year", 31536000],
    ["month", 2592000],
    ["week", 604800],
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  const format = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  for (const [unit, size] of units)
    if (Math.abs(seconds) >= size)
      return format.format(-Math.round(seconds / size), unit);
  return "just now";
}

export const duration = (ms?: number) =>
  ms
    ? `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`
    : "—";

/** Whole hours of audio, e.g. "809 hours" (or "45 min" for very small libraries). */
export function hours(ms: number) {
  const total = Math.round(ms / 3600000);
  if (!total && ms > 0) return `${Math.max(1, Math.round(ms / 60000))} min`;
  return `${total.toLocaleString()} ${total === 1 ? "hour" : "hours"}`;
}

/** Plain-language scale for a large duration, e.g. "about 34 days nonstop". */
export function days(ms: number) {
  const total = ms / 86400000;
  return total >= 1.5
    ? `${Math.round(total).toLocaleString()} days nonstop`
    : "back to back";
}

export function bytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 ** 2) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 ** 2).toFixed(1)} MB`;
}

export const plural = (count: number, word: string) =>
  `${count.toLocaleString()} ${word}${count === 1 ? "" : "s"}`;

/** Smallest image that still looks sharp at the requested CSS size on a 2x display. */
export function pickImage(images: Image[] | undefined, size: number) {
  if (!images?.length) return undefined;
  const sized = images
    .filter((i) => i.width)
    .sort((a, b) => (a.width || 0) - (b.width || 0));
  return (
    sized.find((i) => (i.width || 0) >= size * 2) ||
    sized.at(-1) ||
    images[0]
  ).url;
}

export const JOB_LABELS: Record<string, string> = {
  sync: "Library sync",
  backup: "Backup",
  upload: "Cloud upload",
  verify: "Verification",
  restore: "Playlist recovery",
};

export const PERIODS = [
  { value: "short_term", label: "Last 4 weeks" },
  { value: "medium_term", label: "Last 6 months" },
  { value: "long_term", label: "Last year" },
];
