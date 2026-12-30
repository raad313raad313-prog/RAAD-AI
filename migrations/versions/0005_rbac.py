"""Roles and permissions. Existing users stay Regular Users."""
from alembic import op
from sqlalchemy.orm import Session
from app.rbac import Role, RolePermission, UserRole, seed

revision = "0005"
down_revision = "0004"


def upgrade():
    bind = op.get_bind()
    for model in (Role, RolePermission, UserRole):
        model.__table__.create(bind, checkfirst=True)
    with Session(bind=bind, join_transaction_mode="create_savepoint") as db:
        seed(db)


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
