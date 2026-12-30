# Security

## Authentication
- Argon2 password hashes; 1 h JWT access tokens; rotating 30-day refresh tokens. Reuse revokes all sessions.
- Web pages use HttpOnly, SameSite=Strict, Secure cookies (`X-Auth-Mode: cookie`, set by `web/auth.js`). Unsafe cookie requests need `X-CSRF-Token`. API clients keep using Bearer tokens.
- Browser sign-out ends that session at once. For Bearer clients, single logout ends the refresh token; the access token lasts up to 1 h (revoke it at `DELETE /auth/sessions/{id}`).
- Login locks after 5 failures per email and client, or 50 per email, for 15 minutes.

## MFA
Manage at `/security`: set up (password), enter a code to enable, store the 10 recovery codes. Each code works once.
Disabling needs password and code. Secrets are encrypted with `PROVIDER_ENCRYPTION_KEY`.
If a user loses both the app and the codes there is no self-service recovery.

## Email verification
`REQUIRE_EMAIL_VERIFICATION=true` with SMTP and `PUBLIC_URL`. Links last 24 h and work once.
It blocks metered AI requests, not sign-in or every endpoint.

## Deployment
HTTPS only; `APP_ENV=production`; strong `JWT_SECRET_KEY`; exact `CORS_ORIGINS`; `REDIS_URL` when running several instances;
correct `TRUSTED_PROXY_HOPS`. If Redis fails, each instance limits on its own (weaker). Back up, then `alembic upgrade head`.
Everyone must sign in again after this upgrade. Serve the web pages and API from one origin.

## Audit status
No full endpoint-by-endpoint audit has been done. Known gaps:
registration reveals existing emails; no Content Security Policy (XSS could still act inside a session);
no global request size limit; provider URL check is open to DNS rebinding (admin-only);
prompt-injection defences reduce but do not remove risk; dependencies are not vulnerability-scanned.
