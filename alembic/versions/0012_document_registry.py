"""Phase 17 - Document metadata registry.

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    # ============================================
    # LOGICAL DOCUMENTS
    # ============================================

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "archived_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.CheckConstraint(
            "length(trim(title)) > 0",
            name=op.f("ck_documents_title"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'archived')",
            name=op.f("ck_documents_status"),
        ),
        sa.CheckConstraint(
            "(status = 'archived' AND archived_at IS NOT NULL) OR "
            "(status = 'active' AND archived_at IS NULL)",
            name=op.f("ck_documents_archive_state"),
        ),
    )

    op.create_index(
        "ix_documents_status_title",
        "documents",
        ["status", "title"],
    )

    # ============================================
    # DOCUMENT VERSIONS
    # ============================================

    op.create_table(
        "document_versions",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey(
                "documents.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "supersedes_id",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "title",
            sa.String(300),
            nullable=False,
        ),
        sa.Column(
            "author",
            sa.String(300),
            nullable=True,
        ),
        sa.Column(
            "publisher",
            sa.String(300),
            nullable=True,
        ),
        sa.Column(
            "edition",
            sa.String(100),
            nullable=True,
        ),
        sa.Column(
            "jurisdiction",
            sa.String(200),
            nullable=True,
        ),
        sa.Column(
            "effective_date",
            sa.Date(),
            nullable=True,
        ),
        sa.Column(
            "review_date",
            sa.Date(),
            nullable=True,
        ),
        sa.Column(
            "source_reference",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "document_id",
            "version",
            name="uq_doc_versions_number",
        ),
        sa.UniqueConstraint(
            "document_id",
            "id",
            name="uq_doc_versions_document_id",
        ),
        sa.UniqueConstraint(
            "document_id",
            "supersedes_id",
            name="uq_doc_versions_parent",
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "supersedes_id"],
            [
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="fk_doc_versions_parent",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_document_versions_version_positive"),
        ),
        sa.CheckConstraint(
            "(version = 1 AND supersedes_id IS NULL) OR "
            "(version > 1 AND supersedes_id IS NOT NULL "
            "AND supersedes_id <> id)",
            name=op.f("ck_document_versions_version_lineage"),
        ),
        sa.CheckConstraint(
            "length(trim(title)) > 0",
            name=op.f("ck_document_versions_title"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', "
            "'published', 'superseded', 'revoked')",
            name=op.f("ck_document_versions_status"),
        ),
    )

    op.create_index(
        "ix_document_versions_document_status",
        "document_versions",
        ["document_id", "status"],
    )

    # ============================================
    # POSTGRESQL IMMUTABILITY AND SECURITY
    # ============================================

    if op.get_context().dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION protect_document_version()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN

                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION
                        'Document versions cannot be deleted';

                ELSIF TG_OP = 'INSERT' THEN

                    IF NEW.status <> 'draft' THEN
                        RAISE EXCEPTION
                            'New versions must be drafts';
                    END IF;

                    IF NEW.version > 1 AND NOT EXISTS (
                        SELECT 1
                        FROM document_versions
                        WHERE id = NEW.supersedes_id
                          AND document_id = NEW.document_id
                          AND version = NEW.version - 1
                          AND status = 'superseded'
                    ) THEN
                        RAISE EXCEPTION
                            'Invalid document version lineage';
                    END IF;

                    RETURN NEW;
                END IF;

                IF (to_jsonb(NEW) - 'status')
                    IS DISTINCT FROM
                   (to_jsonb(OLD) - 'status')
                THEN
                    RAISE EXCEPTION
                        'Document metadata versions are immutable';
                END IF;

                IF NEW.status IS DISTINCT FROM OLD.status
                   AND NOT (
                       OLD.status = 'draft'
                       AND NEW.status = 'superseded'
                   )
                THEN
                    RAISE EXCEPTION
                        'Unsupported Phase 17 lifecycle transition';
                END IF;

                RETURN NEW;

            END;
            $$;
        """)

        op.execute("""
            CREATE TRIGGER trg_protect_document_version
            BEFORE INSERT OR UPDATE OR DELETE
            ON document_versions
            FOR EACH ROW
            EXECUTE FUNCTION protect_document_version();
        """)

        # Prevent unrestricted public access through
        # the Supabase database API.

        op.execute("""
            ALTER TABLE documents
            ENABLE ROW LEVEL SECURITY;
        """)

        op.execute("""
            ALTER TABLE document_versions
            ENABLE ROW LEVEL SECURITY;
        """)


def downgrade() -> None:

    if op.get_context().dialect.name == "postgresql":
        op.execute("""
            DROP TRIGGER trg_protect_document_version
            ON document_versions;
        """)

        op.execute("""
            DROP FUNCTION protect_document_version();
        """)

    op.drop_index(
        "ix_document_versions_document_status",
        table_name="document_versions",
    )

    op.drop_table("document_versions")

    op.drop_index(
        "ix_documents_status_title",
        table_name="documents",
    )

    op.drop_table("documents")
