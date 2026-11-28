# Mobicus — Mio UI redesign and production deployment package

## User-approved scope

- Mobicus is for personal, non-commercial use.
- Redesign the complete frontend using the MioWatery iOS-style UI as the visual and interaction reference.
- Preserve the production backend, SQLite data, AI Gateway, MCP/Serein integrations, administrator access, and all existing product features.
- Keep one character mapped to one chat window.
- Do not deploy a partial redesign to the live website.

## Source and release safety

- Production baseline: `ffd12cea76b61fbfa13b0bf07053f81bb78d4929`.
- Working branch: `feature/mobicus-mio-ui-production-base`.
- The earlier branch `feature/mobicus-mio-ui-redesign` was based on an outdated main history (205 commits behind the production baseline) and is not a deployment source.
- The production-base branch was created directly from the deployed release. Its current change scope is only `starhub-lite/static/app.html`.
- No production server, database, environment file, API key, or user upload has been modified by this redesign work.

## Implemented in the production-base branch so far

- Added a Mio-inspired iOS visual foundation for the dashboard, chat, navigation, sheets, forms, role cards, Memory Center, MCP and settings.
- Reorganized the Home Dashboard into groups while preserving all current `data-go` destinations, including Daily English, Companion, Podcast, Archive, Training Slip and Device Hub.
- Added a quick-return-to-chat action and a four-item home dock.
- Added a time-aware dashboard greeting.
- Refined iMessage-style chat bubbles, conversation sidebar and message composer.
- Made the sidebar role-aware: one primary chat window per character, with the active branch shown when needed; other branches remain available in the full conversation index. This uses the existing role/conversation API and does not change the database.
- Consolidated the redesign into the existing `static/mio-ios.css` stylesheet and bumped its cache version.
- Corrected the static-file MIME mapping so `.css` assets are served as `text/css`.
- Applied a consistent visual treatment to Podcast playback/episode cards, Companion Studio, Daily English & Planner, Serein settings, Archive, Training Slip and Device Hub.
- Updated the standalone user guide to use the same visual language.
- Refined the immersive voice-call and Focus screens.
- Added a closed-sheet visibility guard so hidden panels do not peek into tall desktop viewports.
- Applied the iOS visual system to Group Chat, Knock reminders, Nutrition, Moments, conversation search/index, attachment picker and diagnostics.
- Updated the browser theme-color and PWA splash colors to the new iOS blue/soft-neutral palette.
- Refined role selection, Memory Center tabs, MCP cards, settings forms and menu rows.
- Kept existing inline application scripts unchanged except for the dashboard greeting.
- Kept the existing IDs and navigation destinations; the new dashboard controls use the existing `data-go` click handler.

## Static checks already performed

- Both inline JavaScript blocks compile with JavaScript syntax checking.
- All nine style blocks have balanced CSS braces.
- All 19 dashboard destinations are still handled by the existing navigation handler, including newly retained production-only features.
- The sidebar role directory is read from the existing `GET /api/roles` endpoint; role chat selection continues to use the existing conversation IDs.
- The production-only external device script reference remains present.
- JavaScript comparison against the production baseline confirms only the intended dashboard greeting and role-aware conversation-list changes were made.
- Added frontend smoke checks to `selftest.py` for the consolidated Mio stylesheet, grouped dashboard, all navigation handlers, retained feature shortcuts, role-aware chat mapping, duplicate IDs, guide theme, PWA theme colors and CSS response MIME type. The inserted Python test functions passed syntax checks.
- No duplicate HTML IDs detected.
- Every dashboard `data-go` destination is handled by the existing navigation handler.
- The production baseline comparison reports only `starhub-lite/static/app.html` modified (no backend, database, Gateway or MCP files changed).

GitHub Actions now runs Playwright on desktop (1440px) and mobile (390px), verifies the dashboard, CSS MIME, core feature sheets and chat workspace, checks for horizontal overflow and JavaScript page errors, and uploads viewport screenshots. Real iPhone Safari and Android-device acceptance remain pending.

A generated ZIP was extracted into an isolated local test directory. The app started on a temporary local port, `/api/health` returned HTTP 200, and `/mio-ios.css` returned HTTP 200 with `Content-Type: text/css; charset=utf-8`. Chromium automation in this environment was blocked by the browser's administrator policy (`ERR_BLOCKED_BY_ADMINISTRATOR`), so actual visual browser acceptance remains pending.

## Remaining work before release

1. Complete the visual and interaction pass for every existing feature surface, including Podcast, Companion, Daily English, Memory Center, Archive, Training Slip, Device Hub, MCP, settings, administrator login and mobile/desktop layouts.
2. Verify feature controls, dialogs, navigation, keyboard handling, accessibility, and responsive behavior without changing existing API contracts.
3. Run the project's full self-test on a safe test copy and compare results with the deployed baseline.
4. Perform actual browser testing on desktop and a phone; verify iOS standalone/PWA behavior where available.
5. Prepare a versioned production ZIP from the final tested commit, not from a moving branch name. The code-only ZIP builder is now in `build_deployment_zip.py`, and the CI workflow can upload the ZIP after all tests pass.
6. Include deployment and rollback instructions that back up the current application files before replacement.
7. Exclude live data and secrets from the ZIP using the builder's exclusion rules: `memory.db`, uploads, environment files, API keys, session secrets, virtual environments, runtime logs and server backups.
8. Deploy only after the release candidate passes the checks and the user explicitly confirms the production rollout.

## MioWatery attribution and license

The MioWatery project is used as a reference under its PolyForm Noncommercial 1.0.0 license. Retain the original copyright/required notice and license terms wherever source code from that project is copied or redistributed. This Mobicus redesign is for the user's stated personal, non-commercial use.

Reference:
- https://github.com/water649/MioWatery
- https://github.com/water649/MioWatery/blob/main/LICENSE
