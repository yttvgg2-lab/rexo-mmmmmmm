# Mobicus phone feature audit — baseline and implementation order

This audit is based on the current `mio-ios-redesign` source branch. It distinguishes existing server-backed features from missing product work. It is not a claim that every UI path has been browser-tested.

## Compatibility rules

- Keep the existing administrator-only authentication and origin checks on every new API.
- Keep SQLite and existing conversation/message IDs as the source of truth.
- Add tables/columns with idempotent migrations only. Older databases must continue to work when optional feature tables are empty or absent; migration code creates missing tables and uses guarded column checks.
- Never store provider credentials in browser storage, theme packages, exports, or character profiles. API secrets remain server-side.
- Model output may request a typed UI directive, but parsing/rendering must be allow-listed. A directive must never directly execute JavaScript, MCP, shell commands, device actions, or arbitrary URLs.
- Third-party repositories are functional references, not source-code donors. Review each project's license and restrictions before any reuse of code or assets.

## Existing capabilities found in source

| Area | Existing implementation | Remaining gap |
|---|---|---|
| Roles | `roles` table and role editor/save/assign APIs; now includes additive avatar URL, bio, persona, opening, core setting, character long-term memory and per-role context turns | Player masks, dedicated contacts/inbox surface, per-role API profile, background, voice/sticker configuration |
| Conversations | Separate conversations, active conversation, rename/delete, role assignment | Contact-centric inbox and per-contact chat settings |
| Messages | Text, uploads/attachments, quote/reply metadata, edit, soft-delete/archive, context start, branch, streaming | Recall semantics, forward, translate, richer action history, group attachment/actions, unified parser |
| Group chat | `mobicus_groups`, members, messages; AI role rotation and @mention selection | User/contact participants, media, group-specific role controls and message operations |
| Memory | Long-term memory entries/tags, search, Memory Center, documents/cards/investigations, diary entries | Per-character memory scoping and richer user-state/persona card controls |
| Worldbook | `lore_entries`, keyword/recursive/constant prompt injection | Versioned presets and explicit style-rule management |
| Time and focus | Clock items (alarm/timer/stopwatch), focus sessions and observations | Calendar/anniversary integration and reliable background alarm delivery |
| Notifications | Web Push subscription endpoints and follow-up reminders | End-to-end browser/device validation and configurable event categories |
| Device/tool access | MCP server management, one-time approval overlay, HTTPS/mic/voice diagnostics; initial iPhone capability card and fail-closed web/native bridge adapter added | AI-to-device approval queue, signed iOS shell, AlarmKit/CoreBluetooth/media bridge, native permission revocation UI |
| Settings/theme | Provider profiles, Gateway failover, MCP config, existing layout editor; MiniMax Speech 2.8 HD/Turbo settings added with server-side key storage | Full phone theme studio, widgets, theme import/export |
| Backup | Server-side SQLite database and uploads | Versioned user-triggered export/import, preflight validation, restore safeguards |

## Delivery sequence

### A. Contact and character profile foundation
**In progress on the development branch.** Implemented additively: avatar URL, bio, core setting, character long-term memory and configurable 2–30 context turns. Existing role IDs and old databases are preserved; migration uses guarded column checks.
1. Extend role profiles additively: avatar reference, short bio, background/theme reference, context window, optional API profile ID, voice settings JSON, sticker-library reference, core setting and long-term memory reference.
2. Add a contacts view over roles without duplicating role records.
3. Add player identity/mask profiles as a separate user-owned table; selecting a mask changes prompt context, not account authentication.
4. Add role-specific chat settings to conversations only where needed; existing conversations default to current global behaviour.

### B. Message model and operations
1. Add typed message metadata and operation audit records, retaining existing message IDs.
2. Implement recall as a reversible/soft state with a clear time/permission policy; keep delete as archive where it is today.
3. Implement forwarding by creating a new message that references the source, never moving or deleting the original.
4. Implement translation as an explicit action and store the translation as derived metadata, not as a destructive overwrite.
5. Reuse the current quote/reply path and improve its UI rather than replacing it.

