"""Phase 12 health issue symptom relationships.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "disease_symptoms",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("health_issue_id", sa.Uuid(), nullable=False),
        sa.Column("symptom_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(30), nullable=False),
        sa.Column("direction", sa.String(30), nullable=False),
        sa.Column("strength", sa.String(20), nullable=True),
        sa.Column("qualifier", sa.String(250), nullable=True),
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
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_disease_symptoms")),
        sa.ForeignKeyConstraint(
            ["health_issue_id"],
            ["health_issues.concept_id"],
            name=op.f("fk_disease_symptoms_health_issue_id_health_issues"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["symptom_id"],
            ["symptoms.concept_id"],
            name=op.f("fk_disease_symptoms_symptom_id_symptoms"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "health_issue_id",
            "symptom_id",
            "relationship_type",
            name="uq_disease_symptoms_pair_type",
        ),
        sa.CheckConstraint(
            "relationship_type IN "
            "('associated', 'characteristic', "
            "'possible', 'atypical')",
            name=op.f("ck_disease_symptoms_relationship_type"),
        ),
        sa.CheckConstraint(
            "direction = 'health_issue_to_symptom'",
            name=op.f("ck_disease_symptoms_relationship_direction"),
        ),
        sa.CheckConstraint(
            "strength IS NULL OR strength IN ('weak', 'moderate', 'strong')",
            name=op.f("ck_disease_symptoms_relationship_strength"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'retired')",
            name=op.f("ck_disease_symptoms_relationship_status"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_disease_symptoms_relationship_version"),
        ),
        sa.CheckConstraint(
            "length(trim(applicability)) > 0",
            name=op.f("ck_disease_symptoms_relationship_context"),
        ),
        sa.CheckConstraint(
            "length(trim(source_reference)) > 0",
            name=op.f("ck_disease_symptoms_relationship_source"),
        ),
        sa.CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND review_notes IS NOT NULL "
            "AND length(trim(review_notes)) > 0)",
            name=op.f("ck_disease_symptoms_relationship_approval"),
        ),
    )
    op.create_index(
        "ix_disease_symptoms_health_issue_status",
        "disease_symptoms",
        ["health_issue_id", "status"],
    )
    op.create_index(
        "ix_disease_symptoms_symptom_status",
        "disease_symptoms",
        ["symptom_id", "status"],
    )
    op.create_index(
        "ix_disease_symptoms_status",
        "disease_symptoms",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_disease_symptoms_status",
        table_name="disease_symptoms",
    )

    op.drop_index(
        "ix_disease_symptoms_symptom_status",
        table_name="disease_symptoms",
    )

    op.drop_index(
        "ix_disease_symptoms_health_issue_status",
        table_name="disease_symptoms",
    )

    op.drop_table("disease_symptoms")
