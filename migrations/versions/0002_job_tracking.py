"""Job kind, progress and timestamps."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("agent_jobs")}
    for column in (sa.Column("kind", sa.String(20), nullable=False, server_default="agent"),
                   sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
                   sa.Column("created_at", sa.DateTime(timezone=True)),
                   sa.Column("started_at", sa.DateTime(timezone=True)),
                   sa.Column("finished_at", sa.DateTime(timezone=True))):
        if column.name not in have:
            op.add_column("agent_jobs", column)


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
