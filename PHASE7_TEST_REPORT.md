# Phase 7 verification report (2026-12-30)

## Verdict
Phase 7 verification is **not complete**. The full pytest suite, including all API tests, has not been run.
The environment used has no FastAPI, SQLAlchemy, pwdlib, httpx and several other requirements, and package
installs are disabled there. Phase 8 has not been started.

## Test counts
| | passed | failed | skipped | total |
|---|---|---|---|---|
| Executed (media, context, relevance) | 13 | 0 | 0 | 13 |
| Full suite | not run | not run | not run | 54 defined |

41 of the 54 tests were not executed. A full-suite attempt stopped while loading `tests/conftest.py`
with `ModuleNotFoundError: No module named 'sqlalchemy'`.
The 54 is counted from the source: 51 existing tests plus 3 new ones (parametrized cases counted separately).

## Other checks
| Check | Result |
|---|---|
| Python compile (app, tests, scripts, migrations), 3.12 and 3.13 | OK |
| JavaScript syntax, Node 22 (3 files, 8 inline scripts) | 11 passed, 0 failed |
| ffmpeg frame and audio extraction (real ffmpeg, in test_media) | passed |
| OCR of a PNG and a scanned PDF, English, direct function calls (not pytest) | passed |
| Workflow YAML parses; validate.sh syntax | OK |
| `pip install -r requirements-dev.txt`, `pip check` | not run |
| GitHub Actions workflow | not run |
| e2e_browser.py, e2e_workers.py | not run |

## The pwdlib issue
`pwdlib[argon2]` was already listed in `requirements.txt`, which `requirements-dev.txt` includes.
From the files alone, the likely cause is an environment where the requirements were not installed.
The original error was not available, so this is not confirmed. The workflow now installs
`requirements-dev.txt`, runs `pip check` and hashes a password with pwdlib before testing.

## Fixes
Found by reading the code. **The fixes that touch the database or API have not been executed.**

1. Deleting an account that owns a knowledge base would violate a foreign key (autoflush is off, so the
   user row was bulk-deleted before the knowledge base). Added `db.flush()`. New test.
2. Admin user search did not match `_` or `%` literally. Now uses escaped `icontains`. New test.
3. `/api/media/ask` could write into another user's chat if that chat ID was created while the provider
   was working. Ownership is now checked again. New test.
4. `/voice.js` depended on the server's working directory.
5. `tests/conftest.py` kept an existing `DATABASE_URL`, so tests could run against a real database.
   It now always uses a temporary one unless `TEST_DATABASE_URL` is set.
6. `tests/test_api.py` replaced `DATABASE_URL` during collection, so child processes saw another database.
7. Rate-limit and foreign-key settings depended on test order; both moved to `conftest.py`.
8. Pillow was missing from `requirements-dev.txt`, so the OCR tests would be skipped on a clean install.
9. `tests/e2e_workers.py` exited with success even when a check failed.

## CI
`.github/workflows/tests.yml` installs ffmpeg, Poppler, Tesseract (eng, ara, fas, pus), Redis and Chromium,
installs `requirements-dev.txt`, compiles, checks JavaScript, runs pytest, prints
passed/failed/skipped/total (and fails on any skip), then runs both end-to-end scripts.

To finish verification: push the project to GitHub with `.github` at the repository root and open the
Actions tab. The counts appear in the run summary. Expect that the first run may show failures that
could not be seen here.

## Phase 7 limitations (from reading the code)
- The main page has no link to `/media`.
- The page accepts any audio file, but the server takes only WebM, Ogg, MP4 and WAV. MP3 is rejected.
- A video with no duration in its header (common for browser-recorded WebM) is rejected.
- Video is limited to 10 minutes: 6 still frames, plus a transcript of the first 5 minutes of sound.
  Without voice enabled, video sound is ignored and audio files cannot be used.
- Files are not stored; follow-up questions see only earlier text.
- The media page does not refresh an expired login token.
- An invalid upload still counts toward the daily AI limit.
- Upload size limits are applied after the server has received the whole request.
- Transcription from `/api/media/ask` is not recorded in voice usage statistics.
- `VISION_MODELS` entries must also be registered in the admin panel, or the request returns 502.
- The older `/api/vision/analyze` endpoint does not apply `VISION_MODELS`.
- No test covers video or audio through the API. Real vision and speech providers, the media page in a
  browser, PostgreSQL, and Pashto/Dari quality are all unverified.
