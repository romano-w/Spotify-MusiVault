# Spotify MusiVault

A personal Windows music archive with a React dashboard, Flask API, and SQLite storage. Connect Spotify, browse your collected library offline, view top tracks and artists, compare snapshots, and recreate selected playlists.

## Install on Windows (no coding)

Each person needs a Client ID from a Spotify Developer app. The app's owner can share theirs with up to five friends.

**If you are sharing it with a friend:**

1. In the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), open your app, then **User Management**. Add your friend's name and the exact email on their Spotify account.
2. Check that the app's Redirect URIs include `http://127.0.0.1:8888/callback`.
3. Send your friend the installer and your **Client ID** privately. Never send the Client Secret; they do not need it.

**If you are installing it:**

1. Run `MusiVault-Setup-<version>.exe`. It is not code-signed, so Windows may warn you. If you trust the person who sent it, choose **More info**, then **Run anyway**.
2. Keep **Back up my library every day** ticked if you want daily backups. No administrator rights are needed.
3. In MusiVault, open **Settings**, paste the Client ID, choose **Save Client ID**, then **Connect Spotify**.
4. Choose **Sync now**. A large library can take an hour or more.

Closing the minimized MusiVault window stops the app. Your library and backups live in `%LOCALAPPDATA%\MusiVault`, separate from the program, and stay there if you uninstall. For optional settings such as cloud copies, add a line to the `.env` file in that folder and restart MusiVault. Spotify asks you to reconnect every six months.

If something looks wrong, run `%LOCALAPPDATA%\Programs\MusiVault\MusiVault.exe check` in a terminal. A 403 error after signing in usually means your Spotify email is not in the owner's User Management list.

## Run from source

Requirements: Python 3.12, Poetry, Node.js 20.19+ or 22+, Spotify Premium, and a Spotify Developer app with your account allowed to use it. The dashboard also works locally before you connect Spotify.

```powershell
poetry env use 3.12
poetry install
npm --prefix frontend ci
npm --prefix frontend run build
Copy-Item .env.example .env  # only if you do not already have .env
```

Set SPOTIFY_CLIENT_ID in `.env`, or paste it into Settings after starting the app. SPOTIFY_CLIENT_SECRET is optional; without it, MusiVault signs in with PKCE. Register this exact Redirect URI in the Spotify Developer Dashboard:

```text
http://127.0.0.1:8888/callback
```

Then start the app:

```powershell
poetry run musivault serve
# Or use the Windows launcher:
.\Start-MusiVault.ps1
```

The launcher uses `.venv312` when available, otherwise Poetry. It opens your browser and serves the dashboard through Waitress on 127.0.0.1 only. Keep the process running while using the app; Ctrl+C stops it. Launching again while it runs just opens the dashboard. `musivault serve --no-browser` starts without opening a tab. The older `run_app.py` and `start_server.py` launchers still work and run this same command.

For one-click access, add Desktop and Start menu shortcuts. Each opens the dashboard and runs the server in a minimized window; close that window to stop it:

```powershell
.\scripts\create_shortcut.ps1
```

On this checkout, a project-local Python 3.12 environment may already be available:

```powershell
.\.venv312\Scripts\python.exe -m spotify_musivault.cli serve
```

Choose **Connect Spotify**, then **Sync now**. Connecting alone never collects data or creates playlists. A successful sync publishes the collected library and a verified backup. Library and Statistics remain available after disconnecting Spotify.

## What is included

- Overview: library totals, recently liked songs, your current top artists, job progress, and local/cloud backup health.
- Library: liked songs, playlists with ordered duplicate-preserving entries, and followed artists. Search matches titles, artists, albums, and genres (press `/` to focus it); sort by date added, title, artist, length, or playlist size.
- Statistics: Spotify top tracks/artists across three time ranges; liked-song insights (songs liked per year, release decades, most-liked artists, followed genres); and named additions, removals, metadata changes, and ordered playlist differences between snapshots.
- Trends: interactive charts of your liked-song history in local time. Includes monthly and cumulative timelines, a daily calendar, a weekday-by-hour heatmap, genre drift, artist journeys, discovery and freshness trends. Click any month, day, genre cell, or artist to list the songs behind it.
- Backups: create, verify, download, import, compare, and upload snapshots. Export SQLite to a separate file without replacing the running database.
- Recovery: select owned playlists (optionally collaborative), preview names/visibility/skipped items, then confirm creation of new playlists. Request recovery permissions in Settings first.
- Settings: Spotify readiness, storage paths, optional cloud setup, and scheduling instructions.

