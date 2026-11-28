# Playnite Bridge: private Linux deployment

**Experimental: the first image reproduced a large-library pull failure
(500 of 1,000 games). Image `1.5.3-headless.2` corrected that case and returned
all 1,000 games in a fresh HTTP test. Physical-client validation remains pending.** See
[validation results](docs/VALIDATION.md) for evidence and remaining checks.

Upstream base: **v1.5.3**, commit
`707162179adc8c548316de04e73b12527cc6f639`, with focused container-support changes.

Prerequisites: a Linux Docker host, Docker Compose v2 or newer, Python 3.12 or
newer for the supplied scripts, and permission to administer Docker. Commands
use `sudo` for a rootful daemon. Rootless Docker and user-namespace remapping
require separate bind-mount ownership validation.

## Important findings before importing your library

Review these upstream limitations before choosing this deployment:

- Dashboard registration/removal actions and token retrieval are unauthenticated.
  Keep the published port on loopback until a private access boundary is tested.
- Category/tag removal and game deletion do not reliably propagate with the
  shipped Windows extension. Deleted games can reappear.
- The original timestamp-only cursor lost records when a page split more than
  500 same-second updates. The included timestamp-plus-ID correction passes the
  1,000-record HTTP test. Concurrent writes still lack snapshot isolation, so
  compare complete identity sets during large initial imports.
- The dashboard has cover and list library views when artwork has been uploaded
  by a connected Playnite client, plus filtered CSV export. It does not provide
  individual game-detail pages.

See [the investigation](docs/UPSTREAM.md) for evidence and exact limits.
Use a disposable test library first, not a large categorisation project.

## Contents

| File | Purpose |
|---|---|
| `Dockerfile` | Rust 1.94.0 / Debian Bookworm multi-stage build; locked dependencies; upstream tests |
| `docker-compose.yml` | Production template: private bridge, loopback port, persistent bind mount |
| `docker-compose.validation.yml` | Separate disposable test project on port 29822 |
| `config.toml` | Verified upstream TOML settings; SQLite and artwork under `/data` |
| `.env.example` | Compose paths, image references and published port |
| `../../sync-backend/` | Optional GUI dependencies, graceful headless shutdown, avoid logging secrets |
| `Dockerfile.dockerignore` | Restricts build context to backend source, license and version record |
| `scripts/backup.py` | Stop/copy/restart backup; verified archive; restore into a new directory |
| `tests/` | Offline source/backup checks and owner-run HTTP validation |
| `docs/OPERATIONS.md` | Install, start, backup, restore, update, rollback, troubleshooting |
| `docs/NETWORKING.md` | Reuse existing Tailscale safely; no public proxy or second VPN |
| `docs/WINDOWS.md` | Windows client installation/import/connection guide |
| `docs/VALIDATION.md` | Automated evidence, manual A–J checklist and acceptance status |

## Next step: isolated build and test (owner runs)

Run in a terminal on the Docker host. These commands create only a new test directory
and the `playnite-bridge-validation` Docker project. They do not update other stacks.
The build downloads Rust crates and base images, uses two compiler jobs and may
take several minutes. Replace `/path/to/playnite-bridge` with your repository
checkout. Check port 29822 is free before starting.

```bash
cd /path/to/playnite-bridge/deploy/docker
ss -ltn 'sport = :29822'
```

If there is no listener, continue:

```bash
validation_root=$(mktemp -d /var/tmp/playnite-bridge-validation.XXXXXX)
sudo install -d -o 10001 -g 10001 -m 0700 "$validation_root/data"
printf 'VALIDATION_DATA_PATH=%s/data\n' "$validation_root" > "$validation_root/test.env"
printf 'Test directory: %s\n' "$validation_root"

sudo docker compose --env-file "$validation_root/test.env" \
  -f docker-compose.validation.yml build
```

**Stop if the build fails.** Inspect build errors locally; redact tokens and private configuration before sharing.
Only after a successful build:

```bash
sudo docker compose --env-file "$validation_root/test.env" \
  -f docker-compose.validation.yml up -d --wait --wait-timeout 120

python3 tests/http_validation.py http://127.0.0.1:29822 --allow-test-data
```

The HTTP test refuses a backend with existing games or clients. It leaves 1,000
synthetic games, artwork and two synthetic registrations for recovery testing.
`complete_pull: false` is a significant upstream failure, not a reason to ignore
the test. No real storefront credentials are needed.

After recording results, stop only this test project:

```bash
sudo docker compose --env-file "$validation_root/test.env" \
  -f docker-compose.validation.yml down
```

The test directory remains for inspection. Do not copy its database to production.
If you lose the terminal variable, use the printed directory path for `test.env`.
The production installation is a separate, owner-controlled step in
[OPERATIONS.md](docs/OPERATIONS.md).

## Restore rehearsal

Restore into a new directory and run it as a separate Compose project and loopback
port. This confirms a backup can become a running service without changing the
active validation instance. See OPERATIONS.md for the exact owner-run procedure.

## Local checks already available without Docker

```bash
cd /path/to/playnite-bridge/deploy/docker
python3 tests/source_checks.py
docker compose --env-file .env.example config --quiet
```

The source checks exercise the corrected SQL pagination and backup recovery.
They do not compile Rust or establish Windows sync correctness. The image build
runs the Rust regression tests; repeat the HTTP test with an empty data directory.

## Reproducibility

The upstream base is recorded in `UPSTREAM_VERSION`; record the tested fork commit
as well before deployment. Cargo uses the unchanged upstream
lockfile with `--locked`; Rust is pinned to 1.94.0. The Docker base tags and Debian
package repositories can change: this is not a byte-for-byte reproducible image.
After a successful build, record/pin base image digests in `.env`, save the tested
image and archive this entire deployment bundle as described in OPERATIONS.md.
There is no automatic tracking of upstream `main` or automatic container updater.
