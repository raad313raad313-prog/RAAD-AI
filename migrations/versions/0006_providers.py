"""AI providers and models, plus their permissions."""
from alembic import op
from sqlalchemy.orm import Session
from app.providers import AIModel, Provider
from app.rbac import Role, RolePermission, seed

revision = "0006"
down_revision = "0005"


def upgrade():
    bind = op.get_bind()
    for model in (Provider, AIModel):
        model.__table__.create(bind, checkfirst=True)
    with Session(bind=bind, join_transaction_mode="create_savepoint") as db:
        seed(db)
        admin = db.query(Role).filter_by(name="admin").first()
        for p in ("providers.read", "providers.manage"):
            db.merge(RolePermission(role_id=admin.id, permission=p))
        db.commit()


def downgrade():
    raise RuntimeError("Downgrade is disabled to protect data")
