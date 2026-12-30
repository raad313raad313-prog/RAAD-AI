# Audit and delivery validation

## Archive handling
The source archive was extracted with an explicit path-component filter: any entry containing a directory component named `key` or `keys` (case-insensitive) was skipped. Such entries are also excluded from the resulting ZIP. Their contents were not opened, read, analyzed, or copied.

## Features preserved from base
- FastAPI application, user registration/login, Argon2 password hashing and JWT auth.
- Persistent chats/history and user-memory API.
- OpenRouter-compatible chat and streaming plus existing provider tool declarations.
- RSS/news collector and API.
- Pashto RTL PWA frontend and Render deployment configuration.

## Enhancements in this build
- Strict CORS allowlist behavior; wildcard CORS is not enabled.
- Process-local per-IP request throttling, with a documented recommendation for Redis at multi-replica scale.
- Projects/workspaces CRUD endpoints scoped to logged-in user and a frontend project view.
- Specialist agent catalogue (12 agents), chained execution (up to four), authenticated API, and frontend agent view.
- Authenticated document text extraction for TXT/MD/CSV/PDF/DOCX/XLSX, with a size limit and frontend upload integration.
- Optional OpenRouter image-generation endpoint and prompt UI; configured model must support image output.
- Browser-native speech-to-text and speech synthesis (browser/device-dependent).
- Expanded environment template, requirements, operational docs, and validation script.
- Corrected an inline JavaScript syntax defect identified by Node syntax checking.

## Remaining constraints
This is an extended practical build, not a claim of a production-complete autonomous agent platform. Browser/computer-use automation, background scheduled workers, vector/semantic memory, user-managed API-key vault, refresh-token rotation, comprehensive RBAC, and a complete Alembic migration history remain outside this implementation. Image uploads are not automatically vision-analyzed by the document extractor; a multimodal chat endpoint/model integration is required. Image generation and AI functions need configured provider keys/models. PostgreSQL and provider-backed integration behavior require deployment credentials and live services.

## Validation status
- `python -m compileall -q app tests`: passed.
- Inline frontend JavaScript syntax (`node --check`): passed after correction.
- Full pytest/API/database/provider integration execution: not run in this environment because required packages (including `pwdlib`) could not be installed without network access. Run `scripts/validate.sh` in the configured environment.
- Final ZIP CRC integrity and prohibited-directory filter are checked at packaging time.
