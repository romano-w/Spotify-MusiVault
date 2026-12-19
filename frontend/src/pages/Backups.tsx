import {
  Archive,
  ArrowDownToLine,
  Cloud,
  Database,
  ShieldCheck,
  Upload,
} from "lucide-react";
import {
  Action,
  ago,
  api,
  bytes,
  cloudTarget,
  date,
  Job,
  plural,
  Snapshot,
  Status,
} from "../api";
import { Badge, Empty, JobList } from "../components";

export function Backups({
  status,
  snapshots,
  jobs,
  disabled,
  action,
  start,
}: {
  status: Status;
  snapshots: Snapshot[];
  jobs: Job[];
  disabled: boolean;
  action: Action;
  start: (kind: string, snapshot?: string) => Promise<void>;
}) {
  const target = cloudTarget(status.setup);
  const cloud = !!target;
  return (
    <>
      <div className="toolbar">
        <span>
          {plural(snapshots.length, "snapshot")} · newest{" "}
          {status.setup.retention} kept locally
          {cloud &&
            ` · newest ${status.setup.cloud_retention} copied to ${target}`}
        </span>
        <div className="actions">
          <label className={"button" + (disabled ? " disabled" : "")}>
            <Upload size={16} />
            Import snapshot
            <input
              type="file"
              accept=".zip"
              disabled={disabled}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  const data = new FormData();
                  data.append("file", file);
                  void action(
                    () => api("/snapshots/import", data),
                    "Snapshot imported and verified.",
                  );
                }
                e.target.value = "";
              }}
            />
          </label>
          <button disabled={disabled} onClick={() => void start("backup")}>
            <Archive size={16} />
            Back up local data
          </button>
        </div>
      </div>
      {!snapshots.length ? (
        <Empty title="A fresh start for your archive">
          Sync Spotify to create a backup, or import an existing MusiVault
          snapshot.
        </Empty>
      ) : (
        <div className="snapshot-list">
          {snapshots.map((s, i) => (
            <section className="panel snapshot" key={s.id}>
              <div className="snapshot-top">
                <span className="snapshot-icon">
                  <Archive size={23} />
                </span>
                <div>
                  <h3>
                    {date(s.captured_at)}{" "}
                    {i === 0 && <Badge tone="good">Latest</Badge>}
                  </h3>
                  <p>
                    {plural(s.counts.playlists, "playlist")} ·{" "}
                    {plural(s.counts.saved_tracks, "liked song")} ·{" "}
                    {bytes(s.size)} · {ago(s.captured_at)}
                  </p>
                </div>
                <Badge tone={s.local_status === "failed" ? "bad" : "good"}>
                  {s.local_status === "failed"
                    ? "Verification failed"
                    : "Local verified"}
                </Badge>
              </div>
              <div className="snapshot-footer">
                <span>
                  <Cloud size={15} />
                  Cloud: {cloud ? s.cloud_status : "not configured"}
                  {s.verified_at && (
                    <>
                      {" "}
                      · <ShieldCheck size={14} /> checked {ago(s.verified_at)}
                    </>
                  )}
                </span>
                <div className="actions">
                  <a
                    className="button"
                    href={`/api/snapshots/${s.id}/download`}
                  >
                    <ArrowDownToLine size={15} />
                    ZIP
                  </a>
                  <a
                    className="button"
                    href={`/api/snapshots/${s.id}/database`}
                    title="Download only the SQLite database from this snapshot"
                  >
                    <Database size={15} />
                    Export database
                  </a>
                  <button
                    disabled={disabled}
                    onClick={() => void start("verify", s.id)}
                  >
                    <ShieldCheck size={15} />
                    Verify
                  </button>
                  <button
                    disabled={disabled || !cloud}
                    title={
                      cloud
                        ? undefined
                        : "Set MUSIVAULT_CLOUD_REMOTE to enable uploads"
                    }
                    onClick={() => void start("upload", s.id)}
                  >
                    <Cloud size={15} />
                    Upload
                  </button>
                </div>
              </div>
            </section>
          ))}
        </div>
      )}
      <section className="panel">
        <h2>Operation history</h2>
        <JobList jobs={jobs} />
      </section>
    </>
  );
}
