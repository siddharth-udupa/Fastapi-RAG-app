from fastapi import APIRouter, Depends

from app.core.auth import auth_backend, current_active_user, fastapi_users
from app.models.user import User
from app.schemas.user import UserCreate, UserRead

router = APIRouter()
router.include_router(fastapi_users.get_register_router(UserRead, UserCreate))
router.include_router(fastapi_users.get_auth_router(auth_backend))


@router.get("/me", response_model=UserRead)
async def read_current_user(user: User = Depends(current_active_user)) -> User:
    return user
