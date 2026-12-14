import secrets
import uuid

from fastapi import APIRouter, Request, Response

from app.api.deps import DB, AppSettings, Auth, Client
from app.core.config import Settings
from app.core.middleware import set_csrf_cookie
from app.core.rate_limit import enforce_rate_limit
from app.db.rls import act_as_system
from app.schemas.auth import (
    ChangePasswordRequest,
    CsrfResponse,
    LoginRequest,
    SignupRequest,
    VerifyEmailRequest,
)
from app.schemas.common import OkResponse
from app.schemas.user import SessionOut, UserOut
from app.services.auth import AuthService
from app.services.email_notifications import verify_token
from app.services.users import serialize_user

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_days * 24 * 3600,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/")


@router.get("/csrf", response_model=CsrfResponse)
async def csrf(request: Request, response: Response, settings: AppSettings) -> CsrfResponse:
    """Returns the CSRF token, issuing one if the browser has none yet."""
    token = request.cookies.get(settings.csrf_cookie_name) or secrets.token_urlsafe(32)
    set_csrf_cookie(response, token, settings)
    return CsrfResponse(csrf_token=token)


@router.post("/signup", response_model=UserOut, status_code=201)
async def signup(
    body: SignupRequest, response: Response, db: DB, settings: AppSettings, client: Client
) -> UserOut:
    await enforce_rate_limit(f"signup:ip:{client.ip_address}", settings.rate_limit_auth_per_minute)
    await act_as_system(db)  # no user yet: checks the address across all accounts
    user, issued = await AuthService(db, settings).signup(
        email=body.email,
        password=body.password,
        display_name=body.display_name,
        timezone=body.timezone,
        client=client,
    )
    _set_session_cookie(response, issued.token, settings)
    return serialize_user(user, settings)


@router.post("/login", response_model=UserOut)
async def login(
    body: LoginRequest, response: Response, db: DB, settings: AppSettings, client: Client
) -> UserOut:
    limit = settings.rate_limit_auth_per_minute
    await act_as_system(db)  # no user yet: looks the account up by email
    await enforce_rate_limit(f"login:ip:{client.ip_address}", limit * 3)
    await enforce_rate_limit(f"login:email:{body.email.lower()}", limit)
    user, issued = await AuthService(db, settings).login(
        email=body.email, password=body.password, client=client
    )
    _set_session_cookie(response, issued.token, settings)
    return serialize_user(user, settings)


@router.post("/logout", response_model=OkResponse)
async def logout(auth: Auth, response: Response, db: DB, settings: AppSettings) -> OkResponse:
    await AuthService(db, settings).logout(auth.session)
    _clear_session_cookie(response, settings)
    return OkResponse()


@router.get("/me", response_model=UserOut)
async def me(auth: Auth, settings: AppSettings) -> UserOut:
    return serialize_user(auth.user, settings)


@router.post("/change-password", response_model=OkResponse)
async def change_password(
    body: ChangePasswordRequest, auth: Auth, db: DB, settings: AppSettings, client: Client
) -> OkResponse:
    await enforce_rate_limit(f"pwchange:user:{auth.user.id}", settings.rate_limit_auth_per_minute)
    await AuthService(db, settings).change_password(
        auth.user,
        auth.session,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return OkResponse()


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(auth: Auth, db: DB, settings: AppSettings) -> list[SessionOut]:
    sessions = await AuthService(db, settings).list_sessions(auth.user.id)
    return [
        SessionOut.model_validate(s).model_copy(update={"current": s.id == auth.session.id})
        for s in sessions
    ]


@router.delete("/sessions/{session_id}", response_model=OkResponse)
async def revoke_session(
    session_id: uuid.UUID, auth: Auth, db: DB, settings: AppSettings, response: Response
) -> OkResponse:
    await AuthService(db, settings).revoke_session(auth.user.id, session_id)
    if session_id == auth.session.id:
        _clear_session_cookie(response, settings)
    return OkResponse()


@router.post("/sessions/revoke-others", response_model=OkResponse)
async def revoke_other_sessions(auth: Auth, db: DB, settings: AppSettings) -> OkResponse:
    await AuthService(db, settings).revoke_other_sessions(auth.user.id, auth.session.id)
    return OkResponse()


@router.post("/verify-email", response_model=OkResponse)
async def verify_email(
    body: VerifyEmailRequest, db: DB, settings: AppSettings, client: Client
) -> OkResponse:
    """Confirms an address from the link in a verification email. Works signed in or out:
    the signed link itself is the proof."""
    await enforce_rate_limit(f"verify-email:ip:{client.ip_address}", 20)
    await act_as_system(db)  # the signed link, not a session, says who this is
    await verify_token(db, body.token, settings)
    return OkResponse()
