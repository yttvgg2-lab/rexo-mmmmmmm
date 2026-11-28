# Mobicus — Mio-inspired iOS UI redesign

## Safety baseline
- Production baseline at start: `main` (commit recorded in the operator's pre-redesign backup).
- Server backup: `/opt/starhub-lite/backups/pre-mio-ios-20261128-120701`.
- The backup contains app.py, static/app.html, static/sw.js, static/manifest.webmanifest, a SQLite online backup, and Git state.
- All redesign work is isolated on branch `mio-ios-redesign`; do not deploy it to production until each phase is reviewed and tested.

## Non-negotiable compatibility constraints
- Do not replace or migrate the Python backend, SQLite schema/data, provider configuration, AI Gateway/failover, MCP transport/approval, or administrator authentication/authorization.
- Keep existing DOM IDs, API routes, event handlers, and server-rendered data contracts unless a separately reviewed change proves necessary.
- Keep the current chat history and attachments server-backed; do not move credentials or conversations into browser localStorage.
- Preserve the one-time explicit approval flow for MCP/tool execution.

## Design direction
Use MioWatery as a visual/interaction reference only: iOS-like typography, soft neutral surfaces, rounded cards, app launcher, familiar navigation, clear message ownership, native-feeling bottom sheets, subtle motion, safe-area support, and responsive layouts. Do not transplant Mio's standalone app or its local-storage/API-key architecture.

## Phased delivery
1. **Foundation (implemented):** dedicated redesign branch, scoped stylesheet, shared visual tokens and responsive shell; no application logic or backend APIs changed.
2. **Dashboard and navigation (implemented):** refined home screen, app launcher, responsive grid, home cards, and wallpaper-aware light/dark presentation. Existing destinations and click handlers are unchanged.
3. **Chat workspace (visual layer implemented):** aligned persisted message rows and live streaming rows, distinct user/assistant bubble styling, avatars, metadata, attachment presentation, and responsive composer. Existing send/history/streaming handlers are unchanged.
4. **Settings and control center:** group provider, Gateway, MCP, account/security, notifications, and appearance settings; preserve existing save/test actions and approval semantics.
5. **Feature surfaces:** refine roles, memory, moments, archive, focus, clock, groups, and other tools in consistent iOS sheets/cards.
6. **Verification and rollout:** static syntax checks, frontend smoke tests, API health, auth boundary checks, provider/Gateway/MCP regression tests, then a controlled production pull.

## Rollback
- Keep the production `main` branch unchanged during the redesign.
- If a phase fails, stop and fix it on the redesign branch. Do not run `git reset --hard`, `git clean`, delete local untracked files, or overwrite stashes.
- Production rollback uses the verified backup and an explicitly reviewed Git revert; never restore or overwrite the live SQLite database unless a data-recovery incident specifically requires it.

## Licensing
MioWatery is distributed under PolyForm Noncommercial 1.0.0. This project uses it as a reference for design direction. Any direct reuse or adaptation of Mio source code must remain within the license terms and retain the required notice/license; commercial use requires separate permission from the copyright holder.
