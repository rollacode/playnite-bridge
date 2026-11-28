# Owner-run operations

Docker and production files remain under your control. Complete the isolated
build in the README first. Do not import your real library until the known sync
and access-control limitations in UPSTREAM.md have been reviewed.

## Install after validation

The paths below are conventional Linux examples. Choose paths appropriate for
your host and update both `.env` and the commands consistently. No particular
stack-directory layout or existing backup service is required.

Use a new deployment directory; never copy over an existing stack. The example
data path `/var/lib/playnite-bridge` is a proposed location, not a claim
that it already exists. Keep the repository checkout and its build context
together. Run Compose from its deployment directory throughout this guide.

Copy `.env.example` to `.env`, then restrict it and edit the data path:

```bash
cp .env.example .env
chmod 600 .env
nano .env
sudo install -d -o 10001 -g 10001 -m 0700 /var/lib/playnite-bridge
chmod 644 config.toml
sudo docker compose config --quiet
sudo docker compose build
```

Stop on any error. Confirm the selected data directory is empty for a new
installation. Do not apply ownership changes to existing unrelated directories.
The configuration file has no secrets and must be readable by container UID
10001. The database contains credentials and must remain private. Retain the
loopback binding until the access tests in NETWORKING.md pass.

```bash
sudo docker compose up -d --wait --wait-timeout 120
sudo docker compose ps
curl --fail http://127.0.0.1:19822/api/dashboard/overview
```

Inspect service logs locally if unhealthy: `sudo docker compose logs --tail 100
playnite-bridge`. Redact credentials and private library content before sharing.
An unhealthy state alone does not trigger Docker's restart policy. The process
must exit for `unless-stopped` to restart it.

## Backup before substantial metadata work

Requires Python 3.12 or newer. Run from the deployment directory:

```bash
sudo flock -n /run/lock/playnite-bridge-backup.lock python3 scripts/backup.py backup /var/backups/playnite-bridge
```

The script checks the actual container's data mount against Compose, stops only
this service if running, copies the complete data directory, and restarts it.
It then archives the frozen copy, checks SQLite integrity and foreign keys,
and extracts a verification copy. Database, WAL/SHM, artwork, registrations and
configuration are preserved together. Downtime lasts for the directory copy;
leave enough free space for the snapshot, compressed archive and verification
copy. Do not run other maintenance or updates concurrently.

The printed archive and its `.sha256` sidecar belong together. Archives contain
client credentials and any `.env` settings. Keep permissions restricted, encrypt
off-host copies, and do not commit them. The checksum detects corruption, not
malicious replacement by someone able to replace both files.

Verify a specific archive (replace the filename):

```bash
sudo python3 scripts/backup.py verify /var/backups/playnite-bridge/ARCHIVE.tar.gz
```

For scheduling, use root's crontab with absolute paths to `python3`, `flock` and
the deployed script. For example, after substituting the real script path:

```cron
15 3 * * * /usr/bin/flock -n /run/lock/playnite-bridge-backup.lock /usr/bin/python3 /ABSOLUTE/DEPLOYMENT/scripts/backup.py backup /var/backups/playnite-bridge >> /var/log/playnite-bridge-backup.log 2>&1
```

Check the first scheduled result and log, including service recovery. Suggested
retention: seven daily, four weekly and three monthly verified copies, plus the
last backup before each upgrade. Retention deletion is deliberately not automated
here. Test restoration periodically; merely having archives is insufficient.

To test the live backup logic against an isolated Compose project, pass its file
and environment explicitly. This prevents the script from selecting a production
container by accident:

```bash
sudo python3 scripts/backup.py \
  --compose-file docker-compose.validation.yml \
  --env-file /path/to/validation/test.env \
  backup /path/to/validation/backups
```

## Restore without overwriting the current database

```bash
sudo python3 scripts/backup.py restore /var/backups/playnite-bridge/ARCHIVE.tar.gz /var/lib/playnite-bridge-restore-TEST
```

The destination must not exist. The script rejects unsafe paths/links, verifies
the checksum and SQLite, and leaves `data/` and `deployment/` beneath it. It does
not start a service or overwrite current data. A failed restore may leave a
partial new directory; inspect it and choose a new destination for retry.

