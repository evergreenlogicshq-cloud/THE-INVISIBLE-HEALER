"""
The Invisible Healer
Phases 04-15 - Alembic Migration Tests

Purpose:
    Verify migration history and database schema
    without connecting to live Supabase.

Tests:
    - Alembic configuration.
    - Phase 04 baseline revision.
    - Phase 06 authentication revision.
    - Phase 08 audit revision.
    - Phase 09 medical concepts revision.
    - Phase 10 clinical entities.
    - Phase 11 catalog entities.
    - Phase 12 health issue symptom relationships.
    - Phase 13 health issue product relationships.
    - Phase 14 health issue remedy relationships.
    - Phase 15 symptom product and remedy relationships.
    - Single migration head.
    - ORM metadata registration.
    - Database constraints and indexes.
    - Database upgrades and downgrades.
    - PostgreSQL offline SQL compilation.

All database writes use temporary SQLite.

PostgreSQL-specific schema drift is verified
separately against PostgreSQL using Alembic.
"""

from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401
from alembic import command
from app.db.base import Base

# ============================================
# PROJECT PATH
# ============================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

AUTH_TABLES = {
    "admin_users",
    "admin_sessions",
    "admin_login_attempts",
}


# ============================================
# ALEMBIC CONFIGURATION
# ============================================


@pytest.fixture
def migration_config() -> Config:
    """
    Load the actual project Alembic configuration.
    """

    config_file = PROJECT_ROOT / "alembic.ini"
    assert config_file.is_file()
    return Config(str(config_file))


# ============================================
# ISOLATED MIGRATION DATABASE
# ============================================


