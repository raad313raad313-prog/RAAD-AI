# Backup and recovery (PostgreSQL)
Back up before every upgrade and on a schedule: `DATABASE_URL=... scripts/backup.sh /secure/dir`. Keep copies off the server.
Store `PROVIDER_ENCRYPTION_KEY` and `JWT_SECRET_KEY` separately; without the former, MFA secrets and provider keys are lost.

Recovery: stop web and worker, create an **empty** database, run `pg_restore --no-owner -d <new-url> file.dump`,
point `DATABASE_URL` at it, run `alembic upgrade head`, start, check `/health/ready`. Keep the old database until verified.
Uploaded knowledge files are inside the database. Rebuild Qdrant vectors with `POST /api/vector/reindex` per user.
Practise a restore; a backup that was never restored is unproven.
