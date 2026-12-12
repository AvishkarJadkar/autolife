from typing import Literal

from fastapi import APIRouter, Response

from app.api.deps import DB, AppSettings, Auth
from app.repositories.activity import ActivityRepository
from app.schemas.auth import DeleteAccountRequest
from app.schemas.common import OkResponse
from app.schemas.user import ActivityOut, PreferencesUpdate, ProfileUpdate, UserOut
from app.services.users import UserService, serialize_user

router = APIRouter(prefix="/me", tags=["me"])


@router.patch("/profile", response_model=UserOut)
async def update_profile(body: ProfileUpdate, auth: Auth, db: DB) -> UserOut:
    user = await UserService(db).update_profile(auth.user, body)
    return serialize_user(user)


@router.patch("/preferences", response_model=UserOut)
async def update_preferences(body: PreferencesUpdate, auth: Auth, db: DB) -> UserOut:
    user = await UserService(db).update_preferences(auth.user, body)
    return serialize_user(user)


@router.post("/onboarding/complete", response_model=UserOut)
async def complete_onboarding(auth: Auth, db: DB) -> UserOut:
    user = await UserService(db).complete_onboarding(auth.user)
    return serialize_user(user)


@router.get("/activity", response_model=list[ActivityOut])
async def activity(
    auth: Auth, db: DB, scope: Literal["all", "security"] = "all"
) -> list[ActivityOut]:
    rows = await ActivityRepository(db).list_for_user(auth.user.id, limit=50, scope=scope)
    return [ActivityOut.model_validate(r) for r in rows]


@router.delete("", response_model=OkResponse)
async def delete_account(
    body: DeleteAccountRequest, auth: Auth, db: DB, settings: AppSettings, response: Response
) -> OkResponse:
    await UserService(db).delete_account(auth.user, password=body.password, confirm=body.confirm)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return OkResponse()
