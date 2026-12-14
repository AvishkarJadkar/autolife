from typing import Literal

from fastapi import APIRouter, Response

from app.api.deps import DB, AppSettings, Auth, Ctx, MailerDep
from app.core.rate_limit import enforce_rate_limit
from app.core.timeutil import utcnow
from app.repositories.activity import ActivityRepository
from app.schemas.auth import DeleteAccountRequest
from app.schemas.common import OkResponse
from app.schemas.user import ActivityOut, PreferencesUpdate, ProfileUpdate, UserOut
from app.services.context import record
from app.services.email_notifications import send_verification
from app.services.export import build_export
from app.services.users import UserService, serialize_user

router = APIRouter(prefix="/me", tags=["me"])


@router.patch("/profile", response_model=UserOut)
async def update_profile(body: ProfileUpdate, auth: Auth, db: DB, settings: AppSettings) -> UserOut:
    user = await UserService(db).update_profile(auth.user, body)
    return serialize_user(user, settings)


@router.patch("/preferences", response_model=UserOut)
async def update_preferences(
    body: PreferencesUpdate, auth: Auth, db: DB, settings: AppSettings
) -> UserOut:
    user = await UserService(db).update_preferences(
        auth.user, body, email_available=settings.smtp_configured
    )
    return serialize_user(user, settings)


@router.post("/onboarding/complete", response_model=UserOut)
async def complete_onboarding(auth: Auth, db: DB, settings: AppSettings) -> UserOut:
    user = await UserService(db).complete_onboarding(auth.user)
    return serialize_user(user, settings)


@router.post("/email/verification", response_model=OkResponse)
async def send_email_verification(
    auth: Auth, db: DB, settings: AppSettings, mailer: MailerDep
) -> OkResponse:
    """Emails a link that confirms the account's address (needed for email notifications)."""
    await enforce_rate_limit(f"verify-send:{auth.user.id}", 3, 3600)
    await send_verification(db, auth.user, settings, mailer)
    return OkResponse()


@router.get("/activity", response_model=list[ActivityOut])
async def activity(
    auth: Auth, db: DB, scope: Literal["all", "security"] = "all"
) -> list[ActivityOut]:
    rows = await ActivityRepository(db).list_for_user(auth.user.id, limit=50, scope=scope)
    return [ActivityOut.model_validate(r) for r in rows]


@router.get(
    "/export",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "ZIP of your data"}},
)
async def export_data(ctx: Ctx, db: DB) -> Response:
    """Everything Autolife stores about you, as a ZIP of JSON files (secrets excluded)."""
    await enforce_rate_limit(f"export:{ctx.user_id}", 5, 3600)
    content, counts = await build_export(db, ctx.user_id)
    await record(db, ctx, "account.exported", data={"rows": sum(counts.values())})
    filename = f"autolife-export-{utcnow():%Y-%m-%d}.zip"
    return Response(
        content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.delete("", response_model=OkResponse)
async def delete_account(
    body: DeleteAccountRequest, auth: Auth, db: DB, settings: AppSettings, response: Response
) -> OkResponse:
    await UserService(db).delete_account(auth.user, password=body.password, confirm=body.confirm)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return OkResponse()
