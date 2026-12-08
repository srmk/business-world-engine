"""Authentication service managing registration, login, demo access, & sessions."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConflictError, UnauthorizedError
from backend.app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from backend.app.database.base import utc_now
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.domains.auth.models import PasswordResetRequest, UserAccount, UserSession
from backend.app.domains.auth.schemas import (
    AuthSessionResponse,
    AuthUserResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RegisterRequest,
)
from backend.app.domains.retailers.lookup import DEFAULT_RETAILER_CODE, resolve_retailer

logger = structlog.get_logger(__name__)

DEMO_USER_EMAIL = "demo@urbanstyle.in"


class AuthService:
    """Handles enterprise user accounts, UrbanStyle demo access, & JWT sessions."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def register_user(self, payload: RegisterRequest) -> AuthSessionResponse:
        """Create a new enterprise operator account and issue an authenticated session."""
        normalized_email = payload.email.strip().lower()
        existing = await self.session.scalar(
            select(UserAccount).where(UserAccount.email == normalized_email)
        )
        if existing is not None:
            raise ConflictError(
                message="An account with this business email already exists.",
                code="EMAIL_ALREADY_REGISTERED",
            )

        user = UserAccount(
            retailer_id=None,
            email=normalized_email,
            full_name=payload.full_name,
            company_name=payload.company_name,
            password_hash=hash_password(payload.password),
            role="owner",
            onboarding_completed=False,
            is_demo=False,
            is_active=True,
        )
        self.session.add(user)
        await self.session.flush()

        session_resp = await self._issue_session(user, remember_me=False)
        await self.session.commit()
        logger.info(
            "auth.user_registered",
            user_id=str(user.id),
            onboarding_completed=user.onboarding_completed,
        )
        return session_resp

    async def login_user(self, payload: LoginRequest) -> AuthSessionResponse:
        """Authenticate an operator by email & Argon2id password."""
        normalized_email = payload.email.strip().lower()
        user = await self.session.scalar(
            select(UserAccount).where(UserAccount.email == normalized_email)
        )
        if user is None or not user.is_active or not verify_password(
            payload.password, user.password_hash
        ):
            raise UnauthorizedError(
                message="Invalid email or password. Please check your credentials and try again."
            )

        session_resp = await self._issue_session(user, remember_me=payload.remember_me)
        await self.session.commit()
        logger.info("auth.user_logged_in", user_id=str(user.id), remember_me=payload.remember_me)
        return session_resp

    async def login_demo_urbanstyle(self) -> AuthSessionResponse:
        """Enter the preconfigured UrbanStyle demo environment with seeded retail data."""
        await seed_urbanstyle_data(self.session)
        retailer = await resolve_retailer(self.session, DEFAULT_RETAILER_CODE)

        demo_user = await self.session.scalar(
            select(UserAccount).where(UserAccount.email == DEMO_USER_EMAIL)
        )
        if demo_user is None:
            demo_user = UserAccount(
                retailer_id=retailer.id,
                email=DEMO_USER_EMAIL,
                full_name="UrbanStyle Demo Operator",
                company_name=retailer.name,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                role="demo_operator",
                onboarding_completed=True,
                is_demo=True,
                is_active=True,
            )
            self.session.add(demo_user)
            await self.session.flush()
        else:
            demo_user.retailer_id = retailer.id
            demo_user.onboarding_completed = True
            demo_user.is_demo = True
            demo_user.is_active = True

        session_resp = await self._issue_session(demo_user, remember_me=True)
        await self.session.commit()
        logger.info(
            "auth.demo_session_issued",
            user_id=str(demo_user.id),
            retailer_id=str(retailer.id),
        )
        return session_resp

    async def request_password_reset(
        self, payload: ForgotPasswordRequest
    ) -> ForgotPasswordResponse:
        """Record a hashed password reset request without leaking account existence."""
        normalized_email = payload.email.strip().lower()
        user = await self.session.scalar(
            select(UserAccount).where(UserAccount.email == normalized_email)
        )
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        req = PasswordResetRequest(
            user_id=user.id if user is not None else None,
            email=normalized_email,
            reset_token_hash=token_hash,
            expires_at=utc_now() + timedelta(minutes=30),
        )
        self.session.add(req)
        await self.session.commit()
        logger.info("auth.password_reset_requested", account_found=user is not None)
        return ForgotPasswordResponse(
            submitted=True,
            email=normalized_email,
            message=(
                f"If an account exists for {normalized_email}, password reset instructions "
                "have been generated."
            ),
        )

    async def get_current_user(self, bearer_token: str) -> AuthUserResponse:
        """Validate bearer JWT and ensure persisted session has not been revoked or expired."""
        claims = decode_access_token(self.settings, bearer_token)
        sess = await self.session.get(UserSession, claims.session_id)
        if sess is None or sess.revoked_at is not None:
            raise UnauthorizedError(message="Session has been revoked or expired.")
        exp = sess.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        if exp <= datetime.now(UTC):
            raise UnauthorizedError(message="Session has expired. Please sign in again.")

        user = await self.session.get(UserAccount, claims.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError(message="User account is inactive or unavailable.")
        return AuthUserResponse.model_validate(user)

    async def logout_session(self, bearer_token: str) -> None:
        """Revoke the active persisted UserSession cleanly."""
        claims = decode_access_token(self.settings, bearer_token)
        sess = await self.session.get(UserSession, claims.session_id)
        if sess is not None and sess.revoked_at is None:
            sess.revoked_at = utc_now()
            await self.session.commit()
        logger.info("auth.user_logged_out", session_id=str(claims.session_id))

    async def _issue_session(
        self, user: UserAccount, *, remember_me: bool
    ) -> AuthSessionResponse:
        now = datetime.now(UTC)
        lifetime = (
            timedelta(days=7)
            if remember_me
            else timedelta(minutes=self.settings.access_token_expire_minutes)
        )
        expires_at = now + lifetime
        tenant_id = user.retailer_id or uuid.UUID(int=0)

        sess = UserSession(
            user_id=user.id,
            retailer_id=user.retailer_id,
            remember_me=remember_me,
            expires_at=expires_at,
        )
        self.session.add(sess)
        await self.session.flush()

        token, _ = create_access_token(
            self.settings,
            user_id=user.id,
            session_id=sess.id,
            tenant_id=tenant_id,
        )
        redirect_to = "/" if user.onboarding_completed else "/onboarding"
        return AuthSessionResponse(
            access_token=token,
            token_type="bearer",
            expires_at=expires_at,
            redirect_to=redirect_to,
            user=AuthUserResponse.model_validate(user),
        )
