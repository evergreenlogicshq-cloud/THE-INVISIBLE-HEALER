"""Phase 13 health issue product relationships.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "health_issue_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("health_issue_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(30), nullable=False),
        sa.Column("direction", sa.String(30), nullable=False),
        sa.Column("intended_use", sa.Text(), nullable=False),
        sa.Column("region", sa.String(100), nullable=False),
        sa.Column("formulation", sa.String(250), nullable=False),
        sa.Column("applicability", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("source_reference", sa.Text(), nullable=False),
        sa.Column("evidence_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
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
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "retired_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_health_issue_products"),
        ),
        sa.ForeignKeyConstraint(
            ["health_issue_id"],
            ["health_issues.concept_id"],
            name=op.f("fk_health_issue_products_health_issue_id_health_issues"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.concept_id"],
            name=op.f("fk_health_issue_products_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "health_issue_id",
            "product_id",
            "relationship_type",
            "region",
            "formulation",
            name="uq_health_issue_products_scope",
        ),
        sa.CheckConstraint(
            "relationship_type IN ('intended_use', 'conditional', 'not_recommended')",
            name=op.f("ck_health_issue_products_relationship_type"),
        ),
        sa.CheckConstraint(
            "direction = 'health_issue_to_product'",
            name=op.f("ck_health_issue_products_relationship_direction"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'retired')",
            name=op.f("ck_health_issue_products_relationship_status"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_health_issue_products_relationship_version"),
        ),
        sa.CheckConstraint(
            "length(trim(intended_use)) > 0",
            name=op.f("ck_health_issue_products_relationship_intended_use"),
        ),
        sa.CheckConstraint(
            "length(trim(region)) > 0",
            name=op.f("ck_health_issue_products_relationship_region"),
        ),
        sa.CheckConstraint(
            "length(trim(formulation)) > 0",
            name=op.f("ck_health_issue_products_relationship_formulation"),
        ),
        sa.CheckConstraint(
            "length(trim(applicability)) > 0",
            name=op.f("ck_health_issue_products_relationship_context"),
        ),
        sa.CheckConstraint(
            "length(trim(source_reference)) > 0",
            name=op.f("ck_health_issue_products_relationship_source"),
        ),
        sa.CheckConstraint(
            "relationship_type = 'intended_use' OR "
            "(limitations IS NOT NULL "
            "AND length(trim(limitations)) > 0)",
            name=op.f("ck_health_issue_products_relationship_limitations"),
        ),
        sa.CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND review_notes IS NOT NULL "
            "AND length(trim(review_notes)) > 0)",
            name=op.f("ck_health_issue_products_relationship_approval"),
        ),
    )

    op.create_index(
        "ix_health_issue_products_health_issue_status",
        "health_issue_products",
        ["health_issue_id", "status"],
    )

    op.create_index(
        "ix_health_issue_products_product_status",
        "health_issue_products",
        ["product_id", "status"],
    )

    op.create_index(
        "ix_health_issue_products_status",
        "health_issue_products",
        ["status"],
    )

    op.create_index(
        "ix_health_issue_products_type_status",
        "health_issue_products",
        ["relationship_type", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_health_issue_products_type_status",
        table_name="health_issue_products",
    )

    op.drop_index(
        "ix_health_issue_products_status",
        table_name="health_issue_products",
    )

    op.drop_index(
        "ix_health_issue_products_product_status",
        table_name="health_issue_products",
    )

    op.drop_index(
        "ix_health_issue_products_health_issue_status",
        table_name="health_issue_products",
    )

    op.drop_table("health_issue_products")
