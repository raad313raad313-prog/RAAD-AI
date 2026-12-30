"""Indexes for the most frequent per-user lookups. No data changes."""
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade():
    op.execute("CREATE INDEX IF NOT EXISTS ix_agent_jobs_user_status ON agent_jobs(user_id, status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_token_usage_user_day ON token_usage(user_id, day)")


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_agent_jobs_user_status")
    op.execute("DROP INDEX IF EXISTS ix_token_usage_user_day")
