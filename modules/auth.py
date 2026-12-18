"""Account registration, sign-in and self-service recovery.

Everything is persisted in the project SQLite database (see ``modules.database``).
Passwords are salted and hashed with PBKDF2-HMAC-SHA256; plain-text passwords
are never stored or logged. Recovery is self-service because this academic
prototype has no mail server: the user proves ownership with their registered
email plus username.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from typing import Any

import streamlit as st

from . import database

_ITERATIONS = 210_000
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class AuthError(ValueError):
    """Raised when registration or recovery input is invalid."""


def hash_password(password: str, salt: str | None = None) -> str:
    """Return ``pbkdf2_sha256$iterations$salt$hash`` for storage."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _ITERATIONS
    )
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time check of a password against a stored PBKDF2 hash."""
    try:
        algorithm, iterations, salt, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), expected)
    except (AttributeError, TypeError, ValueError):
        return False


def _clean_password(password: str, confirm: str) -> str:
    if len(password) < 8:
        raise AuthError("Password must be at least 8 characters long.")
    if password != confirm:
        raise AuthError("Passwords do not match. Please try again.")
    return password


def _make_username(name: str, email: str) -> str:
    """Derive a readable, unique username from the user's name or email."""
    base = re.sub(r"[^a-z0-9]", "", name.lower())
    if len(base) < 3:
        base = re.sub(r"[^a-z0-9]", "", email.split("@")[0].lower())
    base = base[:18] or "driver"
    username = base
    while database.get_user_by_username(username) is not None:
        username = f"{base}{secrets.randbelow(900) + 100}"
    return username


def register(name: str, email: str, password: str, confirm: str = "") -> dict[str, Any]:
    """Create an account and return the newly created user's public details."""
    name = str(name or "").strip()
    email = str(email or "").strip().lower()
    if len(name) < 2:
        raise AuthError("Please enter your full name.")
    if not _EMAIL_RE.fullmatch(email):
        raise AuthError("Please enter a valid email id.")
    if database.get_user_by_email(email) is not None:
        raise AuthError("That email is already registered. Please log in instead.")
    password = _clean_password(str(password or ""), str(confirm or ""))
    username = _make_username(name, email)
    try:
        user_id = database.create_user(
            name, email, username, hash_password(password)
        )
    except sqlite3.IntegrityError as exc:
        raise AuthError("Could not create the account. Please try again.") from exc
    created = database.get_user(user_id)
    return {
        "id": user_id, "name": name, "email": email,
        "username": username, "is_admin": bool(created["is_admin"]) if created else False,
    }


def authenticate(identifier: str, password: str,
                 source: str = "app") -> dict[str, Any] | None:
    """Sign in with either the registered email id or username."""
    identifier = str(identifier or "").strip()
    if not identifier or not password:
        return None
    row = database.get_user_by_email(identifier) or database.get_user_by_username(identifier)
    if row is None or not verify_password(str(password), row["password_hash"]):
        return None
    database.record_login(row["id"], source=source)
    return {
        "id": row["id"], "name": row["name"], "email": row["email"],
        "username": row["username"], "is_admin": bool(row["is_admin"]),
    }


def find_username(email: str) -> dict[str, str] | None:
    """Look up a forgotten username using the registered email id."""
    row = database.get_user_by_email(str(email or "").strip())
    if row is None:
        return None
    return {"name": row["name"], "username": row["username"]}


def reset_password(
    email: str, username: str, new_password: str, confirm: str = ""
) -> dict[str, str]:
    """Set a new password after checking the registered email + username."""
    row = database.get_user_by_email(str(email or "").strip())
    if row is None or str(username or "").strip().casefold() != row["username"].casefold():
        raise AuthError("The email id and username do not match an account.")
    new_password = _clean_password(str(new_password or ""), str(confirm or ""))
    database.update_password(row["id"], hash_password(new_password))
    return {"name": row["name"], "username": row["username"]}


# ---------------------------------------------------------------------------
# Streamlit session helpers
# ---------------------------------------------------------------------------

def start_session(user: dict[str, Any]) -> None:
    st.session_state["authenticated"] = True
    st.session_state["user"] = dict(user)
    st.session_state.pop("auth_notice", None)


def end_session() -> None:
    st.session_state["authenticated"] = False
    st.session_state.pop("user", None)
    st.session_state.pop("auth_notice", None)


def current_user() -> dict[str, Any] | None:
    return st.session_state.get("user")


def is_admin() -> bool:
    user = current_user()
    if not user:
        return False
    if user.get("is_admin"):
        return True
    row = database.get_user(user["id"])
    return bool(row and row["is_admin"])


def current_vehicle() -> dict[str, Any] | None:
    """The car currently selected in the sidebar."""
    user = current_user()
    if not user:
        return None
    row = database.get_active_vehicle(user["id"])
    return dict(row) if row is not None else None


def all_vehicles() -> list[dict[str, Any]]:
    user = current_user()
    if not user:
        return []
    return [dict(row) for row in database.get_vehicles(user["id"])]


def select_vehicle(vehicle_id: int) -> None:
    user = current_user()
    if not user:
        return
    database.set_active_vehicle(user["id"], int(vehicle_id))


def current_vehicle_number() -> str | None:
    """Saved vehicle number used to tag new readings and predictions."""
    vehicle = current_vehicle()
    if not vehicle:
        return None
    return str(vehicle.get("vehicle_number") or "").strip() or None


def vehicle_label(vehicle: dict[str, Any] | None) -> str:
    """Short human-readable summary used in the sidebar and prediction page."""
    if not vehicle:
        return "No vehicle added yet"
    brand = str(vehicle.get("brand") or "").strip()
    model = str(vehicle.get("model") or "").strip()
    number = str(vehicle.get("vehicle_number") or "").strip()
    label = " ".join(part for part in (brand, model) if part) or "Your car"
    return f"{label} · {number}" if number else label
