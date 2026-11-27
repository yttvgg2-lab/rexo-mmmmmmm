# StarHub Lite — Administrator security

StarHub Lite now supports a single administrator account. The server, not the
browser, validates every protected API request.

## Required Railway variables

Set these in the Railway service's Variables panel. Do not commit real values
to GitHub and do not send them in chat.

- `APP_ENV=production`
- `ADMIN_PASSWORD`: a unique password of at least 14 characters. Prefer a
  password manager generated passphrase.
- `SESSION_SECRET`: a cryptographically random secret of at least 32
  characters. Generate one locally with:
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`

The application refuses to start in production if either secret is missing
or too short. Keep both values private. Changing SESSION_SECRET invalidates
all existing sessions. Changing ADMIN_PASSWORD changes the password used for
future logins; log out and back in after changing it.

## Session and API behaviour

- `/api/health` and `/api/auth/status` are public so the hosting platform
  can check readiness and the login screen can initialize.
- `/api/auth/login` verifies the administrator password using PBKDF2 and
  creates a random server-side session.
- Session tokens are stored in SQLite as hashes, not as raw tokens.
- The session cookie is HttpOnly and SameSite=Strict; it is Secure when the
  request is served over HTTPS.
- Protected application APIs and uploaded files require a valid session.
- Login attempts are throttled per source IP in the running process.
- State-changing requests with an Origin header must match the request Host.

## Important deployment requirements

1. Serve the app only behind Railway's HTTPS endpoint. Do not expose the
   Python HTTP port directly to the public Internet.
2. Attach a persistent Railway Volume and set `DATA_DIR` only after the
   application has been configured to use a persistent data directory.
   The current app stores SQLite and uploads relative to its application
   directory; ephemeral container storage is not suitable for permanent
   personal conversations or uploaded files.
3. Back up the SQLite database and uploads before upgrades.
4. Keep LLM and MCP credentials in Railway Variables, never in source files.
5. Do not deploy until the CI workflow and authentication regression tests
   pass.

## Local development

When `ADMIN_PASSWORD` is not set, the app retains its legacy unauthenticated
local-development mode. Never run that mode on a public network. To test
login locally, set `APP_ENV=production`, `ADMIN_PASSWORD`, and
`SESSION_SECRET` in your environment before starting the app.