### C. Safe multimedia directives
- Parse only the documented forms `[語音:文本]` and `[表情:表情名]` with length limits and allow-listed sticker IDs.
- Render directives as structured message segments. TTS provider calls happen server-side through a configured adapter; the model cannot choose arbitrary endpoints or credentials.
- Image understanding uses the existing upload path and configured vision-capable model. Keep upload size/type validation.
- Add per-role voice and sticker settings only after the profile schema exists.

### D. Memory, worldbook, presets
- Add per-role scope to memory retrieval while preserving global memories.
- Add versioned presets and style rules with explicit enable/priority controls.
- Inject current time, role core setting, user identity mask, user state, selected worldbook entries, memory results, and recent conversation context in a deterministic prompt builder.
- Context-window settings must be bounded server-side and must not silently discard stored messages.

### E. Phone shell and optional capabilities
- Add WeChat-like and SMS-like presentation modes as client presentation settings over the same conversation data.
- Add theme studio, widgets, local audio playback, sticker URL import with URL/type/size validation, diary, anniversaries, reading and ledger surfaces.
- Web Push remains the background-notification path for supported browsers. Geolocation, vibration, microphone, camera, and Web Bluetooth require feature detection and explicit user permission.
- System alarm/background execution and deeper Bluetooth/device controls require a native companion bridge; do not claim web-only parity with Android system privileges.

### F. Backup and recovery
- Export a versioned archive with a manifest, SQLite snapshot, and selected user media; exclude secrets, session tokens, VAPID private keys, and environment variables.
- Import must validate archive paths, sizes, schema version, hashes, and file types before any write.
- Restore to a staging database first, run integrity checks, then require an explicit final confirmation and create a fresh pre-restore backup.
- Missing optional tables in older backups are created empty by migrations.

## First implementation milestone after this audit

Implement contact/character profiles and per-role settings additively, after reviewing the current schema initializer and frontend role editor. Then implement the message-operation model. Do not begin destructive schema changes or deploy until migration tests pass against a copy of the existing SQLite backup.


## Additional implementation notes

- MiniMax TTS now uses the China endpoint `https://api.minimaxi.com/v1/t2a_v2`; the admin enters the API Key and Voice ID in Settings. The browser only receives generated MP3 audio, never the key.
- The iPhone web/native bridge adapter is a foundation only. The current web client can explicitly request browser geolocation and best-effort vibration; it does not yet allow AI-initiated native device operations.
- Native alarm scheduling can use Apple's AlarmKit on supported OS versions, after app-level authorization. Web Push remains useful for notifications but is not equivalent to an AlarmKit alarm.
- PiggyPhone.JJ-STAR's visible README is primarily a project notice/disclaimer and does not document implementation features. Its license file is MIT, but its README separately states no redistribution/resale/unauthorized reposting. Do not transplant packaged binaries or assets without the author's intended source/distribution permissions.


## AI phone permission controls — implemented on the redesign branch

- Added administrator-only `GET/POST /api/device-permissions` routes protected by the existing admin session and Origin checks.
- Added independent `ask`, `always`, and `never` preferences for location, haptics, microphone, notifications, audio, Bluetooth, alarms, app usage and screen state.
- All settings default to `ask`; reset returns every capability to `ask`.
- The web device adapter checks policy before location, haptics, microphone, notifications, same-origin audio playback and optional Web Bluetooth BLE discovery. `ask` prompts for each call; `never` rejects; `always` skips the Mobicus prompt for that capability.
- This is not yet AI-to-device execution. The model tool declarations, native iOS enforcement and Android MacroDroid bridge remain unimplemented.
- Existing MCP approval remains separate; device permission choices do not grant arbitrary MCP access.


## AI Gateway preference

- Primary chat provider: Google Gemini (`gemini-2.5-flash` default).
- First fallback: DeepSeek; subsequent fallback providers: OpenAI, Anthropic.
- Legacy DeepSeek-primary installations migrate to Gemini while preserving provider-specific keys and settings.
- An unconfigured Gemini key is skipped when Gateway fallback is enabled, allowing a configured DeepSeek backup to serve the request.


