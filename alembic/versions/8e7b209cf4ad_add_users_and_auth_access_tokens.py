"""Add users and auth access tokens.

Revision ID: 8e7b209cf4ad
Revises: c4e7a91b2d60
"""

import sqlalchemy as sa
from alembic import op

revision = "8e7b209cf4ad"
down_revision = "c4e7a91b2d60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("hashed_password", sa.String(1024), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_superuser", sa.Boolean(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
    )
    op.create_index(
        "ix_auth_users_email_lower", "auth_users", [sa.text("lower(email)")], unique=True
    )
    op.create_table(
        "auth_access_tokens",
        sa.Column("token", sa.String(43), primary_key=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index("ix_auth_access_tokens_created_at", "auth_access_tokens", ["created_at"])
    op.create_index("ix_auth_access_tokens_user_id", "auth_access_tokens", ["user_id"])


def downgrade() -> None:
    op.drop_table("auth_access_tokens")
    op.drop_table("auth_users")
