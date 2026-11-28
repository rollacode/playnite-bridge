# Upstream investigation

Inspected 28 November 2026, pinned to
[v1.5.3 / 707162179adc8c548316de04e73b12527cc6f639](https://github.com/rollacode/playnite-bridge/tree/707162179adc8c548316de04e73b12527cc6f639).
GitHub's latest release was v1.5.3 on inspection. The cloned default branch had
the same commit; no newer production code was substituted.

## Build and runtime

- `sync-backend/Cargo.toml`: Rust edition 2021, no explicit `rust-version`, no
  toolchain file. The deployment selects official `rust:1.94.0-bookworm`, not an
  upstream-declared minimum. Compatibility and `--locked` resolution still require image-build validation.
- Main dependencies: Axum 0.8.8, Tokio 1.50.0, rusqlite 0.32 with bundled SQLite,
  tower-http, serde, chrono, clap; exact transitive versions in Cargo.lock.
- No upstream Dockerfile/Compose or Linux target matrix was found in the pinned
  tree. Release assets provide a Windows x64 backend and the .pext extension.
  Target for this deployment is native `x86_64-unknown-linux-gnu` / linux/amd64.
  ARM64/musl are not claimed tested or supported by this bundle.
- Unconditional Tao/Wry/tray dependencies prevent a minimal headless-only build.
  The single patch makes GUI dependencies optional under a default `gui` feature.
  Docker uses `--no-default-features`, retaining upstream Cargo.lock unchanged.
- Verified CLI: `--headless`, `--config PATH` / `-c PATH`, standard help/version
  from clap. There are no verified `--port` or `--data-dir` flags.
- Config is TOML, not environment-expanded: `[server] host/port`, `[database]
  path. Default is `0.0.0.0:19822` and relative `./playnite-sync.db`.
  `RUST_LOG` configures tracing. `HOME` is deployment housekeeping, not a backend
  data-path setting. `.env.example` variables belong to Compose only.
- Discovery and sync config structs exist but their tuning fields are unused.
  Do not rely on `max_push_batch` or `log_retention_days` to enforce limits.
- Static files are committed HTML/CSS/JS, served by tower-http `ServeDir`.
  No Node build is needed. Discovery checks config-relative, executable-relative,
  CWD-relative and build-tree paths. Assets live beside the runtime executable.
- SQL migrations are embedded with `include_str!` and run on startup. We add no
  migrations or downgrade logic. Runtime package version still reports upstream
  crate `0.1.0`; identify the actual release using UPSTREAM_VERSION and image label.
- GUI autostart is Windows-only. Do not toggle “Launch on Startup” in the Linux
  dashboard: one upstream API route invokes PowerShell. Compose handles startup.

## Persistence and lifecycle

`src/db/mod.rs` enables WAL, synchronous NORMAL, foreign keys and a 5-second busy
timeout. The DB contains clients/API keys, registration code, admin key, game
records, collections, aliases, per-device installation state, cursors and logs.

`src/main.rs` places artwork next to the DB;
`src/db/images.rs` uses `images/<first-two-hash-characters>/<hash>.bin`.
The entire `/data` bind mount preserves the DB, WAL/SHM and image tree. Configuration
is a separate read-only `config.toml` mount and is included in backups.

There is no dedicated readiness route. `/api/dashboard/overview` queries the
database and is the health check. `/api/network` only returns startup network
information; it does not validate the database. Health status alone does not
restart an unhealthy Docker container; `unless-stopped` restarts exited processes.

Upstream headless mode sleeps forever while the server runs on another thread;
a bind failure there need not terminate the main process, and there is no graceful
SIGTERM handler. The patch runs headless serving on the main runtime, propagates
bind/serve errors and handles SIGTERM/Ctrl+C with Axum graceful shutdown. It also
stops logging the admin key and registration code. It changes no sync algorithms,
routes, authentication rules, SQL migrations or frontend code.

## Security: registration is not a dashboard login

`src/api/mod.rs`, `clients.rs`, `sync.rs`, `auth.rs` establish:

| Endpoint/group | Upstream access |
|---|---|
| Dashboard/static files, games, artwork downloads | Public |
| `/api/config/regcode` | Public; returns registration code |
| `/api/clients/request`, `/pending` | Public |
| `/api/clients/{id}/status` | Public; returns active client's API key |
| `dashboard-approve`, `dashboard-reject`, `dashboard-remove` | Public mutation routes |
| `/api/clients/register`, `/{id}/approve` | Handler checks admin key or registration code, but code is public |
| Sync push/pull and image upload | Bearer client key required |
| Other protected client/admin routes | Shared auth accepts client or admin key; no general admin-only role separation |

Client IDs can be obtained from public dashboard summaries. Tokens and registration
code are stored in SQLite, not encrypted. CORS is permissive. Any peer with access
must therefore be treated as a backend administrator. API exposure cannot be made
safe merely by keeping the PSR code private. Browser-origin risks remain even on
trusted devices; tailnet ACLs are not an application login or CSRF protection.
The dashboard also inserts some metadata into HTML (for example completion status)
without escaping. Do not ingest untrusted metadata as if it were a sanitised web UI.

The Windows plugin's API on **19821** is separate: it has bearer authentication and
powerful launch/install/eval endpoints. It need not accept inbound LAN connections
for sync. Keep it localhost-only. The Rust sync backend on **19822** does not expose
that C# eval API. See NETWORKING.md for the deployment boundary and remaining gates.

## Discovery

The backend executes `tailscale ip -4` and `tailscale status --self --json` if the
binary exists; it is intentionally absent from the image. The “Tailscale not
detected” log does not prevent network access through a separately configured private route.

The plugin's `BackendDiscovery.cs` actually probes localhost and online Tailscale
peer addresses on port 19822. The inspected method has no LAN broadcast discovery,
despite README wording. The backend discovery module is not wired into main.
Use the verified **Or URL** field. Do not advertise container-internal `172.x`
addresses from `/api/network` as client connection addresses. No host networking
or broadcast ports are required for the Bridge container.

## Matching and sync behaviour

Backend canonical key: `lowercase(source) + ':' + gameId`. Local Playnite GUIDs can
differ; the backend records aliases. Missing/empty source or gameId is unsyncable.

| Case | Expected behaviour from source |
|---|---|
| Same entitlement, same source + store ID on both PCs | One canonical backend record |
| Same title owned on Steam and GOG | Separate records, no cross-store dedup |
| Different editions | Separate only when store IDs differ; title text is not the identity |
| DLC/supplementary entries | No special DLC detection/merge; depends on storefront importer and store ID |
| Source renamed/case changed | Backend lowercases; Windows exact-source lookup is case-sensitive, so keep names consistent |

Client lookup tries source+gameId, then a sourceless local entry with the same gameId,
then GUID. The sourceless fallback can be ambiguous across stores. Newly pulled
entries are basic `Game` objects: no store plugin ID, install action or launch
action is reconstructed. Install the appropriate library integrations on the secondary client
and test entitlement matching before importing its entire account catalogue.

Scalars use incoming modified timestamps with lexical last-writer-wins on the
backend (strictly greater; ties keep existing values). Playtime/count use MAX, not
addition; resetting them downward will not propagate. Keep Windows clocks synced.
Client field application is narrower than server storage: descriptions fill only
empty values; empty completion status does not clear a local status. Offline edits
and timestamp formats need physical validation.

Collections are unioned. Backend removal tombstones exist, but the inspected client
push calls do not supply removals and pulls add memberships without removing old
ones. Stale pushes can re-add removed memberships. Whole-game deletion tombstones
are absent. Do not use deletion/category removal as if they were reliable sync.
Use a hidden flag for unwanted games where suitable; it is not a deletion fix.

Relevant open issues checked:

- [#1 headless Linux/Docker](https://github.com/rollacode/playnite-bridge/issues/1)
- [#2 reactive sync / reverting completion status](https://github.com/rollacode/playnite-bridge/issues/2)
- [#3 deleted games return](https://github.com/rollacode/playnite-bridge/issues/3)

[v1.5.3 release notes](https://github.com/rollacode/playnite-bridge/releases/tag/v1.5.3)
describe completion-status timestamp and stale-push fixes and report upstream tests.
Those are not our test results, and #2 remains open. Reactive pushes are debounced
for five seconds and can be skipped while sync/game activity is in progress; use
periodic sync as well and verify on both devices.

## Large-library issue demonstrated locally

`games.rs::changed_since` selects `updated_at > ?1`, orders only by timestamp and
fetches `limit+1` rows. `/sync/pull` returns at most `limit` rows and sets the next
cursor to the last returned timestamp. Writes use second-resolution `datetime('now')`.

The original query was reproduced against 1,000 same-second records: page one
returned 500 and page two returned zero. Operator-run HTTP validation reproduced
500 distinct records out of 1,000 stored games.

### Separate pagination correction

`changed_since` now orders by `(updated_at, id)` and returns an opaque `games-v1:`
cursor containing both values. Subsequent pages select lexicographically later
pairs. The API returns that cursor unchanged. Limits outside 1–5000 are rejected.
Timestamp-only checkpoints remain accepted for compatibility.

The v1.5.3 extension stores `LastPullCursor` as a string, URL-encodes it for requests
and does not parse it as a date. Its separate push cursor is unchanged. No extension
rebuild, migration or conflict-resolution change is required for this correction.
Rust tests cover equal timestamps across page sizes, uniqueness, exhaustion,
legacy cursors, later updates and invalid inputs. The offline Python check runs
the corrected SQL against 1,000 records. An operator-run image build passed the
Rust tests, and the fresh HTTP validation pulled all 1,000 distinct records.

An existing timestamp checkpoint that already skipped rows cannot identify those
missing rows. After validating the fix, affected disposable clients need a full
pull from the initial cursor. Do not reset production client state blindly.
Downgrading to the original backend cannot interpret new opaque pull cursors;
restore the matching client checkpoint/state or use a controlled full resync.

This corrects pagination over a stable dataset. It does not provide snapshot
isolation or a monotonic change sequence: writes occurring within the same second
behind an already-consumed cursor can still be missed, as can changes with older
stored timestamps. Those concurrency semantics need a separate design and tests.
Do not claim complete incremental-sync correctness from the initial-import test.

## Dashboard and artwork

`static/app.js` requests 50-row pages with server-side `q` search across game names,
not merely the loaded rows. Source filtering and infinite scrolling exist. Search
is not a full-text search of descriptions/categories. The mobile CSS has an 800px
breakpoint and compact navigation; table overflow/usability still needs a real phone.

The current library table renders name, source, playtime, last activity and completion
status. It has no cover column or game-detail navigation. The JSON detail endpoint
and artwork endpoints exist, but the UI does not display those resources. Artwork
sync to the second Windows client is still useful and separately tested.
Axum's default Bytes body limit may reject images above 2 MiB before the handler's
documented 10 MiB check; large covers/backgrounds need validation.