## Model Center status update

- Model picker includes provider readiness, primary/backup designation, configured model, and failover state.
- API keys are represented only as configured/not configured; secret values are not exposed.
- Gateway test response identifies the actual provider/model used after failover.
- Missing primary Gemini credentials no longer prevent the Gateway from attempting configured backups when failover is enabled.


## Chat reliability and AI configuration actions — latest source review

- The active Mobicus chat sender now marks the user bubble as delivered only after the server emits a terminal `done` event; failed turns are marked incomplete.
- The final assistant bubble is reconciled with the server's canonical `reply` and displays the actual `model` value returned by the Gateway, so a fallback such as `deepseek · deepseek-chat` is explicit rather than inferred from the selected primary.
- If the HTTP stream closes without either `done` or `error`, the client reloads persisted conversation history and warns the administrator rather than leaving the composer in an ambiguous sending state.
- The server chat route persists the user turn before model generation and emits `error` or `done` terminal events. The Gateway's unified chat adapter currently obtains a complete provider response before emitting the UI delta; this is completion-after-generation, not token-by-token provider streaming.
- A built-in `minimax_edit_voice` tool is present: it validates Voice ID/model/speed, requires the configured MiniMax API Key to exist, updates only Voice ID/model/speed, and is routed through the existing one-call approval flow. It cannot read or alter the API Key.
- Website source editing remains a separate privileged workflow. AI may inspect/edit code only through explicitly connected repository/file tools; writes and deployments must require a per-operation approval and must not be inferred from an ordinary chat message.
- Verification status for this chat patch: source-level checks confirm the delivery state, actual model label, error terminal handling and EOF history synchronization are present. Browser, real provider and production regression tests remain pending.


## Nutrition photo capture and calendar update

- Nutrition storage APIs already exist in `mobicus_features.py`; they are initialized through the main app and protected by the existing admin-session and same-origin POST checks. Do not duplicate these tables or endpoints.
- The nutrition summary endpoint now returns per-day aggregates for a date range in addition to range totals and configured goals.
- The meal sheet now includes a month calendar, day selection, daily calorie/protein/carbohydrate/fat totals, and comparisons against configured targets. Calendar markers indicate below-target, near-target (90–110%), or above-target calories; this is a descriptive tracking indicator, not a medical assessment.
- Daily goals now include optional carbohydrate and fat targets as well as calories and protein.
- A dedicated meal-camera shortcut is present in the chat composer. It invokes the rear-camera capture input, uploads the photo through the existing attachment flow, asks the configured multimodal chat model to estimate foods and portions, and requires user confirmation before saving.
- Nutrition estimates from photos are approximate. The model should disclose uncertainty where weight, oil, sauce, ingredients or portion size cannot be determined visually.
- Verification performed: source-level wiring checks confirmed feature DB initialization, authenticated API dispatch, daily aggregation response, calendar controls, macro comparisons, camera capture and confirmation-before-save flow. Real browser, vision-provider, database migration and iPhone camera tests remain pending.


## Daily English → Daily Planning & Personal Assistant — first integration pass

- Added additive SQLite tables for date-scoped daily tasks and daily session progress; existing conversations, roles, memories, meals and clock items are untouched.
- Added administrator-protected /api/mobicus/daily GET/POST routes through the existing Mobicus feature dispatcher. Task creation validates title, priority and timestamps. Task updates/deletion require an explicit confirmed: true flag.
- Added a Daily English & Planner home entry and sheet. Marking the English session complete opens a natural-language planning conversation in the existing chat. The prompt instructs the assistant to ask one question at a time, prioritize and break down work, propose rather than silently mutate tasks, and request confirmation.
- Added a task list with priority, optional deadline, completion/reopen, edit and delete actions. The UI asks for confirmation before every task mutation.
- Adaptive reminders: a task with a deadline gets a reminder 30 minutes before it (only if still in the future). Starting daily planning schedules an evening-review push at 20:30 local time, or 15 minutes later if that time has already passed. Both use existing Mobicus Knock events and Web Push.
- Fixed Knock's server worker to transition due pending events to delivered before attempting push delivery, so scheduled events can be delivered while the page is closed (subject to VAPID configuration, push subscription and platform support).
- Evening review opens the existing AI chat with a review prompt; it asks the assistant to summarize completed/incomplete work and propose tomorrow's priorities without silently changing tasks.
- Limitations / verification: this branch did not yet contain a full Podcast player or Daily English lesson engine. This change adds the planning hand-off and task/reminder foundation, not the missing podcast/listening/speaking curriculum. The chat hand-off currently asks the model to discuss and propose tasks; task persistence is a separate user-confirmed action in the planner UI. No production deployment, browser test, push delivery test or live-model test has been performed.


