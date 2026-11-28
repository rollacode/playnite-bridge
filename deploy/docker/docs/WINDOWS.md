# Windows client setup

Physical-device testing is still pending. First validate the disposable backend
and private connectivity. The initial production import should be led by the
desktop, with small verified batches before the full catalogue.

## Install and register

1. Install stable [Playnite 10.65](https://github.com/JosefNemec/Playnite/releases/tag/10.65)
   on each Windows device (release checked 28 November 2026). Use desktop mode
   for configuration on the secondary client too.
2. Install [Playnite Bridge v1.5.3](https://github.com/rollacode/playnite-bridge/releases/tag/v1.5.3)
   using its `PlayniteBridge_v1.5.3.pext` asset, then restart Playnite. The manifest
   requires API 6.15.0. Do not install the Windows sync-backend executable: the
   Linux container is the shared backend.
3. In Playnite's add-on settings, open Playnite Bridge's sync settings. Use the
   **Or URL** field with the explicit private URL from NETWORKING.md. Discovery
   is not required and may report an unusable container address.
4. Connect and approve the pending machine in the backend dashboard, or use the
   backend's PSR registration code. Register desktop and secondary client separately and
   verify their machine names. Approval starts sync, so begin with test entries.
5. Enable automatic sync, sync on changes and image sync as appropriate in the
   extension settings. Confirm periodic sync is enabled too (default interval
   is five minutes). Test a manual sync before relying on background updates.

The released extension's SHA-256 reported by GitHub is:

```text
27733103da7885eb8400dfdbe075108ba9e9b7a6beef83f197ccf5bb27658cd4
```

Use PowerShell `Get-FileHash .\PlayniteBridge_v1.5.3.pext -Algorithm SHA256`
after downloading. Registration is an application workflow, not a secure
dashboard login: restrict network access first. Keep each machine's plugin
state and credentials private; never copy `sync_state.json` between devices.

Bridge also exposes a separate local control API on port 19821 with powerful
operations including code execution. Leave it bound to localhost with its token
authentication enabled. Outbound sync to port 19822 does not require exposing
the Windows API to LAN or tailnet peers.

## Initial import and matching

On the desktop, configure the applicable Playnite library integrations for Steam,
Epic, GOG, Ubisoft Connect, EA, Amazon Games, Battle.net and Xbox/Microsoft.
Use the Playnite add-on catalogue and each integration's current instructions;
authenticate locally, never through the backend. Start with one store and a few
representative games, then verify the complete round trip before larger imports.

| Situation | Expected identity treatment from source inspection |
|---|---|
| Same store entitlement on both PCs | Backend matches lowercased source plus store game ID; client matching also depends on source spelling |
| Same title bought on two stores | Separate records; titles are not identity keys |
| Different editions | Separate when the store supplies different IDs; Bridge does not reconcile editions |
| DLC/supplementary content | Depends on what the store integration imports and its IDs; no semantic DLC deduplication |
| Manual game without source or game ID | Skipped by upstream sync |

On the secondary client, install the needed store integrations and test the same entitlement
first. Backend-created Playnite entries do not reconstruct the store plugin ID,
installation actions or launch actions. Verify that a synced game can actually
be installed/launched using the secondary client's integration before importing the entire
catalogue there. Do not assume a matching title alone prevents duplicates.

Use the desktop as the primary metadata editor initially. Keep Windows clocks
synchronised. Once the small round trip passes, import in batches and compare
canonical identity counts on the server and both devices. A large import is
currently blocked by the demonstrated pagination risk; a successful upload or
dashboard count does not prove the secondary client received every record.

## What to verify before regular use

Run the A–J checklist in VALIDATION.md. In particular:

- Change completion status in each direction; v1.5.3 includes a timestamp fix,
  but that is not evidence that your physical-device test has passed.
- Add and remove a category. The current extension unions collections and does
  not reliably propagate removals; do not use sync for a bulk cleanup.
- Delete only a disposable game. Deleted entries may reappear. There is no
  verified safe deletion workaround supplied here.
- Compare installation status separately on desktop and secondary client. Installed game
  files and game saves are outside this setup's scope.
- Modify artwork and confirm it downloads on the second client. The shipped
  dashboard does not display artwork.
- Test offline and simultaneous edits. Scalar timestamp ordering, maximum
  playtime/play count and collection union are different merge behaviours.

Keep server backups and local Playnite backups before substantial edits. If
unexpected changes appear, pause sync on both clients and investigate a copy;
avoid repeated full resyncs or deleting client state as an attempted repair.
