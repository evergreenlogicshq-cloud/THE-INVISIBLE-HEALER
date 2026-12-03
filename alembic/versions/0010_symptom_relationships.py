"""
The Invisible Healer
Phase 15 - Symptom product and remedy relationships.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


# ============================================
# UPGRADE
# ============================================


def upgrade() -> None:

    # ============================================
    # SYMPTOM PRODUCT RELATIONSHIPS
    # ============================================

    op.create_table(
        "symptom_products",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "symptom_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "relationship_type",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "direction",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "intended_use",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "qualifier",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "region",
            sa.String(100),
            nullable=False,
        ),
        sa.Column(
            "formulation",
            sa.String(250),
            nullable=False,
        ),
        sa.Column(
            "applicability",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "limitations",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "source_reference",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "evidence_notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "updated_by",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "reviewed_by",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "review_notes",
            sa.Text(),
            nullable=True,
        ),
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
        # Primary key.
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_symptom_products"),
        ),
        # Foreign keys.
        sa.ForeignKeyConstraint(
            ["symptom_id"],
            ["symptoms.concept_id"],
            name=op.f("fk_symptom_products_symptom_id_symptoms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.concept_id"],
            name=op.f("fk_symptom_products_product_id_products"),
            ondelete="RESTRICT",
        ),
        # Duplicate prevention.
        sa.UniqueConstraint(
            "symptom_id",
            "product_id",
            "relationship_type",
            "region",
            "formulation",
            name="uq_symptom_products_pair_scope",
        ),
        # Relationship constraints.
        sa.CheckConstraint(
            "relationship_type IN ('intended_use', 'conditional', 'not_recommended')",
            name=op.f("ck_symptom_products_relationship_type"),
        ),
        sa.CheckConstraint(
            "direction = 'symptom_to_product'",
            name=op.f("ck_symptom_products_relationship_direction"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'retired')",
            name=op.f("ck_symptom_products_relationship_status"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_symptom_products_relationship_version"),
        ),
        sa.CheckConstraint(
            "length(trim(intended_use)) > 0",
            name=op.f("ck_symptom_products_relationship_intended_use"),
        ),
        sa.CheckConstraint(
            "length(trim(region)) > 0",
            name=op.f("ck_symptom_products_relationship_region"),
        ),
        sa.CheckConstraint(
            "length(trim(formulation)) > 0",
            name=op.f("ck_symptom_products_relationship_formulation"),
        ),
        sa.CheckConstraint(
            "length(trim(applicability)) > 0",
            name=op.f("ck_symptom_products_relationship_context"),
        ),
        sa.CheckConstraint(
            "length(trim(source_reference)) > 0",
            name=op.f("ck_symptom_products_relationship_source"),
        ),
        sa.CheckConstraint(
            "relationship_type = 'intended_use' OR "
            "(limitations IS NOT NULL "
            "AND length(trim(limitations)) > 0)",
            name=op.f("ck_symptom_products_relationship_limitations"),
        ),
        sa.CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND review_notes IS NOT NULL "
            "AND length(trim(review_notes)) > 0)",
            name=op.f("ck_symptom_products_relationship_approval"),
        ),
    )

    # ============================================
    # SYMPTOM PRODUCT INDEXES
    # ============================================

    op.create_index(
        "ix_symptom_products_symptom_status",
        "symptom_products",
        ["symptom_id", "status"],
        unique=False,
    )

    op.create_index(
        "ix_symptom_products_product_status",
        "symptom_products",
        ["product_id", "status"],
        unique=False,
    )

    op.create_index(
        "ix_symptom_products_status",
        "symptom_products",
        ["status"],
        unique=False,
    )

    op.create_index(
        "ix_symptom_products_type_status",
        "symptom_products",
        ["relationship_type", "status"],
        unique=False,
    )

    # ============================================
    # SYMPTOM REMEDY RELATIONSHIPS
    # ============================================

    op.create_table(
        "symptom_remedies",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "symptom_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "remedy_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "relationship_type",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "direction",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "qualifier",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "applicability",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "limitations",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "source_reference",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "evidence_notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "updated_by",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "reviewed_by",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "review_notes",
            sa.Text(),
            nullable=True,
        ),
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
        # Primary key.
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_symptom_remedies"),
        ),
        # Foreign keys.
        sa.ForeignKeyConstraint(
            ["symptom_id"],
            ["symptoms.concept_id"],
            name=op.f("fk_symptom_remedies_symptom_id_symptoms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["remedy_id"],
            ["remedies.concept_id"],
            name=op.f("fk_symptom_remedies_remedy_id_remedies"),
            ondelete="RESTRICT",
        ),
        # Duplicate prevention.
        sa.UniqueConstraint(
            "symptom_id",
            "remedy_id",
            "relationship_type",
            name="uq_symptom_remedies_pair_type",
        ),
        # Relationship constraints.
        sa.CheckConstraint(
            "relationship_type IN ('helps', 'avoid', 'caution')",
            name=op.f("ck_symptom_remedies_relationship_type"),
        ),
        sa.CheckConstraint(
            "direction = 'symptom_to_remedy'",
            name=op.f("ck_symptom_remedies_relationship_direction"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'retired')",
            name=op.f("ck_symptom_remedies_relationship_status"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_symptom_remedies_relationship_version"),
        ),
        sa.CheckConstraint(
            "length(trim(applicability)) > 0",
            name=op.f("ck_symptom_remedies_relationship_context"),
        ),
        sa.CheckConstraint(
            "length(trim(source_reference)) > 0",
            name=op.f("ck_symptom_remedies_relationship_source"),
        ),
        sa.CheckConstraint(
            "relationship_type = 'helps' OR "
            "(limitations IS NOT NULL "
            "AND length(trim(limitations)) > 0)",
            name=op.f("ck_symptom_remedies_relationship_limitations"),
        ),
        sa.CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND review_notes IS NOT NULL "
            "AND length(trim(review_notes)) > 0)",
            name=op.f("ck_symptom_remedies_relationship_approval"),
        ),
    )

    # ============================================
    # SYMPTOM REMEDY INDEXES
    # ============================================

    op.create_index(
        "ix_symptom_remedies_symptom_status",
        "symptom_remedies",
        ["symptom_id", "status"],
        unique=False,
    )

    op.create_index(
        "ix_symptom_remedies_remedy_status",
        "symptom_remedies",
        ["remedy_id", "status"],
        unique=False,
    )

    op.create_index(
        "ix_symptom_remedies_status",
        "symptom_remedies",
        ["status"],
        unique=False,
    )

    op.create_index(
        "ix_symptom_remedies_type_status",
        "symptom_remedies",
        ["relationship_type", "status"],
        unique=False,
    )


# ============================================
# DOWNGRADE
# ============================================


def downgrade() -> None:

    # ============================================
    # REMOVE SYMPTOM REMEDY INDEXES
    # ============================================

    op.drop_index(
        "ix_symptom_remedies_type_status",
        table_name="symptom_remedies",
    )

    op.drop_index(
        "ix_symptom_remedies_status",
        table_name="symptom_remedies",
    )

    op.drop_index(
        "ix_symptom_remedies_remedy_status",
        table_name="symptom_remedies",
    )

    op.drop_index(
        "ix_symptom_remedies_symptom_status",
        table_name="symptom_remedies",
    )

    op.drop_table("symptom_remedies")

    # ============================================
    # REMOVE SYMPTOM PRODUCT INDEXES
    # ============================================

    op.drop_index(
        "ix_symptom_products_type_status",
        table_name="symptom_products",
    )

    op.drop_index(
        "ix_symptom_products_status",
        table_name="symptom_products",
    )

    op.drop_index(
        "ix_symptom_products_product_status",
        table_name="symptom_products",
    )

    op.drop_index(
        "ix_symptom_products_symptom_status",
        table_name="symptom_products",
    )

    op.drop_table("symptom_products")
