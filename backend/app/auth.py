"""Authentication, PBKDF2 hashing, Google Sign-In verification, session tokens, and Admin RBAC."""
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib import parse as urlparse
from urllib import request as urlrequest

from fastapi import Header, HTTPException

from . import store

SESSION_TTL_DAYS = 7


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _public_user(row: dict | None) -> dict | None:
    if not row:
        return None
    d = dict(row)
    d.pop("password_hash", None)
    d.pop("_id", None)
    return d


def ensure_default_admin():
    """Bootstrap an initial admin user from env vars (or local dev default) if none exists."""
    if store.find_any_admin():
        return
    admin_email = os.getenv("PATHMIND_ADMIN_EMAIL", "admin@pathmind.ai").strip().lower()
    admin_password = os.getenv("PATHMIND_ADMIN_PASSWORD", "Admin@12345")
    admin_name = os.getenv("PATHMIND_ADMIN_NAME", "Pathmind Admin")
    if not store.find_user_by_email(admin_email):
        store.create_user(
            name=admin_name,
            email=admin_email,
            password_hash=hash_password(admin_password),
            role="admin",
            auth_provider="password",
        )


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).isoformat()
    store.create_session(token, user_id, expires)
    return token


def revoke_session(token: str):
    store.delete_session(token)


def signup(name: str, email: str, password: str, admin_invite_code: str = "") -> dict:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ValueError("A valid email address is required.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    clean_name = name.strip() or "Learner"

    invite_secret = os.getenv("PATHMIND_ADMIN_INVITE", "")
    role = "admin" if invite_secret and hmac.compare_digest(admin_invite_code, invite_secret) else "learner"

    if store.find_user_by_email(clean_email):
        raise ValueError("An account with this email already exists.")

    user = store.create_user(
        name=clean_name,
        email=clean_email,
        password_hash=hash_password(password),
        role=role,
        auth_provider="password",
    )
    token = create_session(user["id"])
    return {"token": token, "user": _public_user(user)}


def login(email: str, password: str) -> dict:
    clean_email = email.strip().lower()
    row = store.find_user_by_email(clean_email)
    if not row or not row.get("password_hash") or not verify_password(password, row["password_hash"]):
        raise ValueError("Invalid email or password.")
    user = _public_user(row)
    token = create_session(user["id"])
    return {"token": token, "user": user}


def verify_google_id_token(credential: str) -> dict:
    """Verify a Google Identity Services ID token via Google's tokeninfo endpoint."""
    if not credential or len(credential) < 20:
        raise ValueError("Invalid Google credential token.")
    qs = urlparse.urlencode({"id_token": credential})
    try:
        req = urlrequest.Request(f"https://oauth2.googleapis.com/tokeninfo?{qs}")
        data = json.loads(urlrequest.urlopen(req, timeout=6).read().decode("utf-8"))
    except Exception as exc:
        raise ValueError("Could not verify Google Sign-In token.") from exc

    email = (data.get("email") or "").strip().lower()
    verified = str(data.get("email_verified", "")).lower() == "true"
    if not email or not verified:
        raise ValueError("Google account email is missing or unverified.")

    expected_aud = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if expected_aud and data.get("aud") != expected_aud:
        raise ValueError("Google token audience mismatch.")

    iss = data.get("iss", "")
    if iss and iss not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("Invalid Google token issuer.")

    return {
        "email": email,
        "name": (data.get("name") or email.split("@")[0]).strip(),
        "sub": data.get("sub", ""),
        "picture": data.get("picture", ""),
    }


def google_login(credential: str) -> dict:
    claims = verify_google_id_token(credential)
    existing = store.find_user_by_email(claims["email"])
    if existing:
        updated = store.update_user_google(
            existing["id"],
            name=claims["name"] or existing["name"],
            google_sub=claims["sub"],
            avatar_url=claims["picture"],
        )
        user = _public_user(updated)
    else:
        created = store.create_user(
            name=claims["name"],
            email=claims["email"],
            password_hash="",
            role="learner",
            auth_provider="google",
            google_sub=claims["sub"],
            avatar_url=claims["picture"],
        )
        user = _public_user(created)
    token = create_session(user["id"])
    return {"token": token, "user": user}


def link_learner_to_user(user_id: int, learner_id: int) -> dict | None:
    return _public_user(store.link_learner_to_user(user_id, learner_id))


def user_from_token(token: str) -> dict | None:
    if not token:
        return None
    found = store.find_session_user(token)
    if not found:
        return None
    user, expires_at = found
    try:
        exp = datetime.fromisoformat(expires_at)
        if exp < datetime.now(timezone.utc):
            store.delete_session(token)
            return None
    except Exception:
        pass
    return _public_user(user)


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        return ""
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return ""


def optional_user(authorization: str | None = Header(default=None)) -> dict | None:
    token = _extract_bearer(authorization)
    if not token:
        return None
    return user_from_token(token)


def require_user(authorization: str | None = Header(default=None)) -> dict:
    token = _extract_bearer(authorization)
    user = user_from_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
    return user


def require_admin(authorization: str | None = Header(default=None)) -> dict:
    user = require_user(authorization)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    return user


def check_learner_access(user: dict | None, learner_id: int):
    """If authenticated as a non-admin learner, prevent reading/modifying other learners' records."""
    if user is None:
        return
    if user.get("role") == "admin":
        return
    if user.get("learner_id") != learner_id:
        raise HTTPException(status_code=403, detail="You do not have permission to access this learner's data.")
