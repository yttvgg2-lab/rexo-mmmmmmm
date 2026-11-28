# Mobicus Companion Foundation

This document records the first implementation slice for the character, relationship, pending-thought, experience, and activity-log features requested for Mobicus.

## Implemented in the development branch

### Companion Studio UI
- Added a Companion app shortcut to the iOS-style home screen.
- Added a Companion Studio sheet with the selected character, persona-mask list/create form, relationship timeline/create form, pending-thought list/create form, daily-experience list, and activity-log list.
- The screen uses the existing authenticated Mobicus APIs and server-side SQLite database.
- AI can suggest up to three clearly unresolved topics in a typed `mobicus_thoughts` block. The client stores them as pending proposals; each must be explicitly approved or rejected before it becomes a saved Pending Thought.
- Persona masks can be selected independently for the current conversation; the selected mask is injected into that conversation's system prompt as the user's identity context, distinct from the AI character profile.

### Additive SQLite tables
- `mobicus_persona_masks`: named user identity/persona profiles and style rules.
- `mobicus_relationship_events`: per-character first-meeting, anniversary, shared-moment, photo-reference, and note records.
- `mobicus_pending_thoughts`: unfinished topics with optional role/conversation/message links and open/completed/cancelled states.
- `mobicus_pending_thought_proposals`: allow-listed AI suggestions that remain pending until user approval.
- `mobicus_daily_experiences`: dated experience-summary segments with optional source-message ranges.
- `mobicus_life_log`: factual backend event records, including chat wakeup, completion, and provider failure.

The tables are created with `CREATE TABLE IF NOT EXISTS`; existing roles, conversations, messages, memories, and Serein databases are not rewritten.

### API routes
All routes are dispatched after the existing administrator-session and Origin checks.

- `GET /api/mobicus/companion?date=YYYY-MM-DD&role_id=<id>`
- `POST /api/mobicus/persona-masks` — create/update; archive requires `confirmed: true`.
- `POST /api/mobicus/relationships` — add; delete requires `confirmed: true`.
- `POST /api/mobicus/pending-thoughts` — create/update/complete/cancel; AI `propose` and `approve_proposal`/`reject_proposal` actions are confirmation-gated.
- `POST /api/mobicus/daily-experiences` — add one dated segment.

The activity log is written internally by the backend; it has no public write endpoint.

## Important limitations — not yet complete

- Persona masks can be selected per conversation and are injected into that conversation's prompt. There is not yet a richer mask switcher in the chat header or an automatic persona suggestion system.
- Relationship events are stored and displayed, but anniversary scheduling and proactive character messages are not yet implemented.
- AI can propose clearly unresolved topics, but it does not autonomously update or complete existing thoughts. The current workflow requires the user to approve or reject each proposal.
- Daily experience records can be stored, but automatic conversation chunking, inexpensive-model summarization, and the 4 AM daily aggregation scheduler are not yet implemented.
- The activity log records actual chat wakeups, successful completions, and LLM failures. It does not claim the AI thinks continuously while idle. Other scheduler/tool/device events will be added only when those real backend operations exist.
- The UI does not reveal hidden chain-of-thought. A future character-facing inner-state feature must be a short, safe, user-visible status or roleplay note, not private model reasoning.
- The Companion Studio UI is not yet browser-tested on desktop or iPhone.

## Serein secret storage correction

The Serein settings POST now persists the AES-GCM ciphertext value rather than the original plaintext Gateway Key. The companion test suite verifies that the stored value has the `enc:v1:` prefix, does not contain the test key, and decrypts correctly with the configured `SESSION_SECRET`.

## Verification

From `starhub-lite`:

```bash
python -m py_compile app.py mobicus_features.py mobicus_messaging.py
python -m unittest discover -s . -p 'test_*security.py' -v
python -m unittest discover -s . -p 'test_mobicus_companion.py' -v
```

A GitHub Actions workflow was added to run these checks on pushes to `feature/mobicus-serein-hardening` and on pull requests targeting `main`. Do not treat tests as passing until a completed workflow run reports success.

## Deployment boundary

This is development-branch work only. Do not deploy, run database migrations against the production SQLite file, or change the production service until the isolated checks and a copied-database migration test pass and the administrator explicitly approves deployment.