## AI Task Proposal + Serein external long-term memory — integration pass

### AI Task Proposal
- Added `mobicus_daily_task_proposals` as a separate pending-review table. AI proposal ingestion is allow-listed to title, description, priority, due time and reminder time; up to 12 proposals per response.
- The chat UI recognizes one fenced `mobicus_tasks` JSON block, converts ISO-8601 timestamps, and renders each proposal with independent Approve / Reject actions. Malformed proposal blocks are not persisted.
- `approve_proposal` requires `confirmed: true`, checks the proposal is still pending, then creates the actual task and schedules its Knock reminder in the same database operation. Reject marks only the proposal rejected. Repeated approval is rejected because the proposal is no longer pending.
- Existing manual task creation remains available and still asks for confirmation. Task edits/deletion/completion continue to require explicit confirmation.

### Serein assessment and optional bridge
- Reviewed `Yinglianchun/Serein` at the public `main` revision inspected on 2026-11-28. The repository declares MIT License and Python >=3.11; its documented one-click routes use Docker Compose or Python + Node.js 22.12+. It is a separate personal memory service, not a drop-in memory database for Mobicus.
- Serein offers Scene and Event memories, original-message evidence, mixed semantic/lexical retrieval with reranking, preference notes, Arc/narrative grouping, MCP tools, a bearer-authenticated HTTP API, and a host Hook endpoint. Its own README explicitly cautions that automatic summaries can be imperfect and should be checked against source messages.
- Added optional Mobicus connection settings at `/api/mobicus/serein-memory`. The UI stores the Serein root URL and Gateway Key; GET only returns `has_key`, never the secret. Remote endpoints must use HTTPS; plain HTTP is accepted only for localhost/loopback.
- When enabled and configured, Mobicus calls Serein `POST /api/hook/recall` before each model turn, appends returned context as untrusted reference material to the existing prompt, and sends the prior five successful-turn delivered-ID sets to Serein for cooldown. Failed recall fails open and does not stop the Mobicus chat.
- Only after a completed assistant response, Mobicus submits the user and assistant text to Serein `POST /api/ingest-raw` with stable source event IDs. System prompts, tool internals and failed/incomplete turns are not synchronized. Existing Mobicus memories remain intact and are still queried; Serein is additive.
- Serein has its own SQLite database and derived indexes. Do not merge its database with Mobicus `memory.db`. Configure Serein with its own embedding and reranker models, build its index, and keep its Gateway Key on the server. The Serein Hook response reports `injected: false`; Mobicus is responsible for inserting the returned context, which this bridge does.
- Existing Mobicus chat history is not backfilled automatically. Serein supports explicit conversation-file import and a separate `/api/ingest-raw` endpoint; a controlled historical import still needs to be planned and previewed.
- No Serein instance has been installed or deployed, and no live API key has been entered. The bridge is optional and disabled by default. Do not enable it until a Serein instance is installed, indexed and tested.

### Verification status
- Source-level checks confirmed proposal schema/actions, confirmation guard, chat proposal marker parser, and optional Serein settings/recall/ingest code are present on `mio-ios-redesign`.
- Python compile, JavaScript parse, SQLite migration, mocked HTTP integration, Serein live endpoint, browser, push and iPhone tests have not yet been run. Production remains untouched.
