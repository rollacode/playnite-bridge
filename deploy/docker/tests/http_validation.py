#!/usr/bin/env python3
"""OWNER RUN ONLY: writes synthetic data to an EMPTY, disposable test backend."""
import argparse
import base64
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url", help="e.g. http://127.0.0.1:29822")
    p.add_argument("--allow-test-data", action="store_true", required=True)
    args = p.parse_args()
    base = args.url.rstrip("/")

    def request(path, method="GET", payload=None, token=None, raw=False):
        headers = {}
        data = payload if isinstance(payload, bytes) else None
        if payload is not None and not isinstance(payload, bytes):
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = "Bearer " + token
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers, method=method), timeout=60) as r:
            body = r.read()
            return body if raw else (json.loads(body) if body else None)

    overview = request("/api/dashboard/overview")
    if overview["totalGames"] or overview["totalClients"]:
        raise SystemExit("Refusing: test backend must have no games AND no clients")
    started = time.monotonic()
    results = {}
    code = request("/api/config/regcode")["code"]
    clients = [request("/api/clients/register", "POST", {"name": "Validation-" + name, "registrationCode": code})
               for name in ["Primary", "Secondary"]]
    tokens = [c["api_key"] for c in clients]
    try:
        request("/api/sync/pull")
    except urllib.error.HTTPError as e:
        results["sync_requires_token"] = e.code == 401
    else:
        results["sync_requires_token"] = False
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aRZsAAAAASUVORK5CYII=")
    image_hash = hashlib.sha256(png).hexdigest()
    now = datetime.now(timezone.utc).isoformat()
    games = [{"id": str(uuid.uuid4()), "name": f"Bridge validation {i:04d}", "source": "ValidationStore",
              "gameId": str(i), "completionStatus": "Playing", "categories": ["Validation"],
              "modified": now, "isInstalled": True, "coverHash": image_hash} for i in range(1000)]
    for start in range(0, len(games), 50):
        response = request("/api/sync/push", "POST", {"entityType": "games", "items": games[start:start+50]}, tokens[0])
        assert response["accepted"] == 50, response
    results["push_1000_seconds"] = round(time.monotonic() - started, 3)
    request("/api/images/" + image_hash, "PUT", png, tokens[0])
    results["artwork_round_trip"] = request("/api/images/" + image_hash, raw=True) == png
    results["dashboard_static"] = b"Playnite" in request("/", raw=True)
    t = time.monotonic()
    catalogue = request("/api/games?q=0999&limit=50")
    results["search_entire_catalogue"] = catalogue["total"] == 1
    results["search_seconds"] = round(time.monotonic() - t, 4)
    results["stored_games"] = request("/api/dashboard/overview")["totalGames"]
    ids = set()
    cursor = "1970-01-01T00:00:00Z"
    for _ in range(10):
        response = request("/api/sync/pull?" + urllib.parse.urlencode({"since": cursor, "limit": 500}), token=tokens[1])
        ids.update(g["id"] for g in response["items"])
        if not response["hasMore"]:
            break
        if response["cursor"] == cursor:
            break
        cursor = response["cursor"]
    results["pulled_distinct_games"] = len(ids)
    results["complete_pull"] = len(ids) == 1000
    # Store entitlement dedup and installation isolation at the HTTP API boundary.
    secondary_game = dict(games[0], id=str(uuid.uuid4()), isInstalled=False)
    request("/api/sync/push", "POST", {"entityType": "games", "items": [secondary_game]}, tokens[1])
    results["same_store_dedup"] = request("/api/dashboard/overview")["totalGames"] == 1000
    primary_installed = request("/api/games?" + urllib.parse.urlencode({"installed_on": clients[0]["client_id"]}))
    secondary_installed = request("/api/games?" + urllib.parse.urlencode({"installed_on": clients[1]["client_id"]}))
    results["per_client_installation_records"] = primary_installed["total"] == 1000 and secondary_installed["total"] == 0
    # Ensure full timestamp ordering and server cursor advance between edits.
    time.sleep(1.1)
    edit = dict(secondary_game, modified=datetime.now(timezone.utc).isoformat(), completionStatus="Completed")
    request("/api/sync/push", "POST", {"entityType": "games", "items": [edit]}, tokens[1])
    request("/api/sync/push", "POST", {"entityType": "games", "items": [games[0]]}, tokens[0])
    result = request("/api/games/" + games[0]["id"])
    results["new_status_survives_stale_push"] = result["completionStatus"] == "Completed"
    # Category absence alone does not express removal.
    edit["categories"] = []
    request("/api/sync/push", "POST", {"entityType": "games", "items": [edit]}, tokens[1])
    results["known_union_retains_category"] = "Validation" in request("/api/games/" + games[0]["id"]).get("categories", [])
    print(json.dumps(results, indent=2))
    print("Synthetic data remains. Keep this isolated test database out of production.")
    if any(value is False for value in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
