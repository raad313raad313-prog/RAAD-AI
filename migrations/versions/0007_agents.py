"""Managed agents and their permissions."""
from alembic import op
from sqlalchemy.orm import Session
from app.agents import TABLES
from app.rbac import Role, RolePermission, seed

revision = "0007"
down_revision = "0006"


def upgrade():
    bind = op.get_bind()
    for model in TABLES:
        model.__table__.create(bind, checkfirst=True)
    with Session(bind=bind, join_transaction_mode="create_savepoint") as db:
        seed(db)
        admin = db.query(Role).filter_by(name="admin").first()
        for p in ("agents.read", "agents.manage"):
            db.merge(RolePermission(role_id=admin.id, permission=p))
        db.commit()


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