@pytest.fixture
def isolated_migration_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """
    Redirect Alembic to a temporary SQLite DB.
    Never connects to Supabase or production data.
    """

    database_path = tmp_path / "migration_test.sqlite3"
    database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"

    settings = SimpleNamespace(
        DATABASE_URL=database_url,
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    return database_url


# ============================================
# TEST 01 - CONFIGURATION
# ============================================


def test_alembic_configuration(migration_config: Config) -> None:
    script_location = migration_config.get_main_option("script_location")
    assert script_location is not None
    assert Path(script_location).is_dir()


# ============================================
# TEST 02 - PHASE 04 BASELINE
# ============================================


def test_initial_revision_exists(migration_config: Config) -> None:
    script = ScriptDirectory.from_config(migration_config)
    revision = script.get_revision("0001")
    assert revision is not None
    assert revision.down_revision is None


# ============================================
# TEST 03 - PHASE 06 REVISION
# ============================================


def test_admin_auth_revision_exists(migration_config: Config) -> None:
    script = ScriptDirectory.from_config(migration_config)
    revision = script.get_revision("0002")
    assert revision is not None
    assert revision.down_revision == "0001"


# ============================================
# TEST 04 - SINGLE HEAD
# ============================================


def test_migration_history_has_single_head(migration_config: Config) -> None:
    script = ScriptDirectory.from_config(migration_config)
    assert script.get_heads() == ["0010"]


# ============================================
# TEST 05 - ORM METADATA
# ============================================


def test_metadata_contains_auth_tables() -> None:
    """Verify ORM metadata for Phases 01-15."""

    assert Base.metadata is not None

    assert set(Base.metadata.tables) == AUTH_TABLES | {
        "audit_events",
        "medical_concepts",
        "concept_aliases",
        "health_issues",
        "symptoms",
        "products",
        "remedies",
        "ingredients",
        "disease_symptoms",
        "health_issue_products",
        "health_issue_remedies",
        "symptom_products",
        "symptom_remedies",
    }


# ============================================
# TEST 06 - INITIAL BASELINE UPGRADE
# ============================================


def test_initial_upgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Upgrade specifically to 0001.

    The Phase 04 baseline must remain empty
    except for Alembic's revision table.
    """

    command.upgrade(migration_config, "0001")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        assert table_names == {"alembic_version"}

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0001"

    finally:
        engine.dispose()


# ============================================
# TEST 07 - PHASE 06 UPGRADE
# ============================================


def test_phase06_upgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Upgrade through all migrations to 0002.
    """

    command.upgrade(migration_config, "0002")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        expected_tables = AUTH_TABLES | {"alembic_version"}
        assert table_names == expected_tables

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0002"

    finally:
        engine.dispose()


# ============================================
# TEST 08 - AUTHENTICATION TABLE STRUCTURE
# ============================================


def test_authentication_table_columns(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Ensure required authentication columns exist.
    """

    command.upgrade(migration_config, "head")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        user_columns = {
            column["name"] for column in inspector.get_columns("admin_users")
        }

        session_columns = {
            column["name"] for column in inspector.get_columns("admin_sessions")
        }

        attempt_columns = {
            column["name"] for column in inspector.get_columns("admin_login_attempts")
        }

        assert user_columns == {
            "id",
            "email",
            "password_hash",
            "full_name",
            "is_active",
            "created_at",
            "updated_at",
            "last_login_at",
        }

        assert session_columns == {
            "id",
            "user_id",
            "token_hash",
            "csrf_secret",
            "created_at",
            "last_seen_at",
            "expires_at",
            "revoked_at",
        }

        assert attempt_columns == {
            "id",
            "client_key",
            "attempted_at",
        }

    finally:
        engine.dispose()


# ============================================
# TEST 09 - SCHEMA STRUCTURE
# ============================================


def test_no_schema_drift(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Check the structural contract on SQLite.

    SQLite cannot reproduce PostgreSQL-native
    UUID type and server-default comparisons
    exactly, so compare table and column names.

    Strict database-specific drift checking must
    additionally run against PostgreSQL.
    """

    command.upgrade(migration_config, "head")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        assert set(inspector.get_table_names()) - {"alembic_version"} == set(
            Base.metadata.tables
        )

        for table_name, model_table in Base.metadata.tables.items():
            actual_columns = {
                column["name"] for column in inspector.get_columns(table_name)
            }

            expected_columns = {column.name for column in model_table.columns}

            assert actual_columns == expected_columns

    finally:
        engine.dispose()


# ============================================
# TEST 10 - FOREIGN KEY AND INDEXES
# ============================================


def test_authentication_constraints(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Confirm session ownership and important
    authentication lookup indexes.
    """

    command.upgrade(migration_config, "head")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        foreign_keys = inspector.get_foreign_keys("admin_sessions")

        assert any(
            fk["referred_table"] == "admin_users"
            and fk["constrained_columns"] == ["user_id"]
            for fk in foreign_keys
        )

        user_indexes = {index["name"] for index in inspector.get_indexes("admin_users")}

        session_indexes = {
            index["name"] for index in inspector.get_indexes("admin_sessions")
        }

        attempt_indexes = {
            index["name"] for index in inspector.get_indexes("admin_login_attempts")
        }

        assert "ix_admin_users_email" in user_indexes
        assert "ix_admin_sessions_user_id" in session_indexes
        assert "ix_admin_sessions_expires_at" in session_indexes
        assert "ix_admin_login_attempts_key_time" in attempt_indexes

    finally:
        engine.dispose()


# ============================================
# TEST 11 - DOWNGRADE PHASE 06
# ============================================


def test_phase06_downgrade_to_baseline(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Downgrade current head -> 0001.
    Authentication and subsequent phase tables
    must be removed, while the baseline remains.
    """

    command.upgrade(migration_config, "head")
    command.downgrade(migration_config, "0001")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)
        assert set(inspector.get_table_names()) == {"alembic_version"}

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0001"

    finally:
        engine.dispose()


# ============================================
# TEST 12 - FULL DOWNGRADE
# ============================================


def test_initial_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Verify all migrations can downgrade
    to an empty baseline in isolated SQLite.
    """

    command.upgrade(migration_config, "head")
    command.downgrade(migration_config, "base")
    engine = create_engine(isolated_migration_database)

    try:
        table_names = set(inspect(engine).get_table_names())

        # Alembic may retain an empty
        # revision-tracking table.

        assert table_names.issubset({"alembic_version"})

        if "alembic_version" in table_names:
            with engine.connect() as connection:
                versions = connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).all()

            assert versions == []

    finally:
        engine.dispose()


# ============================================
# TEST 13 - PHASE 08 AUDIT REVISION
# ============================================


def test_audit_revision_exists(migration_config: Config) -> None:
    script = ScriptDirectory.from_config(migration_config)
    revision = script.get_revision("0003")
    assert revision is not None
    assert revision.down_revision == "0002"


# ============================================
# TEST 14 - PHASE 09 REVISION
# ============================================


def test_phase09_revision_exists(migration_config: Config) -> None:
    script = ScriptDirectory.from_config(migration_config)
    revision = script.get_revision("0004")
    assert revision is not None
    assert revision.down_revision == "0003"


# ============================================
# TEST 15 - PHASE 10 REVISION
# ============================================


def test_phase10_revision_exists(
    migration_config: Config,
) -> None:
    script = ScriptDirectory.from_config(migration_config)
    revision = script.get_revision("0005")
    assert revision is not None
    assert revision.down_revision == "0004"


# ============================================
# TEST 16 - PHASE 10 UPGRADE
# ============================================


def test_phase10_upgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    command.upgrade(migration_config, "head")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        assert "health_issues" in tables
        assert "symptoms" in tables

        for table_name in ("health_issues", "symptoms"):
            foreign_keys = inspector.get_foreign_keys(table_name)

            assert any(
                fk["referred_table"] == "medical_concepts"
                and fk["constrained_columns"] == ["concept_id"]
                for fk in foreign_keys
            )

            primary_key = inspector.get_pk_constraint(table_name)

            assert primary_key["constrained_columns"] == ["concept_id"]

            columns = {column["name"] for column in inspector.get_columns(table_name)}

            assert {
                "concept_id",
                "description",
                "status",
                "version",
                "created_by",
                "reviewed_by",
                "reviewed_at",
            }.issubset(columns)

    finally:
        engine.dispose()


# ============================================
# TEST 17 - PHASE 10 DOWNGRADE
# ============================================


def test_phase10_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    command.upgrade(migration_config, "0005")
    command.downgrade(migration_config, "0004")
    engine = create_engine(isolated_migration_database)

    try:
        tables = set(inspect(engine).get_table_names())

        assert "health_issues" not in tables
        assert "symptoms" not in tables
        assert "medical_concepts" in tables
        assert "concept_aliases" in tables
        assert "audit_events" in tables

    finally:
        engine.dispose()


# ============================================
# TEST 18 - PHASE 11 REVISION
# ============================================


def test_phase11_revision_exists(migration_config: Config) -> None:
    revision = ScriptDirectory.from_config(migration_config).get_revision("0006")
    assert revision is not None
    assert revision.down_revision == "0005"


# ============================================
# TEST 19 - PHASE 11 UPGRADE AND DOWNGRADE
# ============================================


def test_phase11_upgrade_and_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    command.upgrade(migration_config, "head")
    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        for table in ("products", "remedies", "ingredients"):
            assert table in inspector.get_table_names()

            assert {
                "concept_id",
                "status",
                "version",
                "source_reference",
                "evidence_notes",
            } <= {c["name"] for c in inspector.get_columns(table)}

            assert any(
                index["column_names"] == ["status"]
                for index in inspector.get_indexes(table)
            )

            assert any(
                fk["referred_table"] == "medical_concepts"
                and fk["constrained_columns"] == ["concept_id"]
                for fk in inspector.get_foreign_keys(table)
            )

            checks = {
                constraint["name"]
                for constraint in inspector.get_check_constraints(table)
            }

            assert f"ck_{table}_catalog_status" in checks
            assert f"ck_{table}_catalog_version" in checks

        checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("ingredients")
        }

        assert {
            "ck_ingredients_reference_amount_positive",
            "ck_ingredients_reference_amount_complete",
        } <= checks

        command.downgrade(migration_config, "0005")

        remaining_tables = set(inspect(engine).get_table_names())

        assert not {"products", "remedies", "ingredients"} & remaining_tables
        assert "disease_symptoms" not in remaining_tables
        assert "health_issue_products" not in remaining_tables
        assert "health_issue_remedies" not in remaining_tables
        assert "symptom_products" not in remaining_tables
        assert "symptom_remedies" not in remaining_tables

    finally:
        engine.dispose()


# ============================================
# TEST 20 - PHASE 11 POSTGRESQL SQL
# ============================================


def test_phase11_postgresql_sql_compiles_offline(
    migration_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = StringIO()
    migration_config.output_buffer = output

    settings = SimpleNamespace(
        DATABASE_URL="postgresql+psycopg://test:test@localhost/test",
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    command.upgrade(migration_config, "0005:0006", sql=True)

    sql = output.getvalue()

    assert "CREATE TABLE products" in sql
    assert "CREATE TABLE remedies" in sql
    assert "CREATE TABLE ingredients" in sql
    assert "NUMERIC(18, 6)" in sql
    assert "ck_ingredients_reference_amount_complete" in sql


# ============================================
# TEST 21 - PHASE 12 REVISION
# ============================================


def test_phase12_revision_exists(migration_config: Config) -> None:
    revision = ScriptDirectory.from_config(migration_config).get_revision("0007")
    assert revision is not None
    assert revision.down_revision == "0006"


# ============================================
# TEST 22 - PHASE 12 UPGRADE AND DOWNGRADE
# ============================================


def test_phase12_upgrade_and_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Verify health issue symptom relationship schema,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(migration_config, "0006")
    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())
        assert "disease_symptoms" not in previous_tables

        command.upgrade(migration_config, "0007")

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        assert tables == previous_tables | {"disease_symptoms"}

        # Verify relationship table columns.

        columns = {
            column["name"] for column in inspector.get_columns("disease_symptoms")
        }

        assert columns == {
            "id",
            "health_issue_id",
            "symptom_id",
            "relationship_type",
            "direction",
            "strength",
            "qualifier",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
            "status",
            "version",
            "created_by",
            "updated_by",
            "reviewed_by",
            "review_notes",
            "created_at",
            "updated_at",
            "reviewed_at",
            "retired_at",
        }

        # Verify required and optional columns.

        column_details = {
            column["name"]: column
            for column in inspector.get_columns("disease_symptoms")
        }

        required_columns = {
            "id",
            "health_issue_id",
            "symptom_id",
            "relationship_type",
            "direction",
            "applicability",
            "source_reference",
            "status",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        }

        optional_columns = {
            "strength",
            "qualifier",
            "limitations",
            "evidence_notes",
            "reviewed_by",
            "review_notes",
            "reviewed_at",
            "retired_at",
        }

        for column_name in required_columns:
            assert column_details[column_name]["nullable"] is False

        for column_name in optional_columns:
            assert column_details[column_name]["nullable"] is True

        # Verify primary key.

        primary_key = inspector.get_pk_constraint("disease_symptoms")
        assert primary_key["constrained_columns"] == ["id"]

        # Verify foreign keys.

        foreign_keys = inspector.get_foreign_keys("disease_symptoms")

        assert any(
            fk["referred_table"] == "health_issues"
            and fk["constrained_columns"] == ["health_issue_id"]
            and fk["referred_columns"] == ["concept_id"]
            for fk in foreign_keys
        )

        assert any(
            fk["referred_table"] == "symptoms"
            and fk["constrained_columns"] == ["symptom_id"]
            and fk["referred_columns"] == ["concept_id"]
            for fk in foreign_keys
        )

        # Verify duplicate prevention.

        unique_constraints = inspector.get_unique_constraints("disease_symptoms")

        assert any(
            constraint["name"] == "uq_disease_symptoms_pair_type"
            and set(constraint["column_names"])
            == {
                "health_issue_id",
                "symptom_id",
                "relationship_type",
            }
            for constraint in unique_constraints
        )

        # Verify relationship check constraints.

        checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("disease_symptoms")
        }

        assert {
            "ck_disease_symptoms_relationship_type",
            "ck_disease_symptoms_relationship_direction",
            "ck_disease_symptoms_relationship_strength",
            "ck_disease_symptoms_relationship_status",
            "ck_disease_symptoms_relationship_version",
            "ck_disease_symptoms_relationship_context",
            "ck_disease_symptoms_relationship_source",
            "ck_disease_symptoms_relationship_approval",
        } <= checks

        # Verify relationship indexes.

        indexes = {
            index["name"]: index["column_names"]
            for index in inspector.get_indexes("disease_symptoms")
        }

        assert indexes["ix_disease_symptoms_health_issue_status"] == [
            "health_issue_id",
            "status",
        ]

        assert indexes["ix_disease_symptoms_symptom_status"] == [
            "symptom_id",
            "status",
        ]

        assert indexes["ix_disease_symptoms_status"] == ["status"]

        # Verify current migration revision.

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0007"

        # Downgrade Phase 12 -> Phase 11.

        command.downgrade(migration_config, "0006")

        remaining_tables = set(inspect(engine).get_table_names())

        assert "disease_symptoms" not in remaining_tables
        assert remaining_tables == previous_tables

        assert {
            "medical_concepts",
            "concept_aliases",
            "health_issues",
            "symptoms",
            "products",
            "remedies",
            "ingredients",
            "audit_events",
        } <= remaining_tables

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0006"

        # Verify Phase 12 can be upgraded again.

        command.upgrade(migration_config, "0007")
        assert "disease_symptoms" in inspect(engine).get_table_names()

    finally:
        engine.dispose()


# ============================================
# TEST 23 - PHASE 12 POSTGRESQL SQL
# ============================================


def test_phase12_postgresql_sql_compiles_offline(
    migration_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Compile Phase 12 PostgreSQL migration SQL
    without connecting to a live database.
    """

    output = StringIO()
    migration_config.output_buffer = output

    settings = SimpleNamespace(
        DATABASE_URL="postgresql+psycopg://test:test@localhost/test",
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    command.upgrade(migration_config, "0006:0007", sql=True)

    sql = output.getvalue()

    assert "CREATE TABLE disease_symptoms" in sql
    assert "REFERENCES health_issues" in sql
    assert "REFERENCES symptoms" in sql
    assert "ON DELETE RESTRICT" in sql

    assert "uq_disease_symptoms_pair_type" in sql
    assert "ck_disease_symptoms_relationship_type" in sql
    assert "ck_disease_symptoms_relationship_direction" in sql
    assert "ck_disease_symptoms_relationship_strength" in sql
    assert "ck_disease_symptoms_relationship_status" in sql
    assert "ck_disease_symptoms_relationship_version" in sql
    assert "ck_disease_symptoms_relationship_context" in sql
    assert "ck_disease_symptoms_relationship_source" in sql
    assert "ck_disease_symptoms_relationship_approval" in sql

    assert "ix_disease_symptoms_health_issue_status" in sql
    assert "ix_disease_symptoms_symptom_status" in sql
    assert "ix_disease_symptoms_status" in sql


# ============================================
# TEST 24 - PHASE 13 REVISION
# ============================================


def test_phase13_revision_exists(migration_config: Config) -> None:
    revision = ScriptDirectory.from_config(migration_config).get_revision("0008")
    assert revision is not None
    assert revision.down_revision == "0007"


# ============================================
# TEST 25 - PHASE 13 UPGRADE AND DOWNGRADE
# ============================================


def test_phase13_upgrade_and_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Verify health issue product relationship schema,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(migration_config, "0007")
    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())
        assert "health_issue_products" not in previous_tables

        command.upgrade(migration_config, "0008")

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        assert tables == previous_tables | {"health_issue_products"}

        # Verify relationship table columns.

        columns = {
            column["name"] for column in inspector.get_columns("health_issue_products")
        }

        assert columns == {
            "id",
            "health_issue_id",
            "product_id",
            "relationship_type",
            "direction",
            "intended_use",
            "region",
            "formulation",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
            "status",
            "version",
            "created_by",
            "updated_by",
            "reviewed_by",
            "review_notes",
            "created_at",
            "updated_at",
            "reviewed_at",
            "retired_at",
        }

        # Verify required and optional columns.

        column_details = {
            column["name"]: column
            for column in inspector.get_columns("health_issue_products")
        }

        required_columns = {
            "id",
            "health_issue_id",
            "product_id",
            "relationship_type",
            "direction",
            "intended_use",
            "region",
            "formulation",
            "applicability",
            "source_reference",
            "status",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        }

        optional_columns = {
            "limitations",
            "evidence_notes",
            "reviewed_by",
            "review_notes",
            "reviewed_at",
            "retired_at",
        }

        for column_name in required_columns:
            assert column_details[column_name]["nullable"] is False

        for column_name in optional_columns:
            assert column_details[column_name]["nullable"] is True

        # Verify primary key.

        primary_key = inspector.get_pk_constraint("health_issue_products")
        assert primary_key["constrained_columns"] == ["id"]

        # Verify foreign keys.

        foreign_keys = inspector.get_foreign_keys("health_issue_products")

        assert any(
            fk["referred_table"] == "health_issues"
            and fk["constrained_columns"] == ["health_issue_id"]
            and fk["referred_columns"] == ["concept_id"]
            for fk in foreign_keys
        )

        assert any(
            fk["referred_table"] == "products"
            and fk["constrained_columns"] == ["product_id"]
            and fk["referred_columns"] == ["concept_id"]
            for fk in foreign_keys
        )

        # Verify duplicate prevention.

        unique_constraints = inspector.get_unique_constraints("health_issue_products")

        assert any(
            constraint["name"] == "uq_health_issue_products_scope"
            and set(constraint["column_names"])
            == {
                "health_issue_id",
                "product_id",
                "relationship_type",
                "region",
                "formulation",
            }
            for constraint in unique_constraints
        )

        # Verify relationship check constraints.

        checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("health_issue_products")
        }

        assert {
            "ck_health_issue_products_relationship_type",
            "ck_health_issue_products_relationship_direction",
            "ck_health_issue_products_relationship_status",
            "ck_health_issue_products_relationship_version",
            "ck_health_issue_products_relationship_intended_use",
            "ck_health_issue_products_relationship_region",
            "ck_health_issue_products_relationship_formulation",
            "ck_health_issue_products_relationship_context",
            "ck_health_issue_products_relationship_source",
            "ck_health_issue_products_relationship_limitations",
            "ck_health_issue_products_relationship_approval",
        } <= checks

        # Verify relationship indexes.

        indexes = {
            index["name"]: index["column_names"]
            for index in inspector.get_indexes("health_issue_products")
        }

        assert indexes["ix_health_issue_products_health_issue_status"] == [
            "health_issue_id",
            "status",
        ]

        assert indexes["ix_health_issue_products_product_status"] == [
            "product_id",
            "status",
        ]

        assert indexes["ix_health_issue_products_status"] == ["status"]

        assert indexes["ix_health_issue_products_type_status"] == [
            "relationship_type",
            "status",
        ]

        # Verify current migration revision.

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0008"

        # Downgrade Phase 13 -> Phase 12.

        command.downgrade(migration_config, "0007")

        remaining_tables = set(inspect(engine).get_table_names())

        assert "health_issue_products" not in remaining_tables
        assert remaining_tables == previous_tables

        assert {
            "medical_concepts",
            "concept_aliases",
            "health_issues",
            "symptoms",
            "products",
            "remedies",
            "ingredients",
            "disease_symptoms",
            "audit_events",
        } <= remaining_tables

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0007"

        # Verify Phase 13 can be upgraded again.

        command.upgrade(migration_config, "0008")
        assert "health_issue_products" in inspect(engine).get_table_names()

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0008"

    finally:
        engine.dispose()


# ============================================
# TEST 26 - PHASE 13 POSTGRESQL SQL
# ============================================


def test_phase13_postgresql_sql_compiles_offline(
    migration_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Compile Phase 13 PostgreSQL migration SQL
    without connecting to a live database.
    """

    output = StringIO()
    migration_config.output_buffer = output

    settings = SimpleNamespace(
        DATABASE_URL="postgresql+psycopg://test:test@localhost/test",
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    command.upgrade(migration_config, "0007:0008", sql=True)

    sql = output.getvalue()

    assert "CREATE TABLE health_issue_products" in sql
    assert "REFERENCES health_issues" in sql
    assert "REFERENCES products" in sql
    assert "ON DELETE RESTRICT" in sql

    assert "intended_use" in sql
    assert "conditional" in sql
    assert "not_recommended" in sql

    assert "uq_health_issue_products_scope" in sql
    assert "ck_health_issue_products_relationship_type" in sql
    assert "ck_health_issue_products_relationship_direction" in sql
    assert "ck_health_issue_products_relationship_status" in sql
    assert "ck_health_issue_products_relationship_version" in sql
    assert "ck_health_issue_products_relationship_intended_use" in sql
    assert "ck_health_issue_products_relationship_region" in sql
    assert "ck_health_issue_products_relationship_formulation" in sql
    assert "ck_health_issue_products_relationship_context" in sql
    assert "ck_health_issue_products_relationship_source" in sql
    assert "ck_health_issue_products_relationship_limitations" in sql
    assert "ck_health_issue_products_relationship_approval" in sql

    assert "ix_health_issue_products_health_issue_status" in sql
    assert "ix_health_issue_products_product_status" in sql
    assert "ix_health_issue_products_status" in sql
    assert "ix_health_issue_products_type_status" in sql


# ============================================
# TEST 27 - PHASE 14 REVISION
# ============================================


def test_phase14_revision_exists(migration_config: Config) -> None:
    revision = ScriptDirectory.from_config(migration_config).get_revision("0009")
    assert revision is not None
    assert revision.down_revision == "0008"


# ============================================
# TEST 28 - PHASE 14 UPGRADE AND DOWNGRADE
# ============================================


def test_phase14_upgrade_and_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Verify health issue remedy relationship schema,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(migration_config, "0008")
    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())
        assert "health_issue_remedies" not in previous_tables

        command.upgrade(migration_config, "0009")

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        assert tables == previous_tables | {"health_issue_remedies"}

        # Verify relationship table columns.

        columns = {
            column["name"] for column in inspector.get_columns("health_issue_remedies")
        }

        assert columns == {
            "id",
            "health_issue_id",
            "remedy_id",
            "relationship_type",
            "direction",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
            "status",
            "version",
            "created_by",
            "updated_by",
            "reviewed_by",
            "review_notes",
            "created_at",
            "updated_at",
            "reviewed_at",
            "retired_at",
        }

        # Verify required and optional columns.

        column_details = {
            column["name"]: column
            for column in inspector.get_columns("health_issue_remedies")
        }

        required_columns = {
            "id",
            "health_issue_id",
            "remedy_id",
            "relationship_type",
            "direction",
            "applicability",
            "source_reference",
            "status",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        }

        optional_columns = {
            "limitations",
            "evidence_notes",
            "reviewed_by",
            "review_notes",
            "reviewed_at",
            "retired_at",
        }

        for column_name in required_columns:
            assert column_details[column_name]["nullable"] is False

        for column_name in optional_columns:
            assert column_details[column_name]["nullable"] is True

        # Verify primary key.

        primary_key = inspector.get_pk_constraint("health_issue_remedies")
        assert primary_key["constrained_columns"] == ["id"]

        # Verify foreign keys.

        foreign_keys = inspector.get_foreign_keys("health_issue_remedies")

        assert any(
            fk["referred_table"] == "health_issues"
            and fk["constrained_columns"] == ["health_issue_id"]
            and fk["referred_columns"] == ["concept_id"]
            for fk in foreign_keys
        )

        assert any(
            fk["referred_table"] == "remedies"
            and fk["constrained_columns"] == ["remedy_id"]
            and fk["referred_columns"] == ["concept_id"]
            for fk in foreign_keys
        )

        # Verify duplicate prevention.

        unique_constraints = inspector.get_unique_constraints("health_issue_remedies")

        assert any(
            constraint["name"] == "uq_health_issue_remedies_pair_type"
            and set(constraint["column_names"])
            == {
                "health_issue_id",
                "remedy_id",
                "relationship_type",
            }
            for constraint in unique_constraints
        )

        # Verify relationship check constraints.

        checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("health_issue_remedies")
        }

        assert {
            "ck_health_issue_remedies_relationship_type",
            "ck_health_issue_remedies_relationship_direction",
            "ck_health_issue_remedies_relationship_status",
            "ck_health_issue_remedies_relationship_version",
            "ck_health_issue_remedies_relationship_context",
            "ck_health_issue_remedies_relationship_source",
            "ck_health_issue_remedies_relationship_limitations",
            "ck_health_issue_remedies_relationship_approval",
        } <= checks

        # Verify relationship indexes.

        indexes = {
            index["name"]: index["column_names"]
            for index in inspector.get_indexes("health_issue_remedies")
        }

        assert indexes["ix_health_issue_remedies_health_issue_status"] == [
            "health_issue_id",
            "status",
        ]

        assert indexes["ix_health_issue_remedies_remedy_status"] == [
            "remedy_id",
            "status",
        ]

        assert indexes["ix_health_issue_remedies_status"] == ["status"]

        assert indexes["ix_health_issue_remedies_type_status"] == [
            "relationship_type",
            "status",
        ]

        # Verify current migration revision.

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0009"

        # Downgrade Phase 14 -> Phase 13.

        command.downgrade(migration_config, "0008")

        remaining_tables = set(inspect(engine).get_table_names())

        assert "health_issue_remedies" not in remaining_tables
        assert remaining_tables == previous_tables

        assert {
            "medical_concepts",
            "concept_aliases",
            "health_issues",
            "symptoms",
            "products",
            "remedies",
            "ingredients",
            "disease_symptoms",
            "health_issue_products",
            "audit_events",
        } <= remaining_tables

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0008"

        # Verify Phase 14 can be upgraded again.

        command.upgrade(migration_config, "0009")
        assert "health_issue_remedies" in inspect(engine).get_table_names()

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0009"

    finally:
        engine.dispose()


# ============================================
# TEST 29 - PHASE 14 POSTGRESQL SQL
# ============================================


def test_phase14_postgresql_sql_compiles_offline(
    migration_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Compile Phase 14 PostgreSQL migration SQL
    without connecting to a live database.
    """

    output = StringIO()
    migration_config.output_buffer = output

    settings = SimpleNamespace(
        DATABASE_URL="postgresql+psycopg://test:test@localhost/test",
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    command.upgrade(migration_config, "0008:0009", sql=True)

    sql = output.getvalue()

    assert "CREATE TABLE health_issue_remedies" in sql
    assert "REFERENCES health_issues" in sql
    assert "REFERENCES remedies" in sql
    assert "ON DELETE RESTRICT" in sql

    # Verify relationship semantics.

    assert "helps" in sql
    assert "avoid" in sql
    assert "caution" in sql

    # Verify relationship context and evidence.

    assert "applicability" in sql
    assert "limitations" in sql
    assert "source_reference" in sql
    assert "evidence_notes" in sql

    # Verify review and versioning metadata.

    assert "version" in sql
    assert "reviewed_by" in sql
    assert "review_notes" in sql
    assert "reviewed_at" in sql

    # Verify relationship constraints.

    assert "uq_health_issue_remedies_pair_type" in sql
    assert "ck_health_issue_remedies_relationship_type" in sql
    assert "ck_health_issue_remedies_relationship_direction" in sql
    assert "ck_health_issue_remedies_relationship_status" in sql
    assert "ck_health_issue_remedies_relationship_version" in sql
    assert "ck_health_issue_remedies_relationship_context" in sql
    assert "ck_health_issue_remedies_relationship_source" in sql
    assert "ck_health_issue_remedies_relationship_limitations" in sql
    assert "ck_health_issue_remedies_relationship_approval" in sql

    # Verify relationship indexes.

    assert "ix_health_issue_remedies_health_issue_status" in sql
    assert "ix_health_issue_remedies_remedy_status" in sql
    assert "ix_health_issue_remedies_status" in sql
    assert "ix_health_issue_remedies_type_status" in sql


# ============================================
# TEST 30 - PHASE 15 REVISION
# ============================================


def test_phase15_revision_exists(migration_config: Config) -> None:
    revision = ScriptDirectory.from_config(migration_config).get_revision("0010")
    assert revision is not None
    assert revision.down_revision == "0009"


# ============================================
# TEST 31 - PHASE 15 UPGRADE AND DOWNGRADE
# ============================================


def test_phase15_upgrade_and_downgrade(
    migration_config: Config, isolated_migration_database: str
) -> None:
    """
    Verify symptom product and symptom remedy relationship
    schemas, foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(migration_config, "0009")
    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())

        assert "symptom_products" not in previous_tables
        assert "symptom_remedies" not in previous_tables

        command.upgrade(migration_config, "0010")

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        assert tables == previous_tables | {
            "symptom_products",
            "symptom_remedies",
        }

        # ============================================
        # SYMPTOM PRODUCT RELATIONSHIP
        # ============================================

        # Verify relationship table columns.

        product_columns = {
            column["name"] for column in inspector.get_columns("symptom_products")
        }

        assert product_columns == {
            "id",
            "symptom_id",
            "product_id",
            "relationship_type",
            "direction",
            "intended_use",
            "qualifier",
            "region",
            "formulation",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
            "status",
            "version",
            "created_by",
            "updated_by",
            "reviewed_by",
            "review_notes",
            "created_at",
            "updated_at",
            "reviewed_at",
            "retired_at",
        }

        # Verify required and optional columns.

        product_column_details = {
            column["name"]: column
            for column in inspector.get_columns("symptom_products")
        }

        product_required_columns = {
            "id",
            "symptom_id",
            "product_id",
            "relationship_type",
            "direction",
            "intended_use",
            "region",
            "formulation",
            "applicability",
            "source_reference",
            "status",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        }

        product_optional_columns = {
            "qualifier",
            "limitations",
            "evidence_notes",
            "reviewed_by",
            "review_notes",
            "reviewed_at",
            "retired_at",
        }

        for column_name in product_required_columns:
            assert product_column_details[column_name]["nullable"] is False

        for column_name in product_optional_columns:
            assert product_column_details[column_name]["nullable"] is True

        # Verify primary key.

        product_primary_key = inspector.get_pk_constraint("symptom_products")

        assert product_primary_key["constrained_columns"] == ["id"]

        # Verify foreign keys.

        product_foreign_keys = inspector.get_foreign_keys("symptom_products")

        assert any(
            fk["referred_table"] == "symptoms"
            and fk["constrained_columns"] == ["symptom_id"]
            and fk["referred_columns"] == ["concept_id"]
            and fk["options"].get("ondelete") == "RESTRICT"
            for fk in product_foreign_keys
        )

        assert any(
            fk["referred_table"] == "products"
            and fk["constrained_columns"] == ["product_id"]
            and fk["referred_columns"] == ["concept_id"]
            and fk["options"].get("ondelete") == "RESTRICT"
            for fk in product_foreign_keys
        )

        # Verify duplicate prevention.

        product_unique_constraints = inspector.get_unique_constraints(
            "symptom_products"
        )

        assert any(
            constraint["name"] == "uq_symptom_products_pair_scope"
            and set(constraint["column_names"])
            == {
                "symptom_id",
                "product_id",
                "relationship_type",
                "region",
                "formulation",
            }
            for constraint in product_unique_constraints
        )

        # Verify relationship check constraints.

        product_checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("symptom_products")
        }

        assert {
            "ck_symptom_products_relationship_type",
            "ck_symptom_products_relationship_direction",
            "ck_symptom_products_relationship_status",
            "ck_symptom_products_relationship_version",
            "ck_symptom_products_relationship_intended_use",
            "ck_symptom_products_relationship_region",
            "ck_symptom_products_relationship_formulation",
            "ck_symptom_products_relationship_context",
            "ck_symptom_products_relationship_source",
            "ck_symptom_products_relationship_limitations",
            "ck_symptom_products_relationship_approval",
        } <= product_checks

        # Verify relationship indexes.

        product_indexes = {
            index["name"]: index["column_names"]
            for index in inspector.get_indexes("symptom_products")
        }

        assert product_indexes["ix_symptom_products_symptom_status"] == [
            "symptom_id",
            "status",
        ]

        assert product_indexes["ix_symptom_products_product_status"] == [
            "product_id",
            "status",
        ]

        assert product_indexes["ix_symptom_products_status"] == ["status"]

        assert product_indexes["ix_symptom_products_type_status"] == [
            "relationship_type",
            "status",
        ]

        # ============================================
        # SYMPTOM REMEDY RELATIONSHIP
        # ============================================

        # Verify relationship table columns.

        remedy_columns = {
            column["name"] for column in inspector.get_columns("symptom_remedies")
        }

        assert remedy_columns == {
            "id",
            "symptom_id",
            "remedy_id",
            "relationship_type",
            "direction",
            "qualifier",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
            "status",
            "version",
            "created_by",
            "updated_by",
            "reviewed_by",
            "review_notes",
            "created_at",
            "updated_at",
            "reviewed_at",
            "retired_at",
        }

        # Verify required and optional columns.

        remedy_column_details = {
            column["name"]: column
            for column in inspector.get_columns("symptom_remedies")
        }

        remedy_required_columns = {
            "id",
            "symptom_id",
            "remedy_id",
            "relationship_type",
            "direction",
            "applicability",
            "source_reference",
            "status",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        }

        remedy_optional_columns = {
            "qualifier",
            "limitations",
            "evidence_notes",
            "reviewed_by",
            "review_notes",
            "reviewed_at",
            "retired_at",
        }

        for column_name in remedy_required_columns:
            assert remedy_column_details[column_name]["nullable"] is False

        for column_name in remedy_optional_columns:
            assert remedy_column_details[column_name]["nullable"] is True

        # Verify primary key.

        remedy_primary_key = inspector.get_pk_constraint("symptom_remedies")

        assert remedy_primary_key["constrained_columns"] == ["id"]

        # Verify foreign keys.

        remedy_foreign_keys = inspector.get_foreign_keys("symptom_remedies")

        assert any(
            fk["referred_table"] == "symptoms"
            and fk["constrained_columns"] == ["symptom_id"]
            and fk["referred_columns"] == ["concept_id"]
            and fk["options"].get("ondelete") == "RESTRICT"
            for fk in remedy_foreign_keys
        )

        assert any(
            fk["referred_table"] == "remedies"
            and fk["constrained_columns"] == ["remedy_id"]
            and fk["referred_columns"] == ["concept_id"]
            and fk["options"].get("ondelete") == "RESTRICT"
            for fk in remedy_foreign_keys
        )

        # Verify duplicate prevention.

        remedy_unique_constraints = inspector.get_unique_constraints("symptom_remedies")

        assert any(
            constraint["name"] == "uq_symptom_remedies_pair_type"
            and set(constraint["column_names"])
            == {
                "symptom_id",
                "remedy_id",
                "relationship_type",
            }
            for constraint in remedy_unique_constraints
        )

        # Verify relationship check constraints.

        remedy_checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("symptom_remedies")
        }

        assert {
            "ck_symptom_remedies_relationship_type",
            "ck_symptom_remedies_relationship_direction",
            "ck_symptom_remedies_relationship_status",
            "ck_symptom_remedies_relationship_version",
            "ck_symptom_remedies_relationship_context",
            "ck_symptom_remedies_relationship_source",
            "ck_symptom_remedies_relationship_limitations",
            "ck_symptom_remedies_relationship_approval",
        } <= remedy_checks

        # Verify relationship indexes.

        remedy_indexes = {
            index["name"]: index["column_names"]
            for index in inspector.get_indexes("symptom_remedies")
        }

        assert remedy_indexes["ix_symptom_remedies_symptom_status"] == [
            "symptom_id",
            "status",
        ]

        assert remedy_indexes["ix_symptom_remedies_remedy_status"] == [
            "remedy_id",
            "status",
        ]

        assert remedy_indexes["ix_symptom_remedies_status"] == ["status"]

        assert remedy_indexes["ix_symptom_remedies_type_status"] == [
            "relationship_type",
            "status",
        ]

        # Verify current migration revision.

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0010"

        # Downgrade Phase 15 -> Phase 14.

        command.downgrade(migration_config, "0009")

        remaining_tables = set(inspect(engine).get_table_names())

        assert "symptom_products" not in remaining_tables
        assert "symptom_remedies" not in remaining_tables
        assert remaining_tables == previous_tables

        assert {
            "medical_concepts",
            "concept_aliases",
            "health_issues",
            "symptoms",
            "products",
            "remedies",
            "ingredients",
            "disease_symptoms",
            "health_issue_products",
            "health_issue_remedies",
            "audit_events",
        } <= remaining_tables

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0009"

        # Verify Phase 15 can be upgraded again.

        command.upgrade(migration_config, "0010")

        upgraded_tables = set(inspect(engine).get_table_names())

        assert "symptom_products" in upgraded_tables
        assert "symptom_remedies" in upgraded_tables

        assert upgraded_tables == previous_tables | {
            "symptom_products",
            "symptom_remedies",
        }

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert version == "0010"

    finally:
        engine.dispose()


# ============================================
# TEST 32 - PHASE 15 POSTGRESQL SQL
# ============================================


def test_phase15_postgresql_sql_compiles_offline(
    migration_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Compile Phase 15 PostgreSQL migration SQL
    without connecting to a live database.
    """

    output = StringIO()
    migration_config.output_buffer = output

    settings = SimpleNamespace(
        DATABASE_URL="postgresql+psycopg://test:test@localhost/test",
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    command.upgrade(migration_config, "0009:0010", sql=True)

    sql = output.getvalue()

    # Verify relationship tables.

    assert "CREATE TABLE symptom_products" in sql
    assert "CREATE TABLE symptom_remedies" in sql

    # Verify foreign key references.

    assert "REFERENCES symptoms" in sql
    assert "REFERENCES products" in sql
    assert "REFERENCES remedies" in sql
    assert "ON DELETE RESTRICT" in sql

    # Verify symptom product relationship semantics.

    assert "intended_use" in sql
    assert "conditional" in sql
    assert "not_recommended" in sql

    # Verify symptom remedy relationship semantics.

    assert "helps" in sql
    assert "avoid" in sql
    assert "caution" in sql

    # Verify relationship context and evidence.

    assert "qualifier" in sql
    assert "applicability" in sql
    assert "limitations" in sql
    assert "source_reference" in sql
    assert "evidence_notes" in sql

    # Verify product-specific clinical scope.

    assert "region" in sql
    assert "formulation" in sql

    # Verify review and versioning metadata.

    assert "version" in sql
    assert "reviewed_by" in sql
    assert "review_notes" in sql
    assert "reviewed_at" in sql

    # Verify symptom product relationship constraints.

    assert "uq_symptom_products_pair_scope" in sql
    assert "ck_symptom_products_relationship_type" in sql
    assert "ck_symptom_products_relationship_direction" in sql
    assert "ck_symptom_products_relationship_status" in sql
    assert "ck_symptom_products_relationship_version" in sql
    assert "ck_symptom_products_relationship_intended_use" in sql
    assert "ck_symptom_products_relationship_region" in sql
    assert "ck_symptom_products_relationship_formulation" in sql
    assert "ck_symptom_products_relationship_context" in sql
    assert "ck_symptom_products_relationship_source" in sql
    assert "ck_symptom_products_relationship_limitations" in sql
    assert "ck_symptom_products_relationship_approval" in sql

    # Verify symptom remedy relationship constraints.

    assert "uq_symptom_remedies_pair_type" in sql
    assert "ck_symptom_remedies_relationship_type" in sql
    assert "ck_symptom_remedies_relationship_direction" in sql
    assert "ck_symptom_remedies_relationship_status" in sql
    assert "ck_symptom_remedies_relationship_version" in sql
    assert "ck_symptom_remedies_relationship_context" in sql
    assert "ck_symptom_remedies_relationship_source" in sql
    assert "ck_symptom_remedies_relationship_limitations" in sql
    assert "ck_symptom_remedies_relationship_approval" in sql

    # Verify symptom product relationship indexes.

    assert "ix_symptom_products_symptom_status" in sql
    assert "ix_symptom_products_product_status" in sql
    assert "ix_symptom_products_status" in sql
    assert "ix_symptom_products_type_status" in sql

    # Verify symptom remedy relationship indexes.

    assert "ix_symptom_remedies_symptom_status" in sql
    assert "ix_symptom_remedies_remedy_status" in sql
    assert "ix_symptom_remedies_status" in sql
    assert "ix_symptom_remedies_type_status" in sql
