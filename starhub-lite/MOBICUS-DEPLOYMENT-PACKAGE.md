# Mobicus production deployment ZIP

This document describes the code-only ZIP produced by `build_deployment_zip.py`.

## What the ZIP contains

- The complete tracked `starhub-lite/` application source.
- Frontend HTML, the consolidated Mio iOS stylesheet, guide, icons, PWA assets and device bridge.
- Existing backend modules, Gateway/MCP integrations, requirements, test suite and deployment documentation.
- A `DEPLOYMENT-MANIFEST.txt` containing the source commit and production baseline.

## What the ZIP deliberately excludes

This is not a data backup. It excludes:

- `memory.db`, SQLite files and WAL/SHM files.
- `uploads/` and user media.
- `.env` files and other environment secrets (a sanitized `.env.example` may be included).
- API keys, session secrets, certificates and private keys.
- Virtual environments, Python caches, logs, backups, node_modules and nested ZIP files.

Your production database, uploaded media, environment variables, API keys and administrator credentials must remain on the server and must never be replaced by this package.

## Pre-deployment checks

1. Verify the ZIP SHA-256 using the accompanying `.sha256` file.
2. Extract it to a staging directory, not over the live application.
3. Confirm the package manifest commit matches the intended release.
4. Run Python compilation and `selftest.py` from the package using the existing application virtual environment. The self-test creates a temporary test environment and must not use the live database.
5. Confirm the current service name, working directory, port and `DATA_DIR` from the server's existing systemd service and environment file. Do not replace those settings as part of a UI update.

## Safe rollout outline

The current production installation documented for this project uses:

- Application directory: `/opt/starhub-lite/repo/starhub-lite`
- Service: `starhub-lite`
- Python environment: `/opt/starhub-lite/venv`
- Default local health endpoint: `http://127.0.0.1:8000/api/health`

Verify these values against the live service before using them.

1. Create a timestamped code-only backup of the current `starhub-lite/` directory. Exclude `memory.db`, uploads, environment files, virtual environments and runtime logs from this code backup; keep the existing data backup policy separate.
2. Stop `starhub-lite`.
3. Copy the package's `starhub-lite/` directory into the existing application directory using `rsync -a` without `--delete`. Exclude data and secrets again at copy time.
4. Do not overwrite `/var/lib/starhub-lite`, `DATA_DIR`, `memory.db`, uploads, `/etc/starhub-lite.env`, systemd units, Nginx, API credentials or administrator settings.
5. Run `py_compile` and the package self-test.
6. Start the service and verify `systemctl status starhub-lite`, `/api/health`, administrator login, chat, roles, Podcast, Memory Center, MCP and mobile layout.
7. If any critical check fails, stop the service, restore the timestamped code backup, restart the service and verify health again.

Do not use `git reset --hard`, `git clean`, or an `rsync --delete` deployment for this release.

## Current release status

The ZIP builder is prepared, but a final production ZIP must be generated from the final tested commit after the full frontend redesign and browser acceptance are complete. A passing CI run alone is not a substitute for real iPhone, Android and desktop browser checks.

The package does not deploy automatically. Production rollout requires a separate explicit confirmation.
