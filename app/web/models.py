"""
models.py - Portal user accounts for Integrity Fabric web portal

Each portal login maps to ONE PERSON's own on-chain identity (their
LOCAL_KEYSTORE_DIR, their eth address). This preserves the non-repudiation
guarantee from the CLI/governance layer: logging in as "Sahal Shaikh" and
submitting evidence signs the resulting transaction with Sahal's own key,
not a shared portal service account.

The portal user's password is ONLY used to authenticate into the web
session - it never touches the keystore passphrase, which stays in
keystores/passphrase.txt (or a per-person override) exactly as the CLI
already uses it.

Storage: a small SQLite file (portal_users.db) at the repo root. This is
intentionally simple - it holds login credentials + keystore mappings
only, never any evidence data (that lives entirely on-chain/IPFS).
"""

import sqlite3
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

DB_PATH = Path(__file__).parent.parent.parent / 'portal_users.db'

SCHEMA = """
CREATE TABLE IF NOT EXISTS portal_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    eth_address TEXT NOT NULL,
    keystore_dir TEXT NOT NULL,
    passphrase_file TEXT,
    role_label TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS password_reset_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    requested_at TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_by_username TEXT,
    resolved_at TEXT
);
"""


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    # Lightweight migration for DBs created before must_change_password existed.
    try:
        conn.execute("ALTER TABLE portal_users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    except sqlite3.OperationalError:
        pass  # column already exists
    return conn


def init_db():
    """Create the portal_users table if it doesn't exist yet."""
    conn = get_db()
    conn.commit()
    conn.close()


@dataclass
class PortalUser(UserMixin):
    """
    Flask-Login-compatible wrapper around a portal_users row.

    role_label is a DISPLAY/navigation hint only (e.g. "Investigator",
    "Chief", "Department Admin - Police", "Judge"). It is NOT the source
    of truth for permissions - every real permission check happens
    on-chain via the smart contract's own modifiers (onlyChief,
    onlyWhitelisted, etc.), exactly like the CLI. A portal user could
    have a stale/wrong role_label and the contract would still correctly
    reject an unauthorized action; role_label only decides what buttons
    and pages this person sees.
    """
    id: int
    username: str
    password_hash: str
    full_name: str
    eth_address: str
    keystore_dir: str
    passphrase_file: Optional[str]
    role_label: str
    is_active_flag: bool
    must_change_password: bool = False

    def get_id(self) -> str:
        return str(self.id)

    @property
    def is_active(self) -> bool:
        return self.is_active_flag

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def _from_row(row: sqlite3.Row) -> 'PortalUser':
        return PortalUser(
            id=row['id'],
            username=row['username'],
            password_hash=row['password_hash'],
            full_name=row['full_name'],
            eth_address=row['eth_address'],
            keystore_dir=row['keystore_dir'],
            passphrase_file=row['passphrase_file'],
            role_label=row['role_label'],
            is_active_flag=bool(row['is_active']),
            must_change_password=bool(row['must_change_password']),
        )

    @staticmethod
    def get_by_id(user_id) -> Optional['PortalUser']:
        conn = get_db()
        row = conn.execute(
            "SELECT * FROM portal_users WHERE id = ?", (user_id,)
        ).fetchone()
        conn.close()
        return PortalUser._from_row(row) if row else None

    @staticmethod
    def get_by_username(username: str) -> Optional['PortalUser']:
        conn = get_db()
        row = conn.execute(
            "SELECT * FROM portal_users WHERE username = ? COLLATE NOCASE", (username,)
        ).fetchone()
        conn.close()
        return PortalUser._from_row(row) if row else None

    @staticmethod
    def create(
        username: str,
        password: str,
        full_name: str,
        eth_address: str,
        keystore_dir: str,
        role_label: str,
        passphrase_file: Optional[str] = None,
        must_change_password: bool = False,
    ) -> 'PortalUser':
        conn = get_db()
        cur = conn.execute(
            """INSERT INTO portal_users
               (username, password_hash, full_name, eth_address, keystore_dir, passphrase_file, role_label, must_change_password)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                username,
                generate_password_hash(password),
                full_name,
                eth_address,
                keystore_dir,
                passphrase_file,
                role_label,
                1 if must_change_password else 0,
            ),
        )
        conn.commit()
        new_id = cur.lastrowid
        conn.close()
        return PortalUser.get_by_id(new_id)

    @staticmethod
    def list_all():
        conn = get_db()
        rows = conn.execute("SELECT * FROM portal_users ORDER BY full_name").fetchall()
        conn.close()
        return [PortalUser._from_row(r) for r in rows]

    def set_active(self, active: bool):
        conn = get_db()
        conn.execute(
            "UPDATE portal_users SET is_active = ? WHERE id = ?",
            (1 if active else 0, self.id),
        )
        conn.commit()
        conn.close()
        self.is_active_flag = active

    def set_password(self, new_password: str, force_change: bool = False):
        """Reset this user's portal login password (does NOT touch their
        keystore passphrase - that's a separate secret used only for
        signing, unaffected by this).

        force_change=True marks the account so the NEXT login must go
        through /change-password before reaching anything else - used for
        temporary passwords issued at whitelist time or by reset approval.
        force_change=False (the default, used for a voluntary self-service
        change) clears that flag.
        """
        new_hash = generate_password_hash(new_password)
        conn = get_db()
        conn.execute(
            "UPDATE portal_users SET password_hash = ?, must_change_password = ? WHERE id = ?",
            (new_hash, 1 if force_change else 0, self.id),
        )
        conn.commit()
        conn.close()
        self.password_hash = new_hash
        self.must_change_password = force_change


class PasswordResetRequest:
    """
    A pending 'I forgot my password' request. Resolution requires an
    approver with the correct on-chain scope (see utils.can_approve_reset_for) -
    approving generates and displays a brand-new temporary password ONCE;
    it must be relayed to the requester out-of-band (in person / verbally),
    exactly like the initial provisioning password.
    """

    @staticmethod
    def create(user_id: int) -> int:
        conn = get_db()
        # Only one active pending request per user at a time.
        existing = conn.execute(
            "SELECT id FROM password_reset_requests WHERE user_id = ? AND status = 'pending'",
            (user_id,),
        ).fetchone()
        if existing:
            conn.close()
            return existing['id']
        cur = conn.execute(
            "INSERT INTO password_reset_requests (user_id) VALUES (?)", (user_id,)
        )
        conn.commit()
        new_id = cur.lastrowid
        conn.close()
        return new_id

    @staticmethod
    def list_pending():
        conn = get_db()
        rows = conn.execute(
            """SELECT r.id as request_id, r.requested_at, u.*
               FROM password_reset_requests r
               JOIN portal_users u ON u.id = r.user_id
               WHERE r.status = 'pending'
               ORDER BY r.requested_at ASC"""
        ).fetchall()
        conn.close()
        return rows

    @staticmethod
    def resolve(request_id: int, resolved_by_username: str, new_password: str):
        conn = get_db()
        row = conn.execute(
            "SELECT user_id FROM password_reset_requests WHERE id = ? AND status = 'pending'",
            (request_id,),
        ).fetchone()
        if not row:
            conn.close()
            raise ValueError("Request not found or already resolved.")
        user = PortalUser.get_by_id(row['user_id'])
        user.set_password(new_password, force_change=True)
        conn.execute(
            """UPDATE password_reset_requests
               SET status = 'approved', resolved_by_username = ?, resolved_at = datetime('now')
               WHERE id = ?""",
            (resolved_by_username, request_id),
        )
        conn.commit()
        conn.close()
        return user
