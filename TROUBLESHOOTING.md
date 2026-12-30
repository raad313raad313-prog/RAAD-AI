# Troubleshooting
- Signed out at once or cannot stay signed in: cookies are Secure. Use HTTPS, or `COOKIE_SECURE=false` for local testing.
- "CSRF check failed": reload the page; serve pages and API from one origin.
- MFA setup returns 503: set a valid `PROVIDER_ENCRYPTION_KEY`.
- 413: raise `MAX_REQUEST_BYTES` (default 16 MB; per-feature file limits still apply).
- `/health/ready` is `degraded`: Redis is unreachable; rate limits are per process and queued jobs will not run.
- Find a failed request: search logs for the `X-Request-ID` response header.
