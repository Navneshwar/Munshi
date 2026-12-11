"""Supabase Auth: verify the Supabase JWT and map it to a shop member.

Email OTP and Google OAuth both end in the same Supabase access token, so the API only checks that
token. Off unless AUTH_ENABLED=true (the demo and tests keep working with no login).
This module must not import db.py (db.py imports it).
"""
import os

import jwt
from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

_jwks_clients: dict[str, jwt.PyJWKClient] = {}


def enabled() -> bool:
    return os.environ.get("AUTH_ENABLED", "").strip().lower() in ("1", "true", "yes")


def claims_from_token(token: str) -> dict:
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    secret = os.environ.get("SUPABASE_JWT_SECRET", "")
    try:
        alg = jwt.get_unverified_header(token).get("alg")
        if alg == "HS256":  # legacy Supabase projects
            if not secret:
                raise HTTPException(503, "Login is not configured: SUPABASE_JWT_SECRET is not set.")
            key, allowed = secret, ["HS256"]
        elif alg in ("RS256", "ES256"):  # projects with signing keys
            if not url:
                raise HTTPException(503, "Login is not configured: SUPABASE_URL is not set.")
            client = _jwks_clients.setdefault(url, jwt.PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json"))
            key, allowed = client.get_signing_key_from_jwt(token).key, [alg]
        else:
            raise HTTPException(401, "Please sign in again.")
        return jwt.decode(token, key, algorithms=allowed, audience="authenticated", issuer=f"{url}/auth/v1" if url else None,
                          options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise HTTPException(401, "Please sign in again.")


def _audit(db: Session, event: str, user_id, description: str) -> None:
    db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description)
        VALUES(:shop,:user,:event,'user',:user,:description)"""),
        {"shop": db.info["shop_id"], "user": user_id, "event": event, "description": description})


def _member(db: Session, sub: str):
    return db.execute(text("""SELECT u.id, m.role FROM users u
        JOIN shop_memberships m ON m.user_id=u.id AND m.shop_id=:shop
        WHERE u.auth_subject=:sub AND u.status='active' AND m.status='active'"""),
        {"shop": db.info["shop_id"], "sub": sub}).first()


def authenticate(db: Session, request: Request) -> dict:
    """Return {user_id, role, email} for this request, or raise 401/403."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in.")
    claims = claims_from_token(header[7:].strip())
    sub, email = claims["sub"], (claims.get("email") or "").strip().lower()
    if (claims.get("user_metadata") or {}).get("email_verified") is False:
        raise HTTPException(403, "Verify your email first.")  # an unverified email must not claim an invitation
    row = _member(db, sub)
    if not row:
        shop = db.info["shop_id"]
        # One lock so two first logins cannot both become owner.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('munshi-auth-members'))"))
        row = _member(db, sub)
        invited = email and db.execute(text("""SELECT u.id, m.id AS membership_id, m.role FROM users u
            JOIN shop_memberships m ON m.user_id=u.id AND m.shop_id=:shop
            WHERE lower(u.email)=:email AND u.auth_subject IS NULL AND m.status='invited'"""),
            {"shop": shop, "email": email}).first()
        if not row and invited:
            db.execute(text("UPDATE users SET auth_subject=:sub, updated_at=now() WHERE id=:id"), {"sub": sub, "id": invited.id})
            db.execute(text("UPDATE shop_memberships SET status='active' WHERE id=:id"), {"id": invited.membership_id})
            _audit(db, "auth.invite_accepted", invited.id, f"{email} accepted the invitation")
            row = (invited.id, invited.role)
        elif not row:
            has_owner = db.execute(text("SELECT 1 FROM shop_memberships WHERE shop_id=:shop AND role='owner' AND status='active'"),
                                   {"shop": shop}).first()
            first_owner = os.environ.get("AUTH_OWNER_EMAIL", "").strip().lower()
            if has_owner or not email or (first_owner and email != first_owner):
                db.rollback()
                raise HTTPException(403, "This account is not part of the shop. Ask the owner to invite your email.")
            user_id = db.execute(text("""INSERT INTO users(auth_subject,email,display_name)
                VALUES(:sub,:email,:name) RETURNING id"""), {"sub": sub, "email": email, "name": email.split("@")[0]}).scalar_one()
            db.execute(text("INSERT INTO shop_memberships(shop_id,user_id,role) VALUES(:shop,:user,'owner')"),
                       {"shop": shop, "user": user_id})
            _audit(db, "auth.owner_created", user_id, f"{email} became the shop owner")
            row = (user_id, "owner")
        db.commit()
    return {"user_id": row[0], "role": row[1], "email": email}


def require_owner_role(db: Session) -> None:
    if enabled() and db.info.get("role") != "owner":
        raise HTTPException(403, "Only the shop owner can do this.")


def public_config() -> dict:
    return {"enabled": enabled(), "supabase_url": os.environ.get("SUPABASE_URL", "").rstrip("/"),
            "supabase_anon_key": os.environ.get("SUPABASE_ANON_KEY", "")}

