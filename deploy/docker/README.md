# Playnite Bridge Docker deployment

This directory builds and runs the Playnite Bridge sync backend on a Linux Docker
host. It is an independent Compose project and does not configure a reverse
proxy, VPN, DNS, or firewall.

## Start

Run these commands from this directory:

```bash
sudo install -d -o 10001 -g 10001 -m 0700 data
docker compose build
docker compose up -d --wait
docker compose ps
curl --fail http://127.0.0.1:19822/api/dashboard/overview
```

The database and uploaded artwork persist in `./data`. The service runs as UID
and GID `10001`; if Docker cannot write the directory, make that directory owned
by `10001:10001` before starting it. `config.toml` is mounted read-only.

The default published address is `127.0.0.1:19822`. Choose and configure an
access boundary appropriate for the host before making it reachable from other
machines. The dashboard can register and remove clients, so do not expose it to
untrusted networks.

## Build and validate with disposable data

The validation project uses a separate data directory and port 29822. It creates
synthetic games, clients, and artwork; never use its data directory for a real
library.

```bash
validation_root=$(mktemp -d /var/tmp/playnite-bridge-validation.XXXXXX)
sudo install -d -o 10001 -g 10001 -m 0700 "$validation_root/data"
printf 'VALIDATION_DATA_PATH=%s/data\n' "$validation_root" > "$validation_root/compose-vars"
docker compose --env-file "$validation_root/compose-vars" \
  -f docker-compose.validation.yml up -d --build --wait
python3 tests/http_validation.py http://127.0.0.1:29822 --allow-test-data
docker compose --env-file "$validation_root/compose-vars" \
  -f docker-compose.validation.yml down
```

Run the offline checks without Docker:

```bash
python3 tests/source_checks.py
docker compose config --quiet
```

## Backup and restore

Use the supplied verified backup tool before updates or substantial library
changes. See [operations](docs/OPERATIONS.md) for backup, restore, and update
commands.

## Windows clients

See [Windows client setup](docs/WINDOWS.md).
