from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import Depends
from fastapi_users import BaseUserManager, FastAPIUsers, UUIDIDMixin, exceptions
from fastapi_users.authentication import AuthenticationBackend, BearerTransport
from fastapi_users.authentication.strategy.db import DatabaseStrategy
from fastapi_users.db import SQLAlchemyUserDatabase
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyAccessTokenDatabase
from psycopg.errors import UniqueViolation
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.models.user import AccessToken, User
from app.schemas.user import UserCreate

# Use the same PostgreSQL database as the synchronous RAG pipeline.
auth_engine = create_async_engine(
    make_url(settings.DATABASE_URL).set(drivername="postgresql+psycopg"),
    pool_pre_ping=True,
)
AuthSession = async_sessionmaker(auth_engine, expire_on_commit=False)


async def get_auth_session() -> AsyncIterator[AsyncSession]:
    async with AuthSession() as session:
        yield session


class UserDatabase(SQLAlchemyUserDatabase[User, UUID]):
    async def create(self, create_dict: dict[str, Any]) -> User:
        try:
            return await super().create(create_dict)
        except IntegrityError as exc:
            await self.session.rollback()
            if (
                isinstance(exc.orig, UniqueViolation)
                and exc.orig.diag.constraint_name == "ix_users_email_lower"
            ):
                raise exceptions.UserAlreadyExists() from exc
            raise


class UserManager(UUIDIDMixin, BaseUserManager[User, UUID]):
    async def validate_password(self, password: str, user: UserCreate | User) -> None:
        if not 12 <= len(password) <= 128:
            raise exceptions.InvalidPasswordException(
                reason="Password must be between 12 and 128 characters."
            )


async def get_user_manager(
    session: AsyncSession = Depends(get_auth_session, scope="function"),
) -> UserManager:
    return UserManager(UserDatabase(session, User))


async def get_token_strategy(
    session: AsyncSession = Depends(get_auth_session, scope="function"),
) -> DatabaseStrategy:
    return DatabaseStrategy(
        SQLAlchemyAccessTokenDatabase(session, AccessToken), lifetime_seconds=3600
    )


auth_backend = AuthenticationBackend(
    name="bearer",
    transport=BearerTransport(tokenUrl="/api/v1/auth/login"),
    get_strategy=get_token_strategy,
)
fastapi_users = FastAPIUsers[User, UUID](get_user_manager, [auth_backend])
current_active_user = fastapi_users.current_user(active=True)
