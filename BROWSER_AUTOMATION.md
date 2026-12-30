# Browser automation

Tools → Browser. Runs on the Celery worker when Redis is set. The Dockerfile installs Chromium; elsewhere run `playwright install --with-deps chromium`, or set `CHROMIUM_PATH`.

Limits: 15 steps, 10 minutes, 4 tabs, one task per user. Every button press and field entry needs approval (5-minute timeout). Passwords, uploads and downloads are blocked. No automatic task retry. Screenshots are stored in the database until the account is deleted. Page text and the task are sent to the AI provider.
