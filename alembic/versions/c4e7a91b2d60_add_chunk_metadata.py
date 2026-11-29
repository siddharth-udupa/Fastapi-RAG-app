"""add chunk metadata column

Revision ID: c4e7a91b2d60
Revises: 2f8c1a4b9d10
Create Date: 2026-11-28

Each chunk now carries metadata (source, file type, page/slide/sheet, index)
alongside its embedding. Existing chunks get an empty JSON object.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4e7a91b2d60"
down_revision: Union[str, Sequence[str], None] = "2f8c1a4b9d10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "document_chunks",
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("document_chunks", "metadata")
