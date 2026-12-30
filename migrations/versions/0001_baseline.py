"""Baseline: create missing tables only; existing data is untouched."""
from alembic import op
from app.main import Base

revision = "0001"
down_revision = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    raise RuntimeError("Baseline downgrade is disabled to protect data")
