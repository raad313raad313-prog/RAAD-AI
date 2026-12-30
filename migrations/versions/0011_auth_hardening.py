"""MFA, recovery codes and session inventory. New tables only."""
from alembic import op
from app.main import MFA, LoginSession, RecoveryCode, RefreshSession

revision = "0011"
down_revision = "0010"


def upgrade():
    for model in (MFA, RecoveryCode, LoginSession, RefreshSession):
        model.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
