# Mobicus — Mio-inspired iOS UI redesign

## Safety baseline
- Production baseline for the current release candidate: `ffd12cea76b61fbfa13b0bf07053f81bb78d4929` (the deployed release commit).
- Server backup: `/opt/starhub-lite/backups/pre-mio-ios-20261128-120701`.
- The backup contains app.py, static/app.html, static/sw.js, static/manifest.webmanifest, a SQLite online backup, and Git state.
- Current production-safe redesign branch: `feature/mobicus-mio-ui-production-base`, created directly from the deployed release commit above. The earlier `feature/mobicus-mio-ui-redesign` branch was based on stale history and must not be used as a deployment source.
- Do not deploy this branch to production until full browser acceptance and an explicit rollout confirmation.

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
4. **Settings and control center (visual layer implemented):** refine provider, Gateway, MCP, diagnostics, role editor, and one-time tool approval surfaces; preserve existing save/test actions and approval semantics.
5. **Role-based phone architecture (planned):** contacts, custom avatars/profiles, player identity masks, one-to-one and group conversations, per-character API profiles, backgrounds, context limits, persona/core settings, long-term memory, and voice/sticker configuration. First inventory existing tables and endpoints; additive migrations only, with old databases treating absent optional tables as empty.
6. **Advanced chat (planned):** message quote/edit/recall/delete/forward/translate actions; character inner-thought panel; WeChat/SMS presentation modes; image and audio messages; safe directive parser for `[語音:文本]` and `[表情:表情名]`; compatible chat API adapters. Never execute model-emitted directives as arbitrary code or tools.
7. **Phone apps and personal data (planned):** diary, anniversaries, reading, ledger, local music, pet companion, configurable context windows, worldbook/presets/style rules, memory search, URL-based sticker import, widgets, and theme editor. Keep existing server-backed conversations and memories authoritative.
8. **Device and delivery capabilities (planned):** Web Push, permission-gated geolocation/vibration/audio, Web Bluetooth where supported, and a documented optional native bridge for system alarm/background/device APIs that browsers cannot expose.
9. **Backup and recovery (planned):** versioned export/import, schema compatibility checks, preflight validation, safe restore workflow, and automatic retention; never replace the live DB without explicit confirmation and a verified backup.
10. **Verification and rollout:** static syntax checks, frontend smoke tests, API health, auth boundary checks, provider/Gateway/MCP regression tests, migration/backup restore tests, then a controlled production pull.

## Reference repositories and implementation boundaries
- Aery: conversational contacts, character identity, group chat, message actions, translation, inner thoughts, call UI, and compatible chat APIs.
- Poemnarapk: device capability concepts; web implementation must remain within browser permission/security limits, with optional native bridge for privileged features.
- small-cloud: media directives, time/context awareness, persona and memory layers, dual chat presentation, sticker/voice/image message concepts.
- missy-phone-source, OpenPhone, Aru-kit: phone-shell and app interaction inspiration only; review each repository's license and restrictions before considering any source reuse.
- lovephone-studio: theme editor, widgets, offline theme packages, local media, and backup/restore concepts.
- Implement original Mobicus code against its existing backend and database. Do not transplant third-party source code or copy assets without confirming license permissions.

## Rollback
- Keep the production `main` branch unchanged during the redesign.
- If a phase fails, stop and fix it on the redesign branch. Do not run `git reset --hard`, `git clean`, delete local untracked files, or overwrite stashes.
- Production rollback uses the verified backup and an explicitly reviewed Git revert; never restore or overwrite the live SQLite database unless a data-recovery incident specifically requires it.

## Licensing
MioWatery is distributed under PolyForm Noncommercial 1.0.0. This project uses it as a reference for design direction. Any direct reuse or adaptation of Mio source code must remain within the license terms and retain the required notice/license; commercial use requires separate permission from the copyright holder.




## Current production-safe UI redesign progress (2026-11-29)

