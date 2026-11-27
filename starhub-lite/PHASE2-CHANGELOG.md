# StarHub Lite — Phase 2 change log

## Scope
Hybrid direction: retain the existing StarHub Lite companion features and add the product surfaces shown in the supplied reference video.

## Implemented

### Archive
- Added a read-only `GET /api/archive` endpoint.
- Lists uploaded image, video and audio files from the existing `uploads/` directory.
- Lists existing active long-term memory summaries from the existing SQLite database.
- Added an Archive sheet with media tiles and memory cards.
- No upload files are moved, renamed or deleted.

### Training Slip
- Added a read-only `GET /api/focus/history` endpoint.
- Reads existing `focus_sessions` and `focus_observations` tables.
- Displays task, start/end time, duration, observation count and most common observed state.
- No database migration or new table is required.

### Device Hub
- Added a Device Hub surface that reads existing `/api/health`, `/api/voice/info` and `/api/mcp` endpoints.
- Shows server status, HTTPS/voice secure-context status and configured MCP servers.
- Provides shortcuts to the existing MCP management UI and an explicit MCP connection test.
- Does not execute tools automatically.

### Home
- Added feature cards for Archive, Training Slip, Device Hub and Moments.
- Kept the original app grid and all existing navigation destinations.

## Compatibility and data safety
- No SQLite schema changes.
- Existing tables and records are retained.
- Existing API routes and the original self-test coverage remain intact.
- Archive and Training Slip endpoints are read-only. Archive reads media metadata from `uploads/` and memory summaries from the existing database.

## Validation
- Python compilation: passed (`app.py`, `mcp_client.py`, `selftest.py`).
- Inline JavaScript syntax checks: passed.
- Automated self-test: **81 PASS / 0 FAIL**.

## Known limitations / next work
- The Archive currently indexes uploaded image/video/audio files and long-term memory summaries; it does not yet provide calendar grouping, album editing, media deletion, or image annotations.
- Training Slip is a session summary, not a full workout/health tracker. It does not invent calories or exercise measurements.
- Device Hub reports app/MCP configuration status; it is not a general-purpose smart-home integration layer.
- No real iPhone Safari / camera / microphone test was possible in this environment. Test on the target device before relying on it.
- Authentication, session isolation and CSRF protection remain separate security work. Do not expose this prototype directly to the public Internet.
