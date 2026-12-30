"""Browser screenshots."""
from alembic import op
from app.browser import Shot

revision = "0003"
down_revision = "0002"


def upgrade():
    Shot.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