Stop the production service before switching its data path:

```bash
sudo docker compose stop --timeout 60 playnite-bridge
sudo chown -R 10001:10001 /var/lib/playnite-bridge-restore-TEST/data
sudo chmod 700 /var/lib/playnite-bridge-restore-TEST/data
nano .env
```

Set `PLAYNITE_DATA_PATH` to the restored `data/` directory. Review the archived
configuration and image identity privately; use the matching application image
and schema version. Do not blindly run archived deployment files. Start with
`sudo docker compose up -d --wait --wait-timeout 120`. Verify game counts,
artwork, registrations, existing client reconnection and a new test edit.
Keep the original directory until recovery is proven. For a rehearsal, use an
isolated Compose project and a different loopback port, without real clients.

For an isolated validation restore, first restore the archive to `RESTORE_ROOT`,
then create an environment file outside the repository with the restored data
path and an unused port such as 39822. The restored data needs container UID 10001
ownership before starting it:

```bash
sudo chown -R 10001:10001 /path/to/RESTORE_ROOT/data
printf 'VALIDATION_DATA_PATH=%s/data\nVALIDATION_PORT=39822\n' \
  /path/to/RESTORE_ROOT > /path/to/RESTORE_ROOT/restore.env
sudo docker compose --project-name playnite-bridge-restore \
  --env-file /path/to/RESTORE_ROOT/restore.env \
  -f docker-compose.validation.yml up -d --wait --wait-timeout 120
curl --fail http://127.0.0.1:39822/api/dashboard/overview
```

Stop this restore rehearsal with the same `--project-name`, `--env-file` and
Compose file followed by `down`. It has its own network and no Docker volume.

## Update and rollback

1. Select an explicit upstream tag/commit and review its schema and sync changes.
   Prepare changes on a branch of your fork. Keep container-support changes
   separate from sync behaviour fixes. Preserve Cargo.lock.
2. Build and validate a distinctly tagged image with disposable data first.
   Record the Git commit, image ID and test results. Do not track `main` or
   replace a working image automatically with an updater.
3. Take a verified production backup. Retain the old image locally and preferably
   export it with `docker image save` into the protected backup directory.
4. Change `PLAYNITE_IMAGE` to the tested new tag and run `docker compose up -d
   --no-build --wait --wait-timeout 120`. The bind mount retains application data.
5. Check startup, health, clients, representative metadata and artwork.

Upstream applies embedded SQL migrations at startup. There is no documented
downgrade procedure. If an upgrade fails after migrating, stop it and restore the
pre-upgrade backup into a new directory with the previous image. Simply starting
an older binary against a newer database is not a safe rollback.

Rust and crate resolution are pinned, but base-image tags and Debian packages can
change. For stronger reproducibility, record/pin the resolved image digests in
`RUST_IMAGE` and `RUNTIME_IMAGE`, preserve the tested runtime image, and record
the fork commit. No byte-for-byte reproducibility is claimed.

## Restart, reboot and troubleshooting

Test `docker compose restart`, then `docker compose up -d --force-recreate --wait`
against disposable data before production. Verify counts and artwork each time.
During an owner-chosen maintenance window, reboot the host and confirm this
service starts and clients reconnect. An explicitly stopped service stays stopped
under `unless-stopped`; start it before the reboot test.

| Symptom | Check |
|---|---|
| Permission denied | `/data` owned by UID/GID 10001; config readable; Docker user namespace remapping may require different host ownership |
| Health fails | Port bind/startup errors, configuration syntax, DB permissions; inspect service logs |
| Clients cannot connect | Use the externally reachable manual URL, not a container IP or the advertised container address |
| 401 on sync | Correct backend and this device's registration; never copy another device's token |
| Large library partly missing | Known timestamp pagination defect; compare identity counts, do not assume repeated sync fixes it |
| Category/deleted game returns | Known extension merge/deletion limitations; stop repeated bulk edits |
| Artwork rejected | Check size; Axum's default body limit may reject uploads below the handler's nominal 10 MiB limit |
| Autostart setting has no effect | Docker restart policy controls this deployment; desktop tray/autostart controls are not used |

Do not use `docker system prune`, remove volumes, reset client state, or delete
databases as a generic troubleshooting step.
