import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FolderHeart,
  Mic2,
  Search,
  X,
} from "lucide-react";
import { ago, api, date, duration, Page, plural, query, Row } from "../api";
import {
  Artwork,
  Badge,
  Empty,
  Segmented,
  Skeleton,
  SpotifyLink,
} from "../components";

type Kind = "songs" | "playlists" | "artists";
const PAGE = 50;
const SORTS: Record<Kind | "items", { value: string; label: string }[]> = {
  songs: [
    { value: "newest", label: "Recently added" },
    { value: "oldest", label: "Oldest added" },
    { value: "name", label: "Title A–Z" },
    { value: "artist", label: "Artist A–Z" },
    { value: "longest", label: "Longest" },
  ],
  playlists: [
    { value: "name", label: "Name A–Z" },
    { value: "largest", label: "Most songs" },
    { value: "owned", label: "Yours first" },
  ],
  artists: [{ value: "name", label: "Name A–Z" }],
  items: [{ value: "position", label: "Playlist order" }],
};

function useDebounced<T>(value: T, delay = 250) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function Library({ revision }: { revision?: string }) {
  const [kind, setKind] = useState<Kind>("songs");
  const [selected, setSelected] = useState<Row>();
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("newest");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Page>({
    items: [],
    total: 0,
    offset: 0,
    limit: PAGE,
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const searchRef = useRef<HTMLInputElement>(null);
  const top = useRef<HTMLElement>(null);
  const term = useDebounced(search);
  const section = selected ? "items" : kind;

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api<Page>(
      `/library/${section}?` +
        query({
          q: term,
          sort,
          offset,
          limit: PAGE,
          playlist_id: selected?.id,
        }),
    )
      .then((d) => active && setData(d))
      .catch((e) => active && setError(e.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [section, term, sort, offset, selected, revision]);

  useEffect(() => setOffset(0), [term]);

  // "/" focuses search, like most music apps.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (e.key === "/" && !/INPUT|SELECT|TEXTAREA/.test(target.tagName)) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const reset = (next: { kind?: Kind; selected?: Row }) => {
    const nextSection = next.selected ? "items" : next.kind || kind;
    if (next.kind) setKind(next.kind);
    setSelected(next.selected);
    setSearch("");
    setOffset(0);
    setSort(SORTS[nextSection][0].value);
  };
  const page = (to: number) => {
    setOffset(to);
    top.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  };

  const isPlaylists = kind === "playlists" && !selected;
  const isArtists = kind === "artists" && !selected;
  const metadataOnly = selected && !selected.items_captured_at;

  return (
    <section className="panel library-panel" ref={top}>
      <div className="toolbar">
        <Segmented
          label="Library section"
          value={kind}
          onChange={(k) => reset({ kind: k })}
          options={[
            { value: "songs", label: "Liked songs" },
            { value: "playlists", label: "Playlists" },
            { value: "artists", label: "Followed artists" },
          ]}
        />
        <span className="muted">
          {loading && !data.total ? "Loading…" : plural(data.total, "item")}
        </span>
      </div>
      {selected && (
        <div className="playlist-header">
          <button className="back" onClick={() => reset({ kind: "playlists" })}>
            <ChevronLeft size={16} />
            All playlists
          </button>
          <div className="playlist-hero">
            <Artwork images={selected.images} size={96} icon={FolderHeart} />
            <div>
              <span className="eyebrow">
                {selected.is_owned ? "YOUR PLAYLIST" : "FOLLOWED PLAYLIST"}
              </span>
              <h2>{selected.name}</h2>
              {selected.description && (
                // Spotify descriptions contain HTML entities; decode them but render as text only.
                <p className="playlist-description">
                  {new DOMParser().parseFromString(
                    selected.description,
                    "text/html",
                  ).body.textContent || ""}
                </p>
              )}
              <div className="actions">
                {metadataOnly ? (
                  <Badge tone="warn">Metadata only</Badge>
                ) : (
                  <Badge good>{plural(selected.item_count || 0, "song")}</Badge>
                )}
                {!!selected.collaborative && <Badge>Collaborative</Badge>}
                {selected.items_captured_at && (
                  <small title={date(selected.items_captured_at)}>
                    Captured {ago(selected.items_captured_at)}
                  </small>
                )}
                <SpotifyLink url={selected.spotify_url} />
              </div>
            </div>
          </div>
        </div>
      )}
      <div className="toolbar">
        <label className="search">
          <Search size={17} />
          <input
            ref={searchRef}
            aria-label="Search collection"
            placeholder={
              isArtists
                ? "Search artists or genres…"
                : isPlaylists
                  ? "Search playlists…"
                  : "Search titles, artists, albums…"
            }
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setSearch("")}
          />
          {search ? (
            <button
              className="icon-button"
              aria-label="Clear search"
              onClick={() => setSearch("")}
            >
              <X size={15} />
            </button>
          ) : (
            <kbd aria-hidden="true">/</kbd>
          )}
        </label>
        {SORTS[section].length > 1 && (
          <select
            aria-label="Sort collection"
            value={sort}
            onChange={(e) => {
              setSort(e.target.value);
              setOffset(0);
            }}
          >
            {SORTS[section].map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        )}
      </div>
      {error && (
        <p role="alert" className="error-text">
          {error}
        </p>
      )}
      {loading && !data.items.length ? (
        <Skeleton />
      ) : !data.items.length ? (
        <Empty
          title={
            term
              ? "No matches found"
              : metadataOnly
                ? "Playlist contents unavailable"
                : "Nothing here yet"
          }
        >
          {term
            ? `Nothing matches “${term}”. Try fewer or different words.`
            : metadataOnly
              ? "Spotify exposes metadata only for playlists you follow but don’t own."
              : "Sync your Spotify library to fill this section."}
        </Empty>
      ) : (
        <div className={"table-wrap" + (loading ? " refreshing" : "")}>
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>
                  {isArtists ? "Artist" : isPlaylists ? "Playlist" : "Title"}
                </th>
                <th className="hide-sm">
                  {isPlaylists ? "Songs" : isArtists ? "Genres" : "Album"}
                </th>
                {!isArtists && (
                  <th className="hide-md">
                    {isPlaylists ? "Ownership" : selected ? "Added" : "Liked"}
                  </th>
                )}
                {!isPlaylists && !isArtists && <th className="num">Time</th>}
                <th>
                  <span className="sr-only">Spotify link</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((r, i) => (
                <tr key={r.id}>
                  <td className="muted">
                    {r.position !== undefined && r.position !== null
                      ? r.position + 1
                      : offset + i + 1}
                  </td>
                  <td>
                    <div className="track-title">
                      <Artwork
                        images={r.images}
                        size={40}
                        round={isArtists}
                        icon={
                          isPlaylists
                            ? FolderHeart
                            : isArtists
                              ? Mic2
                              : undefined
                        }
                      />
                      <div>
                        {isPlaylists ? (
                          <button
                            className="row-link"
                            onClick={() => reset({ selected: r })}
                          >
                            {r.name}
                          </button>
                        ) : (
                          <strong>
                            {r.name || "Unavailable item"}
                            {!!r.explicit && (
                              <span
                                className="explicit"
                                title="Explicit"
                                aria-label="Explicit"
                              >
                                E
                              </span>
                            )}
                          </strong>
                        )}
                        <small>
                          {isPlaylists
                            ? r.collaborative
                              ? "Collaborative"
                              : r.is_owned
                                ? "By you"
                                : "Followed"
                            : r.artists || (r.is_local ? "Local file" : "")}
                        </small>
                      </div>
                    </div>
                  </td>
                  <td className="hide-sm">
                    {isPlaylists ? (
                      r.items_captured_at ? (
                        (r.item_count || 0).toLocaleString()
                      ) : (
                        <span className="muted">Metadata only</span>
                      )
                    ) : isArtists ? (
                      <span className="genres">
                        {r.genres?.slice(0, 3).map((g) => (
                          <span key={g} className="chip">
                            {g}
                          </span>
                        )) || "—"}
                      </span>
                    ) : (
                      <span className="truncate">{r.album || "—"}</span>
                    )}
                  </td>
                  {!isArtists && (
                    <td
                      className="hide-md"
                      title={r.added_at ? date(r.added_at) : undefined}
                    >
                      {isPlaylists ? (
                        <Badge good={!!r.is_owned}>
                          {r.is_owned ? "Yours" : "Followed"}
                        </Badge>
                      ) : r.added_at ? (
                        date(r.added_at, "day")
                      ) : (
                        "—"
                      )}
                    </td>
                  )}
                  {!isPlaylists && !isArtists && (
                    <td className="num">{duration(r.duration_ms)}</td>
                  )}
                  <td className="link-cell">
                    <SpotifyLink
                      url={r.spotify_url}
                      label={`Open ${r.name} in Spotify`}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data.total > PAGE && (
        <div className="pagination">
          <span>
            {`${(offset + 1).toLocaleString()}–${Math.min(offset + PAGE, data.total).toLocaleString()} of ${data.total.toLocaleString()}`}
          </span>
          <div className="actions">
            <span className="muted">
              Page {Math.floor(offset / PAGE) + 1} of{" "}
              {Math.ceil(data.total / PAGE)}
            </span>
            <button
              aria-label="Previous page"
              disabled={offset === 0}
              onClick={() => page(Math.max(0, offset - PAGE))}
            >
              <ChevronLeft size={16} />
            </button>
            <button
              aria-label="Next page"
              disabled={offset + PAGE >= data.total}
              onClick={() => page(offset + PAGE)}
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
