# Mobicus — full frontend redesign and production package status

## User-approved scope

- Mobicus is for personal, non-commercial use.
- Redesign the complete frontend using MioWatery as the iOS visual and interaction reference.
- Preserve the production backend, SQLite data, AI Gateway, MCP/Serein integrations, administrator access and all existing product features.
- Keep one character mapped to one primary chat window; preserve access to conversation branches.
- Do not deploy a partial redesign to the live website.

## Source and release safety

- Production baseline: `ffd12cea76b61fbfa13b0bf07053f81bb78d4929`.
- Working branch: `feature/mobicus-mio-ui-production-base`.
- The earlier `feature/mobicus-mio-ui-redesign` branch was based on outdated history and is not a deployment source.
- The only backend-file change is the static asset MIME mapping in `app.py`, so the existing Mio CSS file is served as `text/css`. No API route, database schema, Gateway logic, MCP logic or administrator authorization behavior was changed.
- No production server, database, environment file, API key or user upload has been modified by this redesign work.

## Implemented

- Consolidated the iOS visual system in `static/mio-ios.css`: typography, colors, glass surfaces, cards, rounded controls, chat bubbles, sheets, forms and responsive layouts.
- Reorganized the Home Dashboard into four app groups while retaining all existing destinations.
- Added a quick-chat action and a four-item home dock; refined desktop spacing and mobile dock behavior.
- Added a time-aware dashboard greeting.
- Refined the iMessage-style conversation sidebar, role avatars, message bubbles and composer.
- The sidebar presents one primary conversation per character and surfaces the active branch when needed. Other branches remain available in the full conversation index. It uses the existing role/conversation APIs and does not change stored conversations.
- Applied the design system to Roles, World Book, Moments, Memory Center, Group Chat, Knock reminders, Nutrition, Podcast, Companion Studio, Daily English, Voice Call, Focus, Clock, MCP, Settings, Archive, Training Slip, Device Hub, diagnostics and the attachment picker.
- Updated the standalone guide, browser theme color and PWA splash colors.
- Added a closed-sheet visibility guard so hidden panels do not appear at the bottom of tall desktop viewports.
- Updated the stylesheet cache version; existing server-side state and application scripts remain in place.

## Automated validation

- Python modules compile, including the self-test and ZIP builder.
- Existing inline JavaScript syntax checks pass.
- CSS brace-balance checks pass.
- All dashboard destinations remain connected to the existing `data-go` navigation handler.
- Frontend regression checks cover the stylesheet, grouped dashboard, retained feature shortcuts, role-aware chat mapping, duplicate IDs, guide theme, PWA colors and CSS MIME response.
- GitHub Actions Playwright tests run in isolated data directories using a temporary test administrator credential. They cover desktop (1440px) and mobile (390px), the dashboard, all 16 dashboard feature sheets, Voice Call and Focus screens, the chat workspace and desktop conversation sidebar.
- Browser tests verify CSS response MIME, launcher label overflow, dock placement/backdrop, mobile horizontal overflow and JavaScript page errors. Desktop and mobile viewport screenshots are uploaded as CI artifacts.
- A generated package was also extracted into an isolated local test directory: `/api/health` returned HTTP 200 and `/mio-ios.css` returned HTTP 200 with `Content-Type: text/css; charset=utf-8`.
- Chromium automation in this assistant's local container is blocked by its administrator policy. The GitHub-hosted Playwright browser tests are the actual browser automation results; real iPhone Safari and Android-device acceptance remain outstanding.

## Production ZIP

- `build_deployment_zip.py` creates a versioned `Mobicus-Production-<commit>.zip` and SHA-256 checksum.
- The CI workflow uploads the code-only ZIP only after Python checks, application self-tests and Playwright browser tests pass.
- The archive includes the complete `starhub-lite/` application source and deployment instructions.
- It excludes SQLite databases, WAL/SHM files, uploads, environment secrets, API/session keys, certificates, private keys, virtual environments, logs, backups and CI-only browser test credentials.
- The ZIP is a source deployment package, not a database backup. It does not deploy itself.

## Remaining before live rollout

1. Complete real-device acceptance on iPhone Safari/PWA and Android.
2. Review any remaining visual differences from the MioWatery reference and polish them without replacing Mobicus's server-side architecture.
3. Generate the final versioned ZIP from the final tested commit and verify its SHA-256 and exclusions.
4. Back up the live application code and verify the current service path, environment and data directory before rollout.
5. Deploy only after the user explicitly confirms the production rollout; preserve the live database, uploads, API keys and administrator settings.

## MioWatery attribution and license

MioWatery is the visual and interaction reference under PolyForm Noncommercial 1.0.0. This Mobicus work is for the user's stated personal, non-commercial use. If any original MioWatery source code is copied or redistributed, retain its required copyright notice and license terms.

Reference:
- https://github.com/water649/MioWatery
- https://github.com/water649/MioWatery/blob/main/LICENSE
