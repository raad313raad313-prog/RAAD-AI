"""Login brute-force protection."""
from alembic import op
from app.main import LoginThrottle

revision = "0009"
down_revision = "0008"


def upgrade():
    LoginThrottle.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
