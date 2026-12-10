"""Store indexed BM25 terms for each document chunk."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "e34bc29d7a61"
down_revision = "b1f56c3907ea"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_chunks",
        sa.Column(
            "search_terms",
            ARRAY(sa.Text),
            sa.Computed(
                "array_remove(regexp_split_to_array(lower(content), '[^[:alnum:]_]+'), '')",
                persisted=True,
            ),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_document_chunks_search_terms",
        "document_chunks",
        ["search_terms"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_search_terms", table_name="document_chunks")
    op.drop_column("document_chunks", "search_terms")
