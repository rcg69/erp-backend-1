import logging
import os

from sqlalchemy import text
from sqlalchemy.orm import Session

from services.password_service import hash_password


logger = logging.getLogger(__name__)

BOOTSTRAP_ADMIN_EMAIL = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@gmail.com").strip().lower()
BOOTSTRAP_ADMIN_USERNAME = os.getenv("BOOTSTRAP_ADMIN_USERNAME", "admin").strip()
BOOTSTRAP_ADMIN_PASSWORD = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "ram123")
_BOOTSTRAP_LOCK_ID = 741852963


def ensure_bootstrap_admin(db: Session) -> bool:
    """Create the initial admin only when the database has no user accounts."""
    try:
        # Serialize workers starting against the same fresh database.
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _BOOTSTRAP_LOCK_ID},
        )

        has_users = db.execute(
            text("SELECT EXISTS (SELECT 1 FROM users)")
        ).scalar()
        if has_users:
            db.commit()
            return False

        role = db.execute(
            text("SELECT role_id FROM roles WHERE lower(role_name) = 'admin' LIMIT 1")
        ).mappings().first()
        if not role:
            raise RuntimeError("Cannot bootstrap admin: admin role is missing")
        if not BOOTSTRAP_ADMIN_EMAIL or not BOOTSTRAP_ADMIN_USERNAME or not BOOTSTRAP_ADMIN_PASSWORD:
            raise RuntimeError("Bootstrap admin email, username, and password must be configured")

        user_id = db.execute(
            text(
                """
                INSERT INTO users (email, username, password_hash, role_id, is_active)
                VALUES (:email, :username, :password_hash, :role_id, TRUE)
                RETURNING id
                """
            ),
            {
                "email": BOOTSTRAP_ADMIN_EMAIL,
                "username": BOOTSTRAP_ADMIN_USERNAME,
                "password_hash": hash_password(BOOTSTRAP_ADMIN_PASSWORD),
                "role_id": role["role_id"],
            },
        ).scalar_one()
        db.execute(
            text(
                """
                INSERT INTO user_details (user_id)
                VALUES (:user_id)
                ON CONFLICT (user_id) DO NOTHING
                """
            ),
            {"user_id": user_id},
        )
        db.commit()
        logger.warning(
            "Created initial admin account %s. Change its bootstrap password after first sign-in.",
            BOOTSTRAP_ADMIN_EMAIL,
        )
        return True
    except Exception:
        db.rollback()
        raise