MusiVault stores metadata, not audio. Followed playlist contents may be unavailable through Spotify. Local and unavailable playlist entries remain documented but can be skipped during recovery. Top-item rankings are not a complete listening history. Snapshot comparisons only cover periods you have captured.

## Optional cloud backup

Your library database (`spotify_data.db`) is personal data and is never committed to git. Protect it with snapshots stored off this machine. Keep the live database on a local disk: sync clients can corrupt an open SQLite file.

**Simplest: a synced folder.** If the Google Drive, OneDrive, or Dropbox desktop app is installed, MusiVault can copy each verified snapshot into a folder it syncs. Snapshots stay in `backups` locally as well. In `.env`, set an absolute path:

```text
MUSIVAULT_CLOUD_FOLDER=G:\My Drive\MusiVault Backups
# Optional; defaults to MUSIVAULT_RETENTION
MUSIVAULT_CLOUD_RETENTION=30
```

Each copy is written under a temporary name, checked against the original's SHA-256, then renamed into place, so the sync app never uploads a partial file. After each copy, MusiVault deletes older `musivault-*.zip` files in that folder beyond the retention count. Other files there are never touched. Deleted copies go to the provider's trash. If the drive is offline (for example, the sync app isn't running), the local backup still succeeds; retry the copy with Upload in Backups.

**Verified uploads with rclone.** rclone works with Google Drive, OneDrive, Dropbox, Backblaze B2, Cloudflare R2, and S3. Install rclone, run `rclone config`, and create a remote. In `.env`, set:

```text
MUSIVAULT_CLOUD_REMOTE=gdrive:Spotify-MusiVault
```

Restart MusiVault. Local backups remain usable if cloud uploads fail. Retry uploads from Backups. Cloud verification downloads the uploaded object to temporary storage and compares its SHA-256 checksum, so each upload uses additional download bandwidth and temporary disk space. rclone remote snapshots are retained until you remove them yourself; only synced folders are pruned automatically.

## Daily Windows backups

After a successful interactive sync, install a daily 3:00 AM task:

```powershell
.\scripts\install_windows_task.ps1 -PythonExe (poetry env info --executable)
# For this checkout's alternate local environment:
.\scripts\install_windows_task.ps1 -PythonExe (Resolve-Path .\.venv312\Scripts\python.exe)
```

The task runs as the registering user and catches up after missed starts. That user needs access to `.env`, the local authorization store, and the cloud folder or rclone configuration. The task runs the same service as the dashboard, shares its account authorization, and cannot overlap a manual operation. Settings shows the latest CLI/scheduled run; detailed results appear in Backups. The default task does not guarantee execution while the user is logged out. On laptops it runs on battery and is not stopped when unplugged; if the PC is asleep at 3:00 AM, it runs once it wakes. A full sync of a large library can take 30 minutes or more. If sleep or a shutdown interrupts it, the published library and backups stay intact, and the next run starts over.

## CLI and recovery

```powershell
poetry run musivault auth
poetry run musivault sync
poetry run musivault backup
poetry run musivault verify backups/musivault-EXAMPLE.zip
poetry run musivault restore-playlists backups/musivault-EXAMPLE.zip
poetry run musivault restore-playlists backups/musivault-EXAMPLE.zip --apply
poetry run musivault restore-database backups/musivault-EXAMPLE.zip recovered.db
```

`auth` opens the shared local web authorization flow; stop the server when finished if only scheduled CLI use is needed. Playlist recovery defaults to a dry run; `--apply` explicitly creates new playlists. After an interrupted or failed recovery, inspect Operation history and any newly created Spotify playlists before submitting another plan: uncertain writes are never automatically retried. Database recovery refuses to overwrite a destination unless `--overwrite` is supplied; stop the app before any manual replacement of its live database.

## Storage and reliability

Paths in `.env` are resolved relative to the project directory (or `%LOCALAPPDATA%\MusiVault` for the installed app; set the MUSIVAULT_HOME environment variable to choose another folder), consistently across browser, CLI, and scheduled tasks. Defaults:

| Setting | Default |
| --- | --- |
| MUSIVAULT_DATABASE_PATH | spotify_data.db |
| MUSIVAULT_BACKUP_DIR | backups |
| MUSIVAULT_STATE_DIR | .musivault |
| SPOTIFY_CACHE_PATH | .musivault/spotify-token.json |
| MUSIVAULT_RETENTION | 30 |
| MUSIVAULT_CLOUD_FOLDER | (none) |
| MUSIVAULT_CLOUD_RETENTION | same as MUSIVAULT_RETENTION |

The vault binds to a single Spotify account. Use separate database, state, token, and backup paths for another vault. Protect the local account and filesystem: the token file contains refresh credentials. Tokens and session secrets are excluded from snapshot archives.

Sync clones the published database into staging, captures required inventories, and promotes only a complete result through SQLite's transactional backup API. Required collection failures leave the old library and snapshots intact. Optional metadata/statistics errors appear as warnings; some prior statistics may remain visible. A file lock serializes writers across processes, while job and recovery records live in a separate operational database.

Each ZIP contains SQLite, portable reconstruction JSON, and a versioned checksum manifest. Temporary archives are verified before publication and retention cleanup. Imports permit only the expected three members and enforce a 512 MiB upload / 2 GiB expanded-size limit. Database migrations create a `.pre-migration-*.bak` file before upgrading existing data. Existing version-1 snapshot archives remain supported.

## Development and validation

```powershell
poetry run pytest
poetry run ruff check app spotify_musivault tests
poetry run black --check app spotify_musivault tests
npm --prefix frontend run build
npm --prefix frontend exec playwright install chromium  # or set $env:PW_CHANNEL = 'msedge' to use Edge
$env:MUSIVAULT_TEST_PYTHON = '"' + (poetry env info --executable) + '"'
npm --prefix frontend test
```

Browser tests start a real Flask/Waitress API backed by a temporary vault and a deterministic Spotify double. They cover connection, sync, browsing, search, statistics, snapshot comparison, explicit recovery confirmation, disconnect/offline browsing, mobile layout, and server errors. They never access your Spotify account. CI runs the backend checks, production build, and browser tests on Windows.

For frontend development, run the backend and `npm --prefix frontend run dev`. The development proxy targets port 8888. Production builds are served directly by Flask.

### Building the installer

The `Package for Windows` workflow builds the installer, then installs, exercises, and uninstalls it on a clean Windows machine. Every pull request gets a downloadable `MusiVault-Setup` artifact. Pushing a tag such as `v0.2.0` publishes the installer as a GitHub release; the tag must match the version in `pyproject.toml`.

### Live acceptance checklist

1. Register the callback above and connect your own Spotify account.
2. Sync and confirm a verified local snapshot, then verify/download it.
3. Configure rclone and confirm an upload completes with cloud status Verified.
4. In Recovery, deliberately select a small owned playlist, review its preview, and confirm creation. Compare the new playlist's supported items and order with the source.

These live steps require your Spotify sign-in and cloud configuration; automated tests do not establish live-account acceptance.

## Troubleshooting

- Redirect rejected: the URI in Spotify Developer settings must exactly match `.env`; use 127.0.0.1, not localhost.
- Authorization expired/revoked: reconnect Spotify from Settings. Scheduled commands never prompt interactively.
- Wrong account: reconnect the account already bound to the vault.
- Port in use: stop the previous MusiVault process; keep only one server running for this vault.
- Cloud failed: verify rclone configuration and permissions; the local snapshot is still intact.
- Dashboard unavailable: run the frontend production build before starting the app.

MIT License. See LICENSE.
