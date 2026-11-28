#!/usr/bin/env python3
"""Offline characterization using the actual pinned migration/query source.

This is not a substitute for Rust, HTTP or Windows integration tests.
"""
import importlib.util
import re
import sqlite3
import tempfile
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT.parents[1] / "sync-backend"
spec = importlib.util.spec_from_file_location("backup", ROOT / "scripts/backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


def main():
    with tempfile.TemporaryDirectory(prefix="playnite-source-test-") as tmp:
        tmp = Path(tmp)
        data = tmp / "data"
        data.mkdir()
        db = sqlite3.connect(data / "playnite-sync.db")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        for migration in sorted((UPSTREAM / "migrations").glob("*.sql")):
            db.executescript(migration.read_text())
        db.execute("CREATE TABLE _config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("INSERT INTO _config VALUES ('admin_key', 'synthetic-admin')")
        db.execute("INSERT INTO _config VALUES ('registration_code', 'synthetic-code')")
        db.execute("INSERT INTO clients (id,name,api_key) VALUES ('test-client','Test','synthetic-token')")
        db.execute("INSERT INTO sync_cursors (client_id,entity_type,last_sync_at) VALUES ('test-client','games','2026-11-28 12:00:00')")
        db.executemany(
            "INSERT INTO games (id,name,source,game_id,canonical_key,updated_at) VALUES (?,?,?,?,?,?)",
            [(str(i), f"Test {i:04}", "TestStore", str(i), f"teststore:{i}", "2026-11-28 12:00:00")
             for i in range(1000)],
        )
        db.commit()
        source = (UPSTREAM / "src/db/games.rs").read_text().split("pub fn changed_since(", 1)[1]
        query = re.search(r'conn\.prepare\(\s*"([^"]+)"', source).group(1)
        ids = set()
        timestamp, after_id = "1970-01-01T00:00:00Z", None
        sizes = []
        while True:
            result = db.execute(query, {"1": timestamp, "2": after_id, "3": 501})
            columns = [d[0] for d in result.description]
            rows = result.fetchall()
            page = rows[:500]
            sizes.append(len(page))
            for row in page:
                game_id = row[columns.index("id")]
                assert game_id not in ids
                ids.add(game_id)
            if page:
                timestamp = page[-1][columns.index("updated_at")]
                after_id = page[-1][columns.index("id")]
            if len(rows) <= 500:
                break
        assert len(ids) == 1000 and sizes == [500, 500]
        assert not db.execute(query, {"1": timestamp, "2": after_id, "3": 501}).fetchall()
        print("PASS: patched query returns all 1000 same-second records in two distinct 500-row pages")
        search = db.execute("SELECT COUNT(*) FROM games WHERE name LIKE ?", ("%0999%",)).fetchone()[0]
        assert search == 1
        print("PASS: migrations and database-wide name search on 1000 synthetic rows")
        # A stopped-service snapshot must include WAL, not only the main DB.
        snapshot = tmp / "snapshot"
        import shutil
        shutil.copytree(data, snapshot)
        db.close()
        artwork = snapshot / "images/ab/abcdef1234567890.bin"
        artwork.parent.mkdir(parents=True)
        artwork.write_bytes(b"test-artwork")
        archive = tmp / "backup.tar.gz"
        backup.make_archive(snapshot, archive, {"UPSTREAM_VERSION": b"test\n"})
        restore = tmp / "restored"
        restore.mkdir()
        backup.unpack(archive, restore)
        con = sqlite3.connect(restore / "data/playnite-sync.db")
        assert con.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 1000
        assert con.execute("SELECT api_key FROM clients").fetchone()[0] == "synthetic-token"
        assert con.execute("SELECT COUNT(*) FROM _config").fetchone()[0] == 2
        assert con.execute("SELECT last_sync_at FROM sync_cursors").fetchone()[0] == "2026-11-28 12:00:00"
        con.close()
        assert (restore / "data/images/ab/abcdef1234567890.bin").read_bytes() == b"test-artwork"
        print("PASS: archive/checksum/restore with 1000 WAL-backed rows, artwork, registration and cursor state")
        for name, link in [("../escape", False), ("data/link", True)]:
            unsafe = tmp / ("link.tar.gz" if link else "traversal.tar.gz")
            with tarfile.open(unsafe, "w:gz") as tar:
                member = tarfile.TarInfo(name)
                if link:
                    member.type = tarfile.SYMTYPE
                    member.linkname = "../../escape"
                tar.addfile(member)
            Path(str(unsafe) + ".sha256").write_text(backup.digest(unsafe))
            try:
                backup.unpack(unsafe, tmp / "unsafe")
            except ValueError:
                pass
            else:
                raise AssertionError("Unsafe archive accepted")
        assert not (tmp / "escape").exists()
        print("PASS: traversal and symlink archives rejected even with matching checksums")
        with archive.open("ab") as f:
            f.write(b"tampered")
        try:
            backup.unpack(archive, tmp / "tampered")
        except ValueError as e:
            assert "checksum" in str(e).lower()
            print("PASS: tampered backup rejected")
        else:
            raise AssertionError("Tampered archive accepted")


if __name__ == "__main__":
    main()
