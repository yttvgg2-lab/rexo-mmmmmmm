# Mobicus ↔ Serein security hardening

This branch hardens the existing optional Serein bridge without changing production
configuration or deploying services.

## Controls

- Gateway credentials are stored as AES-256-GCM ciphertext in the Mobicus SQLite
  settings table. The encryption key is derived from the server-side
  `SESSION_SECRET`; the credential is never returned by the settings API.
- Existing plaintext Serein credentials are migrated to encrypted storage on the
  first server-side read, provided a valid `SESSION_SECRET` is configured.
- If a credential cannot be decrypted, the bridge fails closed and asks the
  administrator to save the Gateway Key again.
- Changing `SESSION_SECRET` invalidates previously encrypted Serein credentials.
  After a deliberate secret rotation, the administrator must re-enter and save
  the Serein Gateway Key. Do not rotate it casually.
- The configured URL is restricted to
  `https://mobicus-serein-hk.tailf12a45.ts.net` (port 443, root path only).
- Before sending a request, Mobicus resolves the hostname and requires every
  resolved address to be in the Tailscale IPv4 or IPv6 address range.
- Serein requests use a redirect handler that refuses redirects, preventing the
  Bearer token from being forwarded to another host. Environment-configured HTTP
  proxies are disabled for this private-network connection.
- Only the existing capabilities, recall-hook, and raw-ingestion endpoints are
  allowed by the Serein request helper.
- Existing admin-session and Origin checks remain in place.

## Tests

From the `starhub-lite` directory:

```bash
python -m unittest discover -s . -p 'test_serein_security.py'
```

## Deployment notes

No production deployment is included in this branch. Before any deployment,
confirm that the production environment has a strong `SESSION_SECRET` (at least
32 characters), install the updated requirements, take a verified backup, and
test the one-time legacy credential migration on a copy of the database.
