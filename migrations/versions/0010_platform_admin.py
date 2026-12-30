"""Moderator and Premium roles, new admin permissions, audit time index."""
from alembic import op
from sqlalchemy.orm import Session
from app.rbac import Role, RolePermission, seed

revision = "0010"
down_revision = "0009"


def upgrade():
    bind = op.get_bind()
    with Session(bind=bind, join_transaction_mode="create_savepoint") as db:
        seed(db)
        admin = db.query(Role).filter_by(name="admin").first()
        for p in ("security.read", "users.delete"):
            db.merge(RolePermission(role_id=admin.id, permission=p))
        db.commit()
    op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs(created_at)")


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
