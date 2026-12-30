"""Database-backed roles and permissions. A user with no role row is a Regular User."""
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import main as m

PERMISSIONS = {
    "users.read": "View users", "users.manage": "Activate and deactivate users",
    "roles.read": "View roles", "roles.manage": "Create, edit and delete custom roles",
    "roles.assign": "Change a user's role", "jobs.read": "View background jobs",
    "voice.read": "View voice statistics", "analytics.read": "View system statistics",
    "audit.read": "View the audit log",
    "security.read": "View security events and alerts", "users.delete": "Permanently delete accounts",
    "knowledge.publish": "Make knowledge bases public",
    "agents.read": "View agents and statistics", "agents.manage": "Manage agents",
    "providers.read": "View AI providers and models", "providers.manage": "Manage AI providers and models",
}
DEFAULTS = {
    "super_admin": set(PERMISSIONS), "admin": set(PERMISSIONS) - {"roles.manage"},
    "manager": {"users.read", "jobs.read", "voice.read", "analytics.read"},
    "support": {"users.read", "jobs.read"}, "user": set(),
    "moderator": {"users.read", "audit.read", "security.read"}, "premium_user": set(),
}
router = APIRouter()


class Role(m.Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True)
    name = Column(String(30), unique=True, nullable=False)
    protected = Column(Boolean, nullable=False, default=False)


class RolePermission(m.Base):
    __tablename__ = "role_permissions"
    role_id = Column(Integer, ForeignKey("roles.id"), primary_key=True)
    permission = Column(String(50), primary_key=True)


class UserRole(m.Base):
    __tablename__ = "user_roles"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)  # one role per user
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)


def seed(db: Session):
    if db.query(Role).filter(Role.protected).count() >= len(DEFAULTS):
        return
    try:
        for name, perms in DEFAULTS.items():
            if not db.query(Role).filter_by(name=name).first():
                role = Role(name=name, protected=True)
                db.add(role)
                db.flush()
                db.add_all(RolePermission(role_id=role.id, permission=p) for p in perms)
        db.commit()
    except IntegrityError:  # another process seeded first
        db.rollback()


def env_admins():
    return {int(i) for i in os.getenv("ADMIN_USER_IDS", "").split(",") if i.strip().isdigit()}


def role_of(db, uid):
    if uid in env_admins():
        return "super_admin"
    row = db.get(UserRole, uid)
    return db.get(Role, row.role_id).name if row else "user"


def perms_of_role(db, name):
    if name == "super_admin":
        return set(PERMISSIONS)
    q = db.query(RolePermission.permission).join(Role, Role.id == RolePermission.role_id)
    return {p for (p,) in q.filter(Role.name == name)}


def require(permission):
    def check(user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
        seed(db)
        if permission not in perms_of_role(db, role_of(db, user.id)):
            m.audit(db, "access_denied:" + permission, user.id)
            raise HTTPException(403, "Permission denied")
        return user
    return check


def check_target(db, actor_id, target_id):
    """Nobody changes themselves or anyone holding more than they hold."""
    if actor_id == target_id or not db.get(m.User, target_id):
        raise HTTPException(400, "Cannot change this account")
    mine, theirs = role_of(db, actor_id), role_of(db, target_id)
    if mine != "super_admin" and (theirs == "super_admin" or
                                  not perms_of_role(db, theirs) <= perms_of_role(db, mine)):
        raise HTTPException(403, "Target has higher privileges")


def keep_a_super_admin(db, leaving_id):
    """Call before demoting, disabling or deleting an account."""
    seed(db)
    if role_of(db, leaving_id) != "super_admin":
        return
    # Write to the role row first so concurrent changes queue behind each other.
    db.query(Role).filter_by(name="super_admin").update({"name": "super_admin"})
    ids = env_admins() | {u for (u,) in db.query(UserRole.user_id).join(Role, Role.id == UserRole.role_id)
                          .filter(Role.name == "super_admin")}
    off = {u for (u,) in db.query(m.DisabledUser.user_id)}
    if not any(i != leaving_id and i not in off and db.get(m.User, i) for i in ids):
        raise HTTPException(409, "Cannot remove the last active Super Admin")


def set_role(db, uid, role):
    row = db.get(UserRole, uid)
    if row:
        row.role_id = role.id
    else:
        db.add(UserRole(user_id=uid, role_id=role.id))


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Assign(Strict):
    role: str = Field(max_length=30)


class RoleBody(Strict):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,29}$")
    permissions: list[str] = Field(max_length=50)


