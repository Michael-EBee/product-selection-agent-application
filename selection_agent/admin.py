import re
from uuid import uuid4

from argon2 import PasswordHasher
from sqlalchemy import delete, func, select

from .db import Database
from .models import LoginSession, ScopeGrant, User

password_hasher = PasswordHasher()


def create_user(database: Database, username: str, password: str, role: str,
                scopes: list[str], is_test_owner: bool = False):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", username):
        raise ValueError("Username must contain 3-64 ASCII letters, digits, dots, underscores or hyphens")
    if not 12 <= len(password) <= 128:
        raise ValueError("Password length must be 12-128 characters")
    if role not in {"selector", "supervisor"} or not scopes or not set(scopes) <= {"formal", "test"}:
        raise ValueError("Invalid role or scope")
    if is_test_owner and "test" not in scopes:
        raise ValueError("A test owner requires test scope")
    password_hash = password_hasher.hash(password)
    with database.write() as session:
        if session.scalar(select(User).where(User.username == username)):
            raise ValueError("Username already exists")
        if session.scalar(select(func.count()).select_from(User)) >= 5:
            raise ValueError("The initial release supports at most five accounts")
        user = User(id=str(uuid4()), username=username, password_hash=password_hash,
                    role=role, is_test_owner=is_test_owner)
        session.add(user)
        session.flush()
        session.add_all(ScopeGrant(user_id=user.id, scope=scope) for scope in sorted(set(scopes)))
        return user.id


def configure_user(database: Database, username: str, role: str, scopes: list[str],
                   is_test_owner: bool, disabled: bool):
    if role not in {"selector", "supervisor"} or not scopes or not set(scopes) <= {"formal", "test"}:
        raise ValueError("Invalid role or scope")
    if is_test_owner and "test" not in scopes:
        raise ValueError("A test owner requires test scope")
    with database.write() as session:
        user = session.scalar(select(User).where(User.username == username))
        if user is None:
            raise ValueError("Unknown account")
        session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        session.execute(delete(ScopeGrant).where(ScopeGrant.user_id == user.id))
        user.role, user.is_test_owner, user.disabled = role, is_test_owner, disabled
        session.add_all(ScopeGrant(user_id=user.id, scope=scope) for scope in sorted(set(scopes)))
