#!/usr/bin/env python3
"""Owner-run, stopped-service backups. Restore only into a new directory."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_OPTIONS = []


def compose(*args):
    return subprocess.check_output(
        ["docker", "compose", *COMPOSE_OPTIONS, *args], cwd=ROOT, text=True
    ).strip()


def integrity(data):
    db = data / "playnite-sync.db"
    if not db.is_file():
        raise ValueError("Backup has no playnite-sync.db")
    con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    try:
        if con.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity_check failed")
        if con.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("SQLite foreign_key_check failed")
    finally:
        con.close()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def unpack(archive, destination):
    checksum = Path(str(archive) + ".sha256").read_text().split()[0]
    if digest(archive) != checksum:
        raise ValueError("Archive checksum mismatch")
    with tarfile.open(archive, "r:gz") as tar:
        for m in tar.getmembers():
            p = PurePosixPath(m.name)
            if p.is_absolute() or ".." in p.parts or not p.parts:
                raise ValueError("Unsafe archive path")
            if p.parts[0] not in {"data", "deployment"}:
                raise ValueError("Unexpected archive member")
            if not (m.isdir() or m.isfile()):
                raise ValueError("Links and special files are not accepted")
        # Validated above; do not restore archive ownership or permissions.
        tar.extractall(destination, filter="data")
    integrity(destination / "data")


def make_archive(snapshot, output, deployment):
    for p in snapshot.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError("Unexpected link/special file in snapshot")
    integrity(snapshot)
    with tarfile.open(output, "x:gz") as tar:
        tar.add(snapshot, arcname="data", recursive=True)
        for name, content in deployment.items():
            member = tarfile.TarInfo("deployment/" + name)
            member.mode = 0o600
            member.size = len(content)
            tar.addfile(member, io.BytesIO(content))
    os.chmod(output, 0o600)
    sidecar = Path(str(output) + ".sha256")
    sidecar.write_text(digest(output) + "  " + output.name + "\n")
    os.chmod(sidecar, 0o600)


def backup(destination):
    config = json.loads(compose("config", "--format", "json"))
    service = config["services"]["playnite-bridge"]
    mount = next(v for v in service["volumes"] if v["target"] == "/data")
    data = Path(mount["source"]).resolve()
    destination = destination.resolve()
    if destination == data or data in destination.parents:
        raise ValueError("Backup directory must be outside the data directory")
    if not data.is_dir() or data.is_symlink():
        raise ValueError("Data directory missing")
    ids = compose("ps", "--all", "--quiet", "playnite-bridge").splitlines()
    if len(ids) != 1:
        raise ValueError("Expected exactly one existing playnite-bridge container")
    container = json.loads(subprocess.check_output(["docker", "inspect", ids[0]], text=True))[0]
    actual = next(m["Source"] for m in container["Mounts"] if m["Destination"] == "/data")
    if Path(actual).resolve() != data:
        raise ValueError("Compose data path differs from existing container; refusing backup")
    running = container["State"]["Running"]
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = destination / ("playnite-bridge-" + stamp + ".tar.gz")
    deployment = {name: (ROOT / name).read_bytes() for name in
                  ["config.toml", "docker-compose.yml", "UPSTREAM_VERSION", "Dockerfile"]}
    if (ROOT / ".env").exists():
        deployment[".env"] = (ROOT / ".env").read_bytes()
    deployment["image-id.txt"] = (container["Image"] + "\n").encode()
    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=destination) as work:
        snapshot = Path(work) / "data"
        try:
            if running:
                compose("stop", "--timeout", "60", "playnite-bridge")
            current = json.loads(subprocess.check_output(["docker", "inspect", ids[0]], text=True))[0]
            if current["State"]["Running"]:
                raise ValueError("Container did not stop")
            # Preserve DB, WAL/SHM, artwork and any future application state together.
            shutil.copytree(data, snapshot, symlinks=True)
        finally:
            if running:
                compose("start", "playnite-bridge")
        make_archive(snapshot, output, deployment)
        with tempfile.TemporaryDirectory(prefix=".verify-", dir=destination) as verify:
            unpack(output, Path(verify))
    print("Verified backup:", output)
    print("Store the archive and .sha256 sidecar together, outside this server too.")


def main():
    global COMPOSE_OPTIONS
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-file", type=Path,
                        help="alternate Compose file for an isolated project")
    parser.add_argument("--env-file", type=Path,
                        help="Compose environment file used by the selected project")
    parser.add_argument("--project-name",
                        help="project name when the Compose file does not declare one")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("backup")
    b.add_argument("directory", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("archive", type=Path)
    r = sub.add_parser("restore")
    r.add_argument("archive", type=Path)
    r.add_argument("destination", type=Path, help="NEW restore directory; must not exist")
    args = parser.parse_args()
    if args.compose_file:
        COMPOSE_OPTIONS.extend(["--file", str(args.compose_file.resolve())])
    if args.env_file:
        COMPOSE_OPTIONS.extend(["--env-file", str(args.env_file.resolve())])
    if args.project_name:
        COMPOSE_OPTIONS.extend(["--project-name", args.project_name])
    if args.command == "backup":
        backup(args.directory)
    elif args.command == "verify":
        with tempfile.TemporaryDirectory(prefix="playnite-verify-") as d:
            unpack(args.archive.resolve(), Path(d))
        print("Checksum, archive paths, SQLite integrity and foreign keys: OK")
    else:
        args.destination.mkdir(parents=False, exist_ok=False, mode=0o700)
        unpack(args.archive.resolve(), args.destination.resolve())
        print("Restored and verified into:", args.destination.resolve())
        print("Service not started. Set ownership on data/ and place it in a deployment before starting Compose.")


if __name__ == "__main__":
    main()
