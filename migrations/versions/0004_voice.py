"""Voice usage."""
from alembic import op
from app.voice import VoiceUsage

revision = "0004"
down_revision = "0003"


def upgrade():
    VoiceUsage.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
