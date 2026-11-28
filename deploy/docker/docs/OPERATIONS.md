# Operations

Run these commands from `deploy/docker`. The default persistent data directory
is `./data`.

## Backup

Create a verified archive before updates or substantial metadata changes:

```bash
sudo python3 scripts/backup.py backup /var/backups/playnite-bridge
```

The archive and its `.sha256` sidecar belong together. They contain database and
client data, so keep them private and test restoration periodically.

Verify an archive:

```bash
sudo python3 scripts/backup.py verify /var/backups/playnite-bridge/ARCHIVE.tar.gz
```

## Restore

Restore into a new directory; the command never overwrites the active data
folder:

```bash
sudo python3 scripts/backup.py restore \
  /var/backups/playnite-bridge/ARCHIVE.tar.gz \
  /var/lib/playnite-bridge-restore
```

To make the restored data active, stop the service, retain the existing data
folder, then move the restored `data` folder into this deployment directory:

```bash
sudo docker compose stop --timeout 60 playnite-bridge
mv data "data.pre-restore-$(date +%Y%m%dT%H%M%S)"
sudo mv /var/lib/playnite-bridge-restore/data ./data
sudo chown -R 10001:10001 data
sudo chmod 700 data
sudo docker compose up -d --wait
```

Confirm the expected clients, games, and artwork before deleting the preserved
pre-restore directory.

## Update

1. Run the disposable validation before replacing a working image.
2. Create a verified backup.
3. Rebuild, start the service, and check its health:

```bash
docker compose build
docker compose up -d --wait
curl --fail http://127.0.0.1:19822/api/dashboard/overview
```

Keep the previous image and the verified backup until the updated service and
clients have been checked.
