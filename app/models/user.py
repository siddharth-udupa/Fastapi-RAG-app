from uuid import UUID

from fastapi_users.db import SQLAlchemyBaseUserTableUUID
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTable
from sqlalchemy import ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class User(SQLAlchemyBaseUserTableUUID, Base):
    __tablename__ = "auth_users"

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    __table_args__ = (Index("ix_auth_users_email_lower", func.lower(email), unique=True),)


class AccessToken(SQLAlchemyBaseAccessTokenTable[UUID], Base):
    __tablename__ = "auth_access_tokens"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
