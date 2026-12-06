"""User accounts and log-in sessions for the web app (nivaran/server.py).

Standard library only: SQLite for storage, scrypt for password hashes, random tokens for
sessions. Only hashes are stored, never a password or a session token itself.

    store = Accounts(path)
    user = store.sign_up("Asha", "asha@example.com", "a long password")
    token = store.log_in("asha@example.com", "a long password")
    store.user_for(token)   # -> User, or None once the token is unknown or expired
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

MIN_PASSWORD = 8
MAX_PASSWORD = 256
SESSION_DAYS = 14
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# scrypt cost: about 16 MB and a few tens of milliseconds per hash.
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


class AccountError(ValueError):
    """A sign-up or log-in that cannot go ahead; the message is safe to show the user."""


@dataclass(frozen=True)
class User:
    id: int
    name: str
    email: str
    created: float

    def public(self) -> dict:
        return {"name": self.name, "email": self.email}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, maxmem=64 * 1024 * 1024, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    fresh = hash_password(password, bytes.fromhex(salt)).split("$")[2]
    return hmac.compare_digest(fresh, digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# A real hash to compare against when the email is unknown, so a wrong email takes as long
# as a wrong password and does not reveal which accounts exist.
_DUMMY = hash_password(secrets.token_hex(8))


class Accounts:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password TEXT NOT NULL,
                    created REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires REAL NOT NULL
                );
                """
            )

    # -- accounts

    def sign_up(self, name: str, email: str, password: str) -> User:
        name = (name or "").strip()
        email = (email or "").strip().lower()
        if not name or len(name) > 80:
            raise AccountError("Enter your name (up to 80 characters).")
        if not EMAIL.match(email) or len(email) > 254:
            raise AccountError("Enter a valid email address.")
        if not (MIN_PASSWORD <= len(password or "") <= MAX_PASSWORD):
            raise AccountError(f"Use a password of at least {MIN_PASSWORD} characters.")
        hashed = hash_password(password)
        now = time.time()
        try:
            with self._lock, self._db:
                cur = self._db.execute(
                    "INSERT INTO users (name, email, password, created) VALUES (?, ?, ?, ?)",
                    (name, email, hashed, now),
                )
        except sqlite3.IntegrityError:
            raise AccountError(
                "An account with this email already exists. Log in instead."
            ) from None
        return User(cur.lastrowid, name, email, now)

    def log_in(self, email: str, password: str) -> str:
        """A new session token for a correct email and password."""
        email = (email or "").strip().lower()
        with self._lock:
            row = self._db.execute(
                "SELECT id, password FROM users WHERE email = ?", (email,)
            ).fetchone()
        stored = row[1] if row else _DUMMY
        ok = check_password(password or "", stored)
        if not (row and ok):
            raise AccountError("Wrong email or password.")
        return self._new_session(row[0])

    def _new_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock, self._db:
            self._db.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
            self._db.execute(
                "INSERT INTO sessions (token, user_id, expires) VALUES (?, ?, ?)",
                (_token_hash(token), user_id, time.time() + SESSION_DAYS * 86400),
            )
        return token

    # -- sessions

    def user_for(self, token: str | None) -> User | None:
        if not token:
            return None
        with self._lock:
            row = self._db.execute(
                "SELECT u.id, u.name, u.email, u.created FROM sessions s "
                "JOIN users u ON u.id = s.user_id WHERE s.token = ? AND s.expires > ?",
                (_token_hash(token), time.time()),
            ).fetchone()
        return User(*row) if row else None

    def log_out(self, token: str | None) -> None:
        if token:
            with self._lock, self._db:
                self._db.execute("DELETE FROM sessions WHERE token = ?", (_token_hash(token),))

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
