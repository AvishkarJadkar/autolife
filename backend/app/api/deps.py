"""Request-scoped dependencies: settings, DB, current user."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AuthenticationError
from app.core.mailer import Mailer, get_mailer_for
from app.core.rate_limit import client_ip
from app.db.rls import act_as_system, act_as_user
from app.db.session import get_db
from app.models import Session, User
from app.services.auth import AuthService, ClientInfo
from app.services.context import UserContext

DB = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_mailer(settings: AppSettings) -> Mailer:
    return get_mailer_for(settings)


MailerDep = Annotated[Mailer, Depends(get_mailer)]


def get_client_info(request: Request) -> ClientInfo:
    return ClientInfo(ip_address=client_ip(request), user_agent=request.headers.get("user-agent"))


Client = Annotated[ClientInfo, Depends(get_client_info)]


@dataclass
class AuthContext:
    user: User
    session: Session


async def get_auth_context(request: Request, db: DB, settings: AppSettings) -> AuthContext:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise AuthenticationError("Not signed in")
    # The cookie lookup happens before we know who this is; then the request works as them.
    await act_as_system(db)
    resolved = await AuthService(db, settings).resolve(token)
    if resolved is None:
        raise AuthenticationError("Your session has expired. Please sign in again.")
    user, session = resolved
    await act_as_user(db, user.id)
    return AuthContext(user=user, session=session)


Auth = Annotated[AuthContext, Depends(get_auth_context)]


def get_user_context(auth: Auth) -> UserContext:
    return UserContext(user_id=auth.user.id, timezone=auth.user.profile.timezone, actor="user")


Ctx = Annotated[UserContext, Depends(get_user_context)]
