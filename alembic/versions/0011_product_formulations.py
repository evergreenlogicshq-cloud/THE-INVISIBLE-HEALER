"""Phase 16 - Product ingredient formulations.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create versioned product formulations."""

    op.create_table(
        "formulation_versions",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "revision",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "supersedes_id",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "serving_amount",
            sa.Numeric(18, 6),
            nullable=False,
        ),
        sa.Column(
            "serving_unit",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "serving_basis",
            sa.String(200),
            nullable=False,
        ),
        sa.Column(
            "source_reference",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "notes",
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
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_formulation_versions"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.concept_id"],
            ondelete="RESTRICT",
            name=op.f("fk_formulation_versions_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_id"],
            ["formulation_versions.id"],
            ondelete="RESTRICT",
            name=op.f("fk_formulation_versions_supersedes_id_formulation_versions"),
        ),
        sa.UniqueConstraint(
            "product_id",
            "version",
            name="uq_formulation_versions_product_version",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_formulation_versions_formulation_version"),
        ),
        sa.CheckConstraint(
            "revision >= 1",
            name=op.f("ck_formulation_versions_formulation_revision"),
        ),
        sa.CheckConstraint(
            "serving_amount > 0",
            name=op.f("ck_formulation_versions_serving_amount_positive"),
        ),
        sa.CheckConstraint(
            "serving_unit IN "
            "('capsule', 'tablet', 'scoop', 'drop', "
            "'packet', 'serving', 'g', 'mg', 'mL', 'L')",
            name=op.f("ck_formulation_versions_serving_unit"),
        ),
        sa.CheckConstraint(
            "length(trim(serving_basis)) > 0",
            name=op.f("ck_formulation_versions_serving_basis"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved')",
            name=op.f("ck_formulation_versions_formulation_status"),
        ),
        sa.CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL AND "
            "reviewed_at IS NOT NULL AND "
            "length(trim(source_reference)) > 0)",
            name=op.f("ck_formulation_versions_formulation_approval"),
        ),
    )

    op.create_index(
        "ix_formulation_versions_product_status",
        "formulation_versions",
        ["product_id", "status"],
    )

    op.create_table(
        "product_ingredients",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "formulation_version_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "ingredient_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "amount",
            sa.Numeric(18, 6),
            nullable=True,
        ),
        sa.Column(
            "unit",
            sa.String(30),
            nullable=True,
        ),
        sa.Column(
            "ingredient_role",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "preparation",
            sa.String(250),
            nullable=True,
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_product_ingredients"),
        ),
        sa.ForeignKeyConstraint(
            ["formulation_version_id"],
            ["formulation_versions.id"],
            ondelete="RESTRICT",
            name=op.f(
                "fk_product_ingredients_formulation_version_id_formulation_versions"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"],
            ["ingredients.concept_id"],
            ondelete="RESTRICT",
            name=op.f("fk_product_ingredients_ingredient_id_ingredients"),
        ),
        sa.UniqueConstraint(
            "formulation_version_id",
            "ingredient_id",
            name="uq_product_ingredients_version_ingredient",
        ),
        sa.CheckConstraint(
            "amount IS NULL OR amount > 0",
            name=op.f("ck_product_ingredients_ingredient_amount_positive"),
        ),
        sa.CheckConstraint(
            "(amount IS NULL AND unit IS NULL) OR "
            "(amount IS NOT NULL AND unit IS NOT NULL)",
            name=op.f("ck_product_ingredients_ingredient_amount_complete"),
        ),
        sa.CheckConstraint(
            "unit IS NULL OR unit IN ('mcg', 'mg', 'g', 'kg', 'mL', 'L', 'IU', 'CFU')",
            name=op.f("ck_product_ingredients_ingredient_unit"),
        ),
        sa.CheckConstraint(
            "ingredient_role IN ('medicinal', 'non_medicinal', 'unspecified')",
            name=op.f("ck_product_ingredients_ingredient_role"),
        ),
    )

    op.create_index(
        "ix_product_ingredients_ingredient_id",
        "product_ingredients",
        ["ingredient_id"],
    )

    # PostgreSQL database-level immutability.
    # SQLite migration tests use the application service guards.

    if op.get_context().dialect.name == "postgresql":
        create_immutability_triggers()


def create_immutability_triggers() -> None:
    """Protect approved formulations from persistence-layer changes."""

    op.execute("""
        CREATE FUNCTION protect_approved_formulation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF OLD.status = 'approved' THEN
                RAISE EXCEPTION
                    'Approved formulations are immutable';
            END IF;

            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;

            RETURN NEW;
        END;
        $$;
    """)

    op.execute("""
        CREATE TRIGGER trg_protect_approved_formulation
        BEFORE UPDATE OR DELETE
        ON formulation_versions
        FOR EACH ROW
        EXECUTE FUNCTION protect_approved_formulation();
    """)

    op.execute("""
        CREATE FUNCTION protect_approved_formulation_ingredients()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            parent_status text;
        BEGIN
            IF TG_OP IN ('UPDATE', 'DELETE') THEN
                SELECT status INTO parent_status
                FROM formulation_versions
                WHERE id = OLD.formulation_version_id
                FOR UPDATE;

                IF parent_status = 'approved' THEN
                    RAISE EXCEPTION
                        'Approved formulation ingredients are immutable';
                END IF;
            END IF;

            IF TG_OP IN ('INSERT', 'UPDATE') THEN
                SELECT status INTO parent_status
                FROM formulation_versions
                WHERE id = NEW.formulation_version_id
                FOR UPDATE;

                IF parent_status <> 'draft' THEN
                    RAISE EXCEPTION
                        'Ingredients may only be written to drafts';
                END IF;
            END IF;

            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;

            RETURN NEW;
        END;
        $$;
    """)

    op.execute("""
        CREATE TRIGGER trg_protect_approved_formulation_ingredients
        BEFORE INSERT OR UPDATE OR DELETE
        ON product_ingredients
        FOR EACH ROW
        EXECUTE FUNCTION protect_approved_formulation_ingredients();
    """)

    # The application accesses the database through its server-side
    # SQLAlchemy connection, not through public Supabase client APIs.

    op.execute("""
        ALTER TABLE formulation_versions
        ENABLE ROW LEVEL SECURITY;
    """)

    op.execute("""
        ALTER TABLE product_ingredients
        ENABLE ROW LEVEL SECURITY;
    """)


def downgrade() -> None:
    """Remove Phase 16 tables and associated protections."""

    if op.get_context().dialect.name == "postgresql":
        op.execute("""
            DROP TRIGGER IF EXISTS
            trg_protect_approved_formulation_ingredients
            ON product_ingredients;
        """)

        op.execute("""
            DROP FUNCTION IF EXISTS
            protect_approved_formulation_ingredients();
        """)

        op.execute("""
            DROP TRIGGER IF EXISTS
            trg_protect_approved_formulation
            ON formulation_versions;
        """)

        op.execute("""
            DROP FUNCTION IF EXISTS
            protect_approved_formulation();
        """)

    op.drop_index(
        "ix_product_ingredients_ingredient_id",
        table_name="product_ingredients",
    )

    op.drop_table("product_ingredients")

    op.drop_index(
        "ix_formulation_versions_product_status",
        table_name="formulation_versions",
    )

    op.drop_table("formulation_versions")
