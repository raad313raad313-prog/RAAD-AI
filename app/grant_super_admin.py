"""Usage: python -m app.grant_super_admin user@example.com"""
import sys

from app import main as m
from app import rbac

with m.SessionLocal() as db:
    rbac.seed(db)
    user = db.query(m.User).filter_by(email=sys.argv[1].strip().lower()).first()
    if not user:
        sys.exit("Register that account first")
    rbac.set_role(db, user.id, db.query(rbac.Role).filter_by(name="super_admin").first())
    m.audit(db, f"role_set:{user.id}:super_admin")
    print("Super Admin granted")
