import { useState } from "react";
import { Action, ago, api, date, Status } from "../api";
import { Badge, CopyCode } from "../components";

export function SettingsPage({
  status,
  disabled,
  action,
}: {
  status: Status;
  disabled: boolean;
  action: Action;
}) {
  const { setup } = status;
  const [clientId, setClientId] = useState("");
  return (
    <div className="settings-grid">
      <section className="panel">
        <span className="step">01</span>
        <h2>Connect Spotify</h2>
        <div className="actions">
          <Badge
            good={status.configured}
            tone={status.configured ? "good" : "warn"}
          >
            {status.configured ? "Client ID saved" : "Client ID needed"}
          </Badge>
          <Badge good={status.connected}>
            {status.connected ? "Connected" : "Disconnected"}
          </Badge>
          <Badge good={status.restore_authorized}>
            {status.restore_authorized
              ? "Recovery authorized"
              : "Read-only access"}
          </Badge>
        </div>
        <details className="client-id" open={!status.configured}>
          <summary>
            {status.configured ? "Change Client ID" : "Add your Client ID"}
          </summary>
          <p>
            If someone shared MusiVault with you, paste the Client ID they sent.
            They also need to add your Spotify email under User Management in
            their Spotify Developer app.
          </p>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void action(
                () => api("/client-id", { client_id: clientId }),
                "Client ID saved. Connect Spotify next.",
              );
            }}
          >
            <label className="field-label" htmlFor="client-id">
              Spotify Client ID
            </label>
            <input
              id="client-id"
              value={clientId}
              onChange={(event) => setClientId(event.target.value)}
              autoComplete="off"
              spellCheck={false}
            />
            <button disabled={disabled || !clientId.trim()}>
              Save Client ID
            </button>
          </form>
          <p>
            Using your own Spotify Developer app? Add this exact redirect URI to
            its settings:
          </p>
          <CopyCode>{setup.redirect_uri}</CopyCode>
        </details>
        <div className="actions spaced">
          <a
            className={
              "button primary" + (status.configured ? "" : " disabled")
            }
            href="/login"
          >
            {status.connected ? "Reconnect Spotify" : "Connect Spotify"}
          </a>
          {status.connected && (
            <button
              onClick={() =>
                void action(
                  () => api("/disconnect", {}),
                  "Spotify disconnected. Local data is preserved.",
                )
              }
              disabled={disabled}
            >
              Disconnect
            </button>
          )}
        </div>
        {!status.restore_authorized && (
          <>
            <p>Playlist recovery needs extra permission to create playlists.</p>
            <a className="button" href="/login?restore=1">
              Authorize playlist recovery
            </a>
          </>
        )}
      </section>
      <section className="panel">
        <span className="step">02</span>
        <h2>Storage & cloud</h2>
        <p>Library database</p>
        <CopyCode>{setup.database}</CopyCode>
        <p>Local snapshots · newest {setup.retention} kept</p>
        <CopyCode>{setup.backups}</CopyCode>
        {setup.cloud_folder ? (
          <>
            <p>
              Cloud copies · each backup is copied here, checked, and the newest{" "}
              {setup.cloud_retention} are kept
            </p>
            <CopyCode>{setup.cloud_folder}</CopyCode>
          </>
        ) : (
          <p>
            To copy backups to Google Drive, OneDrive, or Dropbox, add{" "}
            <code>MUSIVAULT_CLOUD_FOLDER=G:\My Drive\MusiVault Backups</code>{" "}
            (any folder the desktop app syncs) to .env and restart. rclone
            remotes work too via <code>MUSIVAULT_CLOUD_REMOTE</code>.
          </p>
        )}
        <div className="actions">
          {!setup.cloud_folder && (
            <Badge
              good={setup.rclone_installed}
              tone={setup.rclone_installed ? "good" : "neutral"}
            >
              {setup.rclone_installed ? "rclone installed" : "rclone not found"}
            </Badge>
          )}
          <Badge good={!!(setup.cloud_folder || setup.cloud_remote)}>
            {setup.cloud_folder
              ? `Synced folder · keeps ${setup.cloud_retention}`
              : setup.cloud_remote
                ? `Remote: ${setup.cloud_remote}`
                : "Local backups only"}
          </Badge>
        </div>
      </section>
      <section className="panel">
        <span className="step">03</span>
        <h2>Automatic backups</h2>
        {setup.packaged ? (
          <p>
            Daily backups are a choice in the MusiVault installer. Run it again
            to turn them on or off; your library stays in place.
          </p>
        ) : (
          <>
            <p>
              After your first successful sync, install the daily Windows task
              from the project directory:
            </p>
            <CopyCode>
              {
                ".\\scripts\\install_windows_task.ps1 -PythonExe (poetry env info --executable)"
              }
            </CopyCode>
          </>
        )}
        <p>
          Runs at 3:00 AM and catches up after a missed start. The scheduled
          user needs access to this vault and its cloud folder.
        </p>
        <p>
          Latest CLI / scheduled run:{" "}
          <strong
            title={
              status.latest_scheduled
                ? date(status.latest_scheduled.created_at)
                : undefined
            }
          >
            {status.latest_scheduled
              ? `${status.latest_scheduled.status} · ${ago(status.latest_scheduled.created_at)}`
              : "No run yet"}
          </strong>
        </p>
      </section>
      <section className="panel">
        <span className="step">04</span>
        <h2>About your vault</h2>
        <p>
          MusiVault stores playlist and music metadata. It does not download
          audio.
        </p>
        <p>
          Spotify exposes followed playlists as metadata only. Local and
          unavailable songs stay recorded, but cannot always be recreated.
        </p>
        <p>
          Statistics show Spotify’s top-item rankings and changes between your
          saved snapshots. They are not a complete listening history.
        </p>
        <p className="muted">
          Shortcuts: press <kbd>/</kbd> in Library to search, and <kbd>Esc</kbd>{" "}
          to clear.
        </p>
      </section>
    </div>
  );
}
