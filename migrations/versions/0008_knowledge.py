"""Knowledge base tables and publish permission."""
from alembic import op
from sqlalchemy.orm import Session
from app.knowledge import TABLES
from app.rbac import Role, RolePermission, seed

revision = "0008"
down_revision = "0007"


def upgrade():
    bind = op.get_bind()
    for model in TABLES:
        model.__table__.create(bind, checkfirst=True)
    with Session(bind=bind, join_transaction_mode="create_savepoint") as db:
        seed(db)
        admin = db.query(Role).filter_by(name="admin").first()
        db.merge(RolePermission(role_id=admin.id, permission="knowledge.publish"))
        db.commit()


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
