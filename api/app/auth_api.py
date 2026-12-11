"""Login config, who-am-I and team (staff invite) routes."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import auth
from .db import get_db

router = APIRouter()


def require_owner(db: Session = Depends(get_db)) -> None:
    auth.require_owner_role(db)


class InviteIn(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.get("/auth/config")
def config():
    return auth.public_config()


@router.get("/auth/me")
def me(db: Session = Depends(get_db)):
    if not auth.enabled():
        return {"auth": False, "role": "owner", "email": None}
    return {"auth": True, "role": db.info["role"], "email": db.info["email"], "user_id": db.info["user_id"]}


@router.get("/team", dependencies=[Depends(require_owner)])
def team(db: Session = Depends(get_db)):
    rows = db.execute(text("""SELECT u.id, u.email, m.role, m.status FROM shop_memberships m
        JOIN users u ON u.id=m.user_id WHERE m.shop_id=:shop ORDER BY m.created_at"""),
        {"shop": db.info["shop_id"]}).mappings().all()
    return [dict(r) for r in rows]


@router.post("/team/invite", dependencies=[Depends(require_owner)])
def invite(body: InviteIn, db: Session = Depends(get_db)):
    shop, email = db.info["shop_id"], body.email.strip().lower()
    user = db.execute(text("SELECT id, auth_subject FROM users WHERE lower(email)=:email"), {"email": email}).first()
    if not user:
        user = db.execute(text("INSERT INTO users(email,display_name) VALUES(:email,:name) RETURNING id, auth_subject"),
                          {"email": email, "name": email.split("@")[0]}).first()
    status = "active" if user.auth_subject else "invited"  # known login: no second sign-in needed
    db.execute(text("""INSERT INTO shop_memberships(shop_id,user_id,role,status) VALUES(:shop,:user,'staff',:status)
        ON CONFLICT(shop_id,user_id) DO UPDATE SET status=:status WHERE shop_memberships.role='staff'"""),
        {"shop": shop, "user": user.id, "status": status})
    db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description)
        VALUES(:shop,:actor,'auth.staff_invited','user',:user,:d)"""),
        {"shop": shop, "actor": db.info.get("user_id"), "user": user.id, "d": f"Invited {email} as staff"})
    db.commit()
    return {"email": email, "role": "staff", "status": status}


@router.delete("/team/{user_id}", dependencies=[Depends(require_owner)])
def remove(user_id: uuid.UUID, db: Session = Depends(get_db)):
    shop = db.info["shop_id"]
    row = db.execute(text("SELECT role FROM shop_memberships WHERE shop_id=:shop AND user_id=:u"),
                     {"shop": shop, "u": user_id}).first()
    if not row:
        raise HTTPException(404, "That person is not in the team.")
    if row.role == "owner":
        raise HTTPException(409, "The owner cannot be removed.")
    db.execute(text("UPDATE shop_memberships SET status='disabled' WHERE shop_id=:shop AND user_id=:u"),
               {"shop": shop, "u": user_id})
    db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description)
        VALUES(:shop,:actor,'auth.staff_removed','user',:u,'Removed a staff member')"""),
        {"shop": shop, "actor": db.info.get("user_id"), "u": user_id})
    db.commit()
    return {"ok": True}
