import { useMemo, useState } from "react";
import { ArrowRight, History, Search, TriangleAlert } from "lucide-react";
import { Action, api, date, Plan, plural, Recoverable, Snapshot } from "../api";
import { Badge } from "../components";

export function Recovery({
  snapshots,
  authorized,
  disabled,
  action,
}: {
  snapshots: Snapshot[];
  authorized: boolean;
  disabled: boolean;
  action: Action;
}) {
  const [snapshot, setSnapshot] = useState("");
  const [items, setItems] = useState<Recoverable[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [collab, setCollab] = useState(false);
  const [filter, setFilter] = useState("");
  const [plan, setPlan] = useState<Plan>();
  const [confirm, setConfirm] = useState(false);

  const eligible = (p: Recoverable) =>
    p.is_owned || (collab && p.collaborative);
  const visible = useMemo(
    () =>
      items
        .filter((p) =>
          p.name.toLowerCase().includes(filter.trim().toLowerCase()),
        )
        .sort(
          (a, b) =>
            Number(eligible(b)) - Number(eligible(a)) ||
            a.name.localeCompare(b.name),
        ),
    [items, filter, collab],
  );
  const visibleEligible = visible.filter(eligible).map((p) => p.spotify_id);
  const allVisibleSelected =
    visibleEligible.length > 0 &&
    visibleEligible.every((id) => selected.includes(id));
  const change = (next: string[]) => {
    setSelected(next);
    setPlan(undefined);
    setConfirm(false);
  };
  const selectedSongs = items
    .filter((p) => selected.includes(p.spotify_id))
    .reduce((sum, p) => sum + p.item_count, 0);

  return (
    <section className="panel recovery">
      <div className="recovery-intro">
        <span className="snapshot-icon">
          <History size={27} />
        </span>
        <div>
          <h2>Restore with confidence.</h2>
          <p>
            Recovery creates <em>new</em> Spotify playlists — it never edits or
            deletes existing ones. Review names, visibility, and unavailable
            songs before anything is created.
          </p>
        </div>
      </div>
      <ol className="stepper" aria-label="Recovery steps">
        <li className={snapshot ? "done" : "current"}>Choose snapshot</li>
        <li className={plan ? "done" : snapshot ? "current" : ""}>
          Select playlists
        </li>
        <li className={plan ? "current" : ""}>Review & confirm</li>
      </ol>
      <label className="field-label">
        1. Choose a verified snapshot
        <select
          value={snapshot}
          onChange={(e) => {
            const id = e.target.value;
            setSnapshot(id);
            setPlan(undefined);
            setItems([]);
            setSelected([]);
            setConfirm(false);
            setFilter("");
            if (id)
              void action(async () =>
                setItems(
                  (
                    await api<{ items: Recoverable[] }>(
                      `/snapshots/${id}/playlists`,
                    )
                  ).items,
                ),
              );
          }}
        >
          <option value="">Select a snapshot</option>
          {snapshots.map((s) => (
            <option key={s.id} value={s.id}>
              {date(s.captured_at)} · {plural(s.counts.playlists, "playlist")}
            </option>
          ))}
        </select>
      </label>
      {snapshot && (
        <>
          <h3>2. Select playlists</h3>
          {!items.length ? (
            <p className="muted">No playlists in this snapshot.</p>
          ) : (
            <>
              <div className="toolbar recovery-tools">
                <label className="search">
                  <Search size={16} />
                  <input
                    aria-label="Filter playlists"
                    placeholder={`Filter ${plural(items.length, "playlist")}…`}
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  />
                </label>
                <div className="actions">
                  <label className="checkbox inline">
                    <input
                      type="checkbox"
                      checked={collab}
                      onChange={(e) => {
                        setCollab(e.target.checked);
                        change([]);
                      }}
                    />
                    Include collaborative playlists
                  </label>
                  <button
                    disabled={!visibleEligible.length}
                    onClick={() =>
                      change(
                        allVisibleSelected
                          ? selected.filter(
                              (id) => !visibleEligible.includes(id),
                            )
                          : [...new Set([...selected, ...visibleEligible])],
                      )
                    }
                  >
                    {allVisibleSelected
                      ? "Clear selection"
                      : `Select ${filter ? "matching" : "all eligible"}`}
                  </button>
                </div>
              </div>
              <div className="playlist-choices">
                {visible.map((p) => (
                  <label
                    className={
                      "playlist-choice" + (eligible(p) ? "" : " ineligible")
                    }
                    key={p.spotify_id}
                    title={
                      eligible(p)
                        ? undefined
                        : "Only playlists you own (or collaborative ones, if included) can be recreated."
                    }
                  >
                    <input
                      type="checkbox"
                      checked={selected.includes(p.spotify_id)}
                      disabled={!eligible(p)}
                      onChange={(e) =>
                        change(
                          e.target.checked
                            ? [...selected, p.spotify_id]
                            : selected.filter((i) => i !== p.spotify_id),
                        )
                      }
                    />
                    <strong>{p.name}</strong>
                    <span>{plural(p.item_count, "item")}</span>
                    <Badge good={p.is_owned}>
                      {p.is_owned
                        ? "Owned"
                        : p.collaborative
                          ? "Collaborative"
                          : "Not eligible"}
                    </Badge>
                  </label>
                ))}
                {!visible.length && (
                  <p className="muted">No playlists match “{filter}”.</p>
                )}
              </div>
            </>
          )}
          <div className="recovery-footer">
            <span className="muted">
              {selected.length
                ? `${plural(selected.length, "playlist")} · ${plural(selectedSongs, "song")} selected`
                : "Nothing selected yet"}
            </span>
            <button
              className="primary"
              disabled={!selected.length || disabled}
              onClick={() =>
                void action(async () => {
                  setPlan(
                    await api<Plan>("/restore-plans", {
                      snapshot_id: snapshot,
                      playlist_ids: selected,
                      include_collaborative: collab,
                    }),
                  );
                  setConfirm(false);
                })
              }
            >
              Preview recovery <ArrowRight size={16} />
            </button>
          </div>
        </>
      )}
      {plan && (
        <div className="restore-preview">
          <h3>3. Review your recovery</h3>
          <p className="muted">
            {plural(plan.plan.counts.playlists, "new playlist")} ·{" "}
            {plural(plan.plan.counts.items, "song")} to add
            {plan.plan.counts.skipped_items > 0 &&
              ` · ${plural(plan.plan.counts.skipped_items, "song")} can’t be restored`}
          </p>
          {plan.plan.playlists.map((p) => (
            <div className="preview-row" key={p.source_spotify_id}>
              <h3>
                {p.name} <Badge>{p.public ? "Public" : "Private"}</Badge>
              </h3>
              <p>
                {p.uris.length} restorable items · {p.skipped_items.length}{" "}
                skipped
              </p>
              {p.skipped_items.length > 0 && (
                <details>
                  <summary>Review skipped items</summary>
                  {p.skipped_items.map((i, n) => (
                    <p key={n}>
                      {i.name || "Unnamed item"}: {i.reason}
                    </p>
                  ))}
                </details>
              )}
            </div>
          ))}
          {!authorized ? (
            <div className="callout">
              <TriangleAlert size={18} />
              <span>MusiVault needs permission to create playlists.</span>
              <a className="button" href="/login?restore=1">
                Authorize playlist recovery
              </a>
            </div>
          ) : (
            <>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={confirm}
                  onChange={(e) => setConfirm(e.target.checked)}
                />
                I confirm creation of these new playlists in Spotify.
              </label>
              <button
                className="primary"
                disabled={!confirm || disabled}
                onClick={() =>
                  void action(async () => {
                    await api(`/restore-plans/${plan.id}/apply`, {
                      confirm: true,
                    });
                    setPlan(undefined);
                    setConfirm(false);
                    setSelected([]);
                  }, "Recovery started. Follow it in Backups → Operation history.")
                }
              >
                Create new playlists
              </button>
            </>
          )}
        </div>
      )}
      <p className="muted spaced">
        To recover the database itself, use Export database in Backups and save
        it to a separate location.
      </p>
    </section>
  );
}