- The production-base branch contains the redesigned frontend only, plus a narrowly scoped static CSS MIME correction in `app.py`, frontend smoke tests, release notes and a code-only ZIP builder.
- Dashboard groups retain all 19 existing destinations, including Daily English, Companion, Podcast, Archive, Training Slip and Device Hub.
- The chat sidebar uses the existing `/api/roles` and `/api/conversations` contracts to present one primary chat window per character. Active branches remain visible when in use; all branches remain accessible in the full conversation index.
- The existing Mio stylesheet is consolidated in `static/mio-ios.css`; `app.html` references its bumped cache version. The CSS endpoint now returns `text/css; charset=utf-8`.
- CI has passed for the previous checkpoint. Further frontend work and real-device browser acceptance remain required before release.
- A code-only deployment ZIP builder and conditional GitHub Actions artifact upload are being prepared. The final ZIP must be built from the final tested commit and excludes databases, uploads, secrets and runtime state.

## iPhone and voice integration milestone (in progress)

- Added a MiniMax China-region Speech 2.8 HD/Turbo server adapter using `https://api.minimaxi.com/v1/t2a_v2`.
- Added administrator settings for API Key, Voice ID, model and speed. The API Key is stored server-side and never returned to the browser.
- Voice-call speech now prefers the configured MiniMax voice; browser speech fallback remains available when MiniMax has not been configured or the server TTS is unavailable.
- Added a web/native device adapter with a deliberately small web fallback for explicit location and best-effort haptics.
- Added an iPhone capability status card and location/vibration test buttons.
- Updated the HTTP Permissions-Policy to permit same-origin geolocation; location is still requested only after an explicit user action.
- Added a native bridge implementation contract. A signed Xcode iOS app target is not yet present; native AlarmKit, CoreBluetooth, local media and background capabilities are not active yet.
- PWA remains the immediate iPhone installation route. Web Push is supported for Home Screen web apps on iOS/iPadOS 16.4+ when the user opts in.


## Chat model routing preference: Gemini primary / DeepSeek backup

- The default chat provider is now Google Gemini, with `gemini-2.5-flash` as the default model.
- DeepSeek is the first Gateway fallback, followed by OpenAI and Anthropic.
- The existing DeepSeek profile and API key are preserved; they are not deleted or overwritten.
- Existing databases whose selected primary provider is still the legacy default `deepseek` are migrated to Gemini on startup. Other explicitly selected providers are preserved.
- If Gemini has no API key but Gateway failover is enabled, the router skips Gemini and can use a configured DeepSeek fallback instead of failing immediately.
- If Gemini returns a non-retryable error (for example an invalid API key or unsupported model), the current retry policy does not switch providers; retryable service/network failures do.
- Gemini and DeepSeek API credentials remain server-side.


## Model Center and Gemini-first Gateway hardening

- Gemini remains the default primary provider and `gemini-2.5-flash` the default model.
- When Gateway failover is enabled, a missing Gemini API key is now treated as a skipped primary candidate rather than aborting before backup providers are tried.
- The connection test reports the provider and model that actually returned the response, not merely the configured primary.
- The Model sheet now shows provider readiness (configured key yes/no), primary/backup role, configured model, failover state, and fallback order. API keys are never returned to the browser.
- MiniMax Speech 2.8 HD/Turbo remains a separate server-side TTS provider; its API key is stored server-side and only a configured/not-configured status is exposed.
- Static checks confirm the new API fields and UI hooks are present. Full Python runtime, provider API, browser, and device tests remain pending.


## Chat recovery and approved voice control

- Chat client now checks whether the SSE stream ends without a terminal `done` or `error` event. It displays an explicit interrupted-response notice instead of leaving the turn looking indefinitely pending; the submitted user message remains saved.
- The notice avoids automatically resubmitting the same turn, preventing duplicate assistant work.
- Added an allow-listed built-in tool `minimax_edit_voice`. When the user explicitly supplies a Voice ID and requests a voice change, the agent may propose this tool.
- The tool requires the existing per-call approval gate, validates the Voice ID/model/speed, updates only MiniMax voice settings, and never reads or changes the API key.
- The existing general MCP approval flow remains in place. Website source-code editing is not implicitly granted by chat; it must use an explicitly configured GitHub/MCP integration and its per-action approval.
- iPhone scheduled calling is not a PWA capability. A PWA can schedule reminders/notifications subject to iOS background limits; native VoIP calling requires a companion app with PushKit/CallKit and user answer, while PSTN calls require a separately configured telephony provider.
- Runtime and browser acceptance tests remain pending.
