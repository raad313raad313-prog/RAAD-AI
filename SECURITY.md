# Security

## Authentication and sessions

- Passwords use Argon2 hashing.
- Access tokens are short-lived; refresh tokens are rotated and session state is checked.
- Browser pages use HttpOnly cookies with SameSite protection. Unsafe cookie-authenticated requests require a CSRF token.
- MFA uses TOTP and one-time recovery codes. Protect `PROVIDER_ENCRYPTION_KEY`; it is needed for encrypted MFA/provider secrets.
- Review account recovery and session revocation behavior before production release.

## Request and browser protections

- The application applies a configurable request body limit through `app/ops.py` (`MAX_REQUEST_BYTES`, default 16 MiB).
- Security response headers and a Content Security Policy are applied in `app/main.py`. The current policy still permits inline scripts and styles, so it is not a strict CSP and should be tightened after the frontend is migrated to external assets/nonces or hashes.
- CORS is allow-listed through `CORS_ORIGINS`; production must use exact trusted origins.
- Browser automation checks public addresses and applies redirect/network controls. Continue testing DNS rebinding, redirect chains, IPv6, proxy behavior and browser downloads against hostile destinations.
- Rate limiting uses Redis when configured and falls back to per-process limits if Redis is unavailable. The fallback is weaker across multiple instances.

## Free-only provider policy

- `RAAD_FREE_ONLY=true` is the default.
- Free-only chat and embeddings route to local Ollama; cloud provider credentials and headers are blocked in the free-only path.
- Cloud image generation and cloud voice APIs are disabled in free-only mode.
- Do not change this default or introduce paid fallbacks without explicit owner approval.
- Local inference still requires a compatible machine, installed models, electricity and network access for initial model downloads.

## Deployment requirements

- Set `APP_ENV=production`.
- Use a strong, unique `JWT_SECRET_KEY` (at least 32 characters).
- Set a strong `PROVIDER_ENCRYPTION_KEY`.
- Set exact `CORS_ORIGINS` values and keep HTTPS enabled.
- Configure Redis for shared rate limits and worker operation when running multiple instances.
- Set `TRUSTED_PROXY_HOPS` to the actual trusted proxy topology; do not trust arbitrary forwarded headers.
- Keep secrets in the deployment secret manager or local untracked `.env`; never commit credentials.
- Back up PostgreSQL and rehearse restoration before relying on the backup.

## Known gaps — not yet production sign-off

- No complete endpoint-by-endpoint authorization and tenant-isolation audit has been recorded.
- Provider URL validation resolves public IPs at configuration time; DNS rebinding and validation-to-connection races still need a robust mitigation.
- The current CSP permits `'unsafe-inline'`; remove that allowance after the frontend is refactored and tested.
- Dependency vulnerability scanning and secret scanning are not yet enforced in CI.
- Registration/account flows may reveal whether an email address already exists; review enumeration risk and product requirements.
- A full production-like migration/rollback and backup/restore rehearsal remains outstanding.
- Browser automation, prompt-injection defenses and local-model output handling require ongoing adversarial testing.

## Reporting

Treat this file as a security work log, not a certification. Report a control as complete only when its implementation and tests are verified. Report remaining risks clearly; do not describe RAAD AI as fully secure or production-ready until the open items above are closed.
