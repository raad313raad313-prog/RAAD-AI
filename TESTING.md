## Testing

    pip install -r requirements-dev.txt
    bash scripts/validate.sh

The full run also needs ffmpeg, tesseract (eng, ara, fas, pus), poppler-utils and redis-server; tests that
need a missing tool skip. The real-browser test runs only when `TEST_CHROMIUM` points to a Chromium binary.
Tests use a temporary SQLite database; set `TEST_DATABASE_URL` to use another one (never a real one).
CI: `.github/workflows/tests.yml`. Latest status: `PHASE7_TEST_REPORT.md`.