@router.get("/admin/roles")
def roles(_=Depends(require("roles.read")), db: Session = Depends(m.get_db)):
    return {"permissions": PERMISSIONS, "roles": [
        {"name": r.name, "protected": r.protected, "permissions": sorted(perms_of_role(db, r.name)),
         "members": [u for (u,) in db.query(UserRole.user_id).filter_by(role_id=r.id)]}
        for r in db.query(Role).order_by(Role.id)]}


@router.put("/admin/users/{user_id}/role")
def assign(user_id: int, req: Assign, me=Depends(require("roles.assign")), db: Session = Depends(m.get_db)):
    check_target(db, me.id, user_id)
    role = db.query(Role).filter_by(name=req.role).first()
    if not role:
        raise HTTPException(404, "Role not found")
    mine = role_of(db, me.id)
    if mine != "super_admin" and (role.name == "super_admin" or
                                  not perms_of_role(db, role.name) <= perms_of_role(db, mine)):
        raise HTTPException(403, "Cannot grant more than you hold")
    if role.name != "super_admin":
        keep_a_super_admin(db, user_id)
    set_role(db, user_id, role)
    m.audit(db, f"role_set:{user_id}:{role.name}", me.id)
    return {"success": True}


def save_role(db, me, role, req):
    wanted = set(req.permissions)
    mine = role_of(db, me.id)
    held = perms_of_role(db, mine)
    if not wanted <= set(PERMISSIONS):
        raise HTTPException(400, "Unknown permission")
    if role.name == "super_admin" or role.name == mine or not (wanted | perms_of_role(db, role.name)) <= held:
        raise HTTPException(403, "Cannot edit this role")
    db.query(RolePermission).filter_by(role_id=role.id).delete()
    db.add_all(RolePermission(role_id=role.id, permission=p) for p in wanted)
    m.audit(db, f"role_saved:{role.name}", me.id)
    return {"success": True}


@router.post("/admin/roles")
def create_role(req: RoleBody, me=Depends(require("roles.manage")), db: Session = Depends(m.get_db)):
    if db.query(Role).filter_by(name=req.name).first():
        raise HTTPException(409, "Role exists")
    if not set(req.permissions) <= perms_of_role(db, role_of(db, me.id)):
        raise HTTPException(403, "Cannot grant more than you hold")
    role = Role(name=req.name)
    db.add(role)
    db.flush()
    return save_role(db, me, role, req)


@router.put("/admin/roles/{name}")
def edit_role(name: str, req: RoleBody, me=Depends(require("roles.manage")), db: Session = Depends(m.get_db)):
    role = db.query(Role).filter_by(name=name).first()
    if not role or req.name != name:
        raise HTTPException(404, "Role not found (renaming is not supported)")
    return save_role(db, me, role, req)


@router.delete("/admin/roles/{name}")
def delete_role(name: str, me=Depends(require("roles.manage")), db: Session = Depends(m.get_db)):
    role = db.query(Role).filter_by(name=name).first()
    if not role or role.protected or db.query(UserRole).filter_by(role_id=role.id).first():
        raise HTTPException(409, "Role is missing, protected or has members")
    if not perms_of_role(db, name) <= perms_of_role(db, role_of(db, me.id)):
        raise HTTPException(403, "Cannot delete this role")
    db.query(RolePermission).filter_by(role_id=role.id).delete()
    db.delete(role)
    m.audit(db, f"role_deleted:{name}", me.id)
    return {"success": True}
