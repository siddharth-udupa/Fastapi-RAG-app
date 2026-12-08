from fastapi import APIRouter, Depends, Response

from app.core.auth import (
    auth_backend,
    bearer_users,
    cookie_backend,
    cookie_users,
    current_active_user,
    current_browser_user,
    require_session_header,
)
from app.models.user import User
from app.schemas.user import UserCreate, UserRead

router = APIRouter()
router.include_router(bearer_users.get_register_router(UserRead, UserCreate))
router.include_router(bearer_users.get_auth_router(auth_backend))
router.include_router(
    cookie_users.get_auth_router(cookie_backend),
    prefix="/session",
    dependencies=[Depends(require_session_header)],
)


@router.get("/me", response_model=UserRead)
async def read_current_user(user: User = Depends(current_active_user)) -> User:
    return user


@router.get("/session/me", response_model=UserRead)
async def read_browser_user(
    response: Response,
    user: User = Depends(current_browser_user),
) -> User:
    response.headers["Cache-Control"] = "no-store"
    return user
