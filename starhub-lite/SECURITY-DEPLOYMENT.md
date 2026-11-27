# StarHub Lite — Administrator security

StarHub Lite now supports a single administrator account. The server, not the
browser, validates every protected API request.

## Required production environment variables

Set these in the server's protected environment file or service manager. Do not commit real values to GitHub and do not send them in chat.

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

1. For Alibaba Cloud ECS, bind the Python service on port 8000 and place Nginx with HTTPS in front of it. Do not expose port 8000 directly to the public Internet; allow only SSH and web ports in the security group.
2. Set `APP_ENV=production`, `ADMIN_PASSWORD`, `SESSION_SECRET`, and `DATA_DIR` before starting the service. `DATA_DIR` must point to a persistent disk directory (for example `/var/lib/starhub-lite`). The application now stores both `memory.db` and uploads under this directory.
3. Keep `DATA_DIR` on persistent server storage and back up the database and uploads before upgrades.
4. Keep LLM and MCP credentials in a protected environment file or service manager, never in source files.
5. Do not expose the site publicly until HTTPS, admin login, firewall rules and the production environment have been checked. Run the CI workflow and authentication regression tests before deployment.

## Local development

When `ADMIN_PASSWORD` is not set, the app retains its legacy unauthenticated
local-development mode. Never run that mode on a public network. To test
login locally, set `APP_ENV=production`, `ADMIN_PASSWORD`, and
`SESSION_SECRET` in your environment before starting the app.
