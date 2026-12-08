"""Bring databases that ran the original auth migration to the auth_users name.

Revision ID: b1f56c3907ea
Revises: 8e7b209cf4ad
"""

from alembic import op

revision = "b1f56c3907ea"
down_revision = "8e7b209cf4ad"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF to_regclass('auth_users') IS NULL THEN
                IF to_regclass('ix_users_email_lower') IS NULL OR NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE contype = 'f'
                      AND conrelid = to_regclass('auth_access_tokens')
                      AND confrelid = to_regclass('users')
                ) THEN
                    RAISE EXCEPTION 'Could not identify the original RAG auth user table';
                END IF;

                ALTER TABLE users RENAME TO auth_users;
                ALTER TABLE auth_users RENAME CONSTRAINT users_pkey TO auth_users_pkey;
                ALTER INDEX ix_users_email_lower RENAME TO ix_auth_users_email_lower;
            END IF;
        END;
        $$
        """
    )


def downgrade() -> None:
    # The revised parent migration also uses auth_users.
    pass
