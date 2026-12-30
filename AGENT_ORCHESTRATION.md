# Agent orchestration (Phase 8, first pass)
`POST /api/jobs` plans up to 6 steps (built-in agents or tools), runs independent steps in parallel, then synthesizes and verifies.
- Code: `app/orchestrator.py` (limits, plan, execution), `app/tools.py` (tools), `app/jobs.py` (persistence, approval). `GET /api/tools` lists tools.
- Limits: 16 step/delegation calls, 2 subtasks per delegation, depth 1, 30 s per tool, `AGENT_JOB_TIMEOUT` (840 s). Model retries are extra.
- `save_memory` waits for approval (`/api/browser/{job_id}/decision`, shared with the browser agent). Rejecting stops the job.
- Status `partial` means a step failed or the verifier found issues. Verification is a model check, not proof.

## Login protection
5 failures per email and client, or 50 per email, lock login for 15 minutes. Password reset clears it. Migration 0009.
The 50 limit lets a distributed attacker lock an account temporarily.

## Verification status
Run: `tests/test_orchestrator.py`, compile, JavaScript syntax, and a stubbed-framework check of `jobs.execute`.
NOT run: the existing pytest suite, `tests/test_login_throttle.py`, API, migration, browser or dependency-audit checks.

## Not done
Managed (admin-configured) agents are not used by the orchestrator. Ordinary chat messages do not start jobs.
Phase 9: Moderator and Premium roles, the new admin dashboard, admin account deletion, API abuse detection, dependency audit.
