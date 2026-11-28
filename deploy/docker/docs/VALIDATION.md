# Validation record — 28 November 2026

## Evidence obtained without Docker access

- Verified upstream tag v1.5.3 at commit
  `707162179adc8c548316de04e73b12527cc6f639` as the source base.
- Container-support patch applies cleanly; Cargo.lock is unchanged.
- Production and disposable Compose definitions parse successfully without a daemon.
- Python backup and test scripts compile.
- Actual upstream migrations run against 1,000 synthetic SQLite records.
- The actual upstream incremental query skips 500 of 1,000 same-timestamp rows
  under its timestamp-only pagination algorithm. This is a confirmed defect
  characterization, not a passing sync acceptance test.
- Archive creation, checksum verification and restore recover a synthetic
  WAL-backed database, artwork, registration credentials and sync cursors. A
  tampered archive is rejected, as are traversal and symlink archives with valid
  checksums.

## Operator-reported container results

On 28 November 2026, an operator supplied startup logs and the output of the
disposable Compose/HTTP test. Compose reported the container healthy. Startup
logs showed all four migrations applied and the headless HTTP listener running.
These are operator-reported results, not direct access to the Docker daemon.

| Check | Result |
|---|---|
| Auth required for sync | Passed |
| 1,000 synthetic games stored | Passed; push phase 0.436 seconds |
| Artwork upload/download | Passed |
| Dashboard root HTML | Passed; full browser asset rendering not tested |
| Search across catalogue | Passed; request 0.0013 seconds |
| Complete incremental pull | **Failed: 500 distinct games received out of 1,000** |
| Same-store deduplication | Passed |
| Per-client installation records | Passed at the API boundary |
| New completion status survives stale push | Passed at the API boundary |
| Category retained after omission | Confirmed union behaviour; not successful category removal |

The pagination defect is now reproduced through HTTP as well as the source-level
SQLite test. These single-run timings are not performance guarantees. Compiler
Live stop/restart backup, host reboot, physical Windows clients, phone-browser
and remote network testing remain pending.

The corrected `1.5.3-headless.2` image was then built and tested against a fresh
empty data directory. Because the Dockerfile runs `cargo test --locked
--no-default-features` before producing the image, the successful build also
establishes that the Rust regression tests passed. The second HTTP run reported:

| Corrected-image check | Result |
|---|---|
| 1,000 synthetic games stored | Passed; push phase 0.395 seconds |
| Complete incremental pull | **Passed: 1,000 distinct games received** |
| Artwork, dashboard, search, auth and deduplication | Passed |
| Per-client installation and stale completion-status checks | Passed |
| Category retained after omission | Confirmed expected union limitation |
| Restart and forced recreation | Passed; 1,000 games and two clients persisted |
| Runtime restrictions | Passed; non-root process, read-only root filesystem, writable `/data` and `/tmp` |
| Live backup | Passed; validation service stopped/restarted and produced a verified archive |
| Isolated restore rehearsal | Passed; restored data started separately and retained 1,000 games and two clients |

The rerun validates the demonstrated stable-dataset pagination case. It does not
establish snapshot isolation for concurrent writes or physical-client behaviour.

## Owner-run server checks

Use the separate validation project in the README. Record image ID, Git commit,
build output and the HTTP test's JSON output. Do not share credentials.

- [x] Linux amd64 build succeeds, including locked Cargo tests (operator-reported).
- [x] Headless container becomes healthy (operator-reported).
- [x] Runtime UID is 10001; root filesystem read-only; only `/data` and tmpfs writable.
- [ ] Dashboard static HTML/CSS/JS loads; overview succeeds.
- [x] HTTP validation creates 1,000 synthetic records, searches a late record,
      registers two clients, checks artwork and per-device installation state.
- [x] Full incremental pull returns all 1,000 identities with the corrected image.
- [x] Restart/recreation preserves the validation data (1,000 games and two clients).
- [x] Owner-run backup stops/copies/restarts correctly and creates a verified archive.
- [x] Restore archive verification succeeds into a new directory without touching the active container.
- [x] Start the restored data as a separate Compose project and loopback port; 1,000 games and two clients persist.
- [ ] Existing clients reconnect after restoration without re-registering.
- [ ] Private route works from desktop, secondary client and phone; an unauthorised device
      cannot reach it. No public forwarding or public reverse-proxy route exists.
- [ ] Owner schedules and performs host reboot; service returns healthy.

`tests/http_validation.py` requires `--allow-test-data` and refuses a populated
backend. It is for disposable test data, not production monitoring. A nonzero
exit means a failed assertion, including incomplete pull; do not waive it merely
because the dashboard count is correct. Repeat using a fresh test directory.

## Cursor fix validation

Image `1.5.3-headless.2` contains a separate timestamp-plus-ID pagination fix.
The updated offline SQL test returns all 1,000 equal-timestamp records in two
500-row pages without duplicates. The image build completed its Rust regression
tests, and a fresh HTTP run returned all 1,000 distinct games. The original failed
run remains the baseline evidence for the defect. Concurrent-write cursor limits
documented in UPSTREAM.md remain outside this correction.

## Physical-client acceptance A–J

Use disposable entries with valid store identities where required. Record both
device values, timestamps and sync duration for each case.

| Test | Procedure and pass condition | Current status |
|---|---|---|
| A Initial sync | Import one desktop game, sync, verify same entitlement and metadata on secondary client without duplicates | Pending |
| B Completion status | Change desktop to Playing, sync; change secondary client to Completed, sync; verify both retain the final value | Pending; v1.5.3 fixes one upstream timestamp issue |
| C Categories | Add category on one device, verify both; remove it, verify absent on both after two cycles | Removal not supported reliably by current extension |
| D Offline edits | Disconnect secondary client, edit metadata, reconnect, verify agreed fields and no unrelated changes | Pending |
| E Conflicts | Disconnect both, make distinct scalar/category/playtime edits, reconnect in recorded order; compare timestamp/MAX/UNION rules | Pending; clock dependence and collection limitations |
| F Deletion | Delete disposable game, sync both twice, restart clients; verify it stays absent | Known upstream reappearance risk |
| G Artwork | Replace cover on desktop; verify identical download on secondary client and server API | Pending; dashboard artwork display is absent |
| H Installation | Install/mark installed on desktop only; verify secondary client remains uninstalled, then reverse | Pending physical test; HTTP test passed |
| I Recovery | Restart/recreate container, then owner reboot; restore backup separately; verify clients, state and artwork | Pending runtime tests |
| J Scale | Import 1,000 representative test entitlements; compare complete ID sets, timings, DB/artwork sizes and phone search latency | Synthetic HTTP pagination passed; real storefront import, clients and phone remain pending |

Also test completion-status clearing, category/tag removal, equal timestamps,
missing sources and conflicting editions explicitly before relying on them.

## Phone dashboard

- [ ] Browse and search a late record beyond the first 50 displayed rows.
- [ ] Test portrait width, scrolling, keyboard/search and client approvals.
- [ ] Repeat over existing Tailscale away from home.
- [ ] Verify access restrictions with a device outside the allowed set.

Source inspection finds responsive CSS but does not prove mobile usability. The
dashboard is a text library table with metadata columns. It has no artwork grid
or individual game-detail page. These capabilities are not provided by this deployment.

## Release decision

Containerisation can be assessed independently, but full integration is not
accepted yet. Category removal, deletion, large-library pull correctness and
dashboard capabilities remain limitations to assess before production use.
Keep any subsequent sync fixes in separate commits with regression tests.
