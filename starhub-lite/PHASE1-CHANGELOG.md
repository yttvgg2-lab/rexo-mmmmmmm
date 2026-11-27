# Phase 1 polish — StarHub Lite

## What changed
- HTTP server now reuses its port cleanly and uses daemon request threads, improving restart behaviour.
- Added baseline response headers: MIME sniffing protection, frame restriction, referrer policy, same-origin resource policy, and camera/microphone permissions scoped to the same origin.
- Reduced the server banner so it does not expose the Python version.
- `start.command` now forwards optional app flags.
- Added `start-https.command` as a convenience launcher.
- Hardened `make-cert.sh` for macOS and fallback IP discovery, and restricted private-key file permissions.
- Fixed the HTTPS self-test's timing race: it now polls readiness for up to 12 seconds and reports the child process log if startup fails.

## Important security boundary
This is still a single-user, trusted-LAN prototype. It does **not** yet have login/session isolation or CSRF protection. Do not expose it directly to the public internet, and only enable MCP servers you trust. For phone camera/microphone access, use a trusted HTTPS tunnel such as Cloudflare Tunnel; a self-signed LAN certificate can still trigger browser trust warnings.

## Run
- Normal LAN mode: `./start.command`
- Local HTTPS with self-signed certificate: `./start-https.command`
- Trusted temporary HTTPS: start the app, then in another terminal run `./tunnel.sh`

## Verification
Run:
```bash
python3 selftest.py
```
The HTTPS test now waits for the server to become ready instead of assuming it starts within 1.5 seconds.
