"""Repositories for user accounts and server-tracked sessions."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.identity.models import User, UserSession


class UserRepository:
    """Persistence operations for User records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        return self.session.scalar(select(User).where(User.email == normalized))

    def create(self, email: str, full_name: str, password_hash: str) -> User:
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            password_hash=password_hash,
            is_active=True,
        )
        self.session.add(user)
        self.session.flush()
        return user


class SessionRepository:
    """Persistence operations for UserSession token revocation."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        active_tenant_id: uuid.UUID,
        expires_at: datetime,
    ) -> UserSession:
        record = UserSession(
            id=session_id,
            user_id=user_id,
            active_tenant_id=active_tenant_id,
            expires_at=expires_at,
        )
        self.session.add(record)
        self.session.flush()
        return record

    def get_by_id(self, session_id: uuid.UUID) -> UserSession | None:
        return self.session.get(UserSession, session_id)

    def revoke(self, session_record: UserSession) -> None:
        session_record.revoked_at = utc_now()
        self.session.flush()
