"""
The Invisible Healer
Phases 04-17 - Alembic Migration Tests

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
    - Phase 16 product ingredient formulations.
    - Phase 17 document metadata registry.
    - Single migration head.
    - ORM metadata registration.
    - Database constraints and indexes.
    - Database upgrades and downgrades.
    - PostgreSQL offline SQL compilation.
    - Formulation immutability trigger declarations.
    - Formulation row-level security declarations.

All database writes use temporary SQLite.

PostgreSQL-specific schema drift and actual trigger
execution must be verified separately against PostgreSQL.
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

CURRENT_HEAD = "0012"

AUTH_TABLES = {
    "admin_users",
    "admin_sessions",
    "admin_login_attempts",
}

CLINICAL_TABLES = {
    "health_issues",
    "symptoms",
}

CATALOG_TABLES = {
    "products",
    "remedies",
    "ingredients",
}

RELATIONSHIP_TABLES = {
    "disease_symptoms",
    "health_issue_products",
    "health_issue_remedies",
    "symptom_products",
    "symptom_remedies",
}

FORMULATION_TABLES = {
    "formulation_versions",
    "product_ingredients",
}

DOCUMENT_TABLES = {
    "documents",
    "document_versions",
}

EXPECTED_TABLES = (
    AUTH_TABLES
    | {
        "audit_events",
        "medical_concepts",
        "concept_aliases",
    }
    | CLINICAL_TABLES
    | CATALOG_TABLES
    | RELATIONSHIP_TABLES
    | FORMULATION_TABLES
    | DOCUMENT_TABLES
)


# ============================================
# SHARED RELATIONSHIP SCHEMA
# ============================================


RELATIONSHIP_REQUIRED_COLUMNS = {
    "id",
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

RELATIONSHIP_OPTIONAL_COLUMNS = {
    "limitations",
    "evidence_notes",
    "reviewed_by",
    "review_notes",
    "reviewed_at",
    "retired_at",
}

RELATIONSHIP_COMMON_CHECKS = {
    "relationship_type",
    "relationship_direction",
    "relationship_status",
    "relationship_version",
    "relationship_context",
    "relationship_source",
    "relationship_approval",
}

PRODUCT_RELATIONSHIP_COLUMNS = {
    "intended_use",
    "region",
    "formulation",
}

PRODUCT_RELATIONSHIP_CHECKS = {
    "relationship_intended_use",
    "relationship_region",
    "relationship_formulation",
    "relationship_limitations",
}


# ============================================
# PHASE 16 FORMULATION SCHEMA
# ============================================


FORMULATION_REQUIRED_COLUMNS = {
    "id",
    "product_id",
    "version",
    "revision",
    "serving_amount",
    "serving_unit",
    "serving_basis",
    "source_reference",
    "status",
    "created_by",
    "updated_by",
    "created_at",
    "updated_at",
}

FORMULATION_OPTIONAL_COLUMNS = {
    "supersedes_id",
    "notes",
    "reviewed_by",
    "review_notes",
    "reviewed_at",
}

PRODUCT_INGREDIENT_REQUIRED_COLUMNS = {
    "id",
    "formulation_version_id",
    "ingredient_id",
    "ingredient_role",
    "created_at",
}

PRODUCT_INGREDIENT_OPTIONAL_COLUMNS = {
    "amount",
    "unit",
    "preparation",
    "notes",
}

FORMULATION_CHECKS = {
    "ck_formulation_versions_formulation_version",
    "ck_formulation_versions_formulation_revision",
    "ck_formulation_versions_serving_amount_positive",
    "ck_formulation_versions_serving_unit",
    "ck_formulation_versions_serving_basis",
    "ck_formulation_versions_formulation_status",
    "ck_formulation_versions_formulation_approval",
}

PRODUCT_INGREDIENT_CHECKS = {
    "ck_product_ingredients_ingredient_amount_positive",
    "ck_product_ingredients_ingredient_amount_complete",
    "ck_product_ingredients_ingredient_unit",
    "ck_product_ingredients_ingredient_role",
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
def isolated_migration_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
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
# SHARED MIGRATION TEST HELPERS
# ============================================


def assert_revision(
    migration_config: Config,
    revision_id: str,
    parent_revision: str | None,
) -> None:
    """
    Verify an Alembic revision and its parent.
    """

    script = ScriptDirectory.from_config(migration_config)

    revision = script.get_revision(revision_id)

    assert revision is not None
    assert revision.revision == revision_id
    assert revision.down_revision == parent_revision


def assert_database_revision(
    engine,
    expected_revision: str,
) -> None:
    """
    Verify the database's current Alembic revision.
    """

    with engine.connect() as connection:
        version = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert version == expected_revision


def assert_table_columns(
    inspector,
    table_name: str,
    required_columns: set[str],
    optional_columns: set[str],
) -> None:
    """
    Verify exact table columns and their nullability.
    """

    columns = {column["name"]: column for column in inspector.get_columns(table_name)}

    assert set(columns) == (required_columns | optional_columns)

    for column_name in required_columns:
        assert columns[column_name]["nullable"] is False, (
            f"{table_name}.{column_name} must not be nullable"
        )

    for column_name in optional_columns:
        assert columns[column_name]["nullable"] is True, (
            f"{table_name}.{column_name} must be nullable"
        )


def assert_primary_key(
    inspector,
    table_name: str,
    columns: list[str],
) -> None:
    """
    Verify table primary key columns.
    """

    primary_key = inspector.get_pk_constraint(table_name)

    assert primary_key["constrained_columns"] == columns


def assert_foreign_key(
    inspector,
    table_name: str,
    column_name: str,
    referred_table: str,
    referred_column: str,
    *,
    ondelete: str | None = None,
) -> None:
    """
    Verify a foreign key and optional deletion policy.
    """

    foreign_keys = inspector.get_foreign_keys(table_name)

    assert any(
        foreign_key["referred_table"] == referred_table
        and foreign_key["constrained_columns"] == [column_name]
        and foreign_key["referred_columns"] == [referred_column]
        and (
            ondelete is None
            or foreign_key.get("options", {}).get("ondelete") == ondelete
        )
        for foreign_key in foreign_keys
    ), (
        f"Missing foreign key: "
        f"{table_name}.{column_name} -> "
        f"{referred_table}.{referred_column}"
    )


def assert_unique_constraint(
    inspector,
    table_name: str,
    constraint_name: str,
    columns: set[str],
) -> None:
    """
    Verify duplicate prevention constraints.
    """

    unique_constraints = inspector.get_unique_constraints(table_name)

    assert any(
        constraint["name"] == constraint_name
        and set(constraint["column_names"]) == columns
        for constraint in unique_constraints
    ), f"Missing unique constraint: {constraint_name}"


def assert_check_constraints(
    inspector,
    table_name: str,
    expected_checks: set[str],
) -> None:
    """
    Verify required database check constraints.
    """

    actual_checks = {
        constraint["name"] for constraint in inspector.get_check_constraints(table_name)
    }

    assert expected_checks <= actual_checks, (
        f"Missing check constraints for {table_name}: {expected_checks - actual_checks}"
    )


def assert_indexes(
    inspector,
    table_name: str,
    expected_indexes: dict[str, list[str]],
) -> None:
    """
    Verify required indexes and their column ordering.
    """

    actual_indexes = {
        index["name"]: index["column_names"]
        for index in inspector.get_indexes(table_name)
    }

    for index_name, columns in expected_indexes.items():
        assert index_name in actual_indexes, f"Missing index: {index_name}"

        assert actual_indexes[index_name] == columns


def compile_postgresql_sql(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
    revision_range: str,
) -> str:
    """
    Compile PostgreSQL migration SQL offline.

    Does not connect to a PostgreSQL server.
    """

    output = StringIO()

    migration_config.output_buffer = output

    settings = SimpleNamespace(
        DATABASE_URL=("postgresql+psycopg://test:test@localhost/test"),
        DB_CONNECT_TIMEOUT=5,
    )

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: settings,
    )

    command.upgrade(
        migration_config,
        revision_range,
        sql=True,
    )

    return output.getvalue()


def assert_sql_contains(
    sql: str,
    expected_fragments: set[str],
) -> None:
    """
    Verify all expected SQL fragments are generated.
    """

    for fragment in expected_fragments:
        assert fragment in sql, f"Missing PostgreSQL SQL fragment: {fragment}"


def relationship_check_names(
    table_name: str,
    additional_checks: set[str] | None = None,
) -> set[str]:
    """
    Generate expected relationship check constraint names.
    """

    checks = RELATIONSHIP_COMMON_CHECKS | (additional_checks or set())

    return {f"ck_{table_name}_{check}" for check in checks}


def relationship_index_definitions(
    table_name: str,
    source_column: str,
    target_column: str,
    *,
    include_type_status: bool = True,
) -> dict[str, list[str]]:
    """
    Generate expected relationship indexes.
    """

    source_name = source_column.removesuffix("_id")
    target_name = target_column.removesuffix("_id")

    indexes = {
        f"ix_{table_name}_{source_name}_status": [
            source_column,
            "status",
        ],
        f"ix_{table_name}_{target_name}_status": [
            target_column,
            "status",
        ],
        f"ix_{table_name}_status": [
            "status",
        ],
    }

    if include_type_status:
        indexes[f"ix_{table_name}_type_status"] = [
            "relationship_type",
            "status",
        ]

    return indexes


def assert_relationship_schema(
    inspector,
    *,
    table_name: str,
    source_column: str,
    source_table: str,
    target_column: str,
    target_table: str,
    unique_name: str,
    additional_required: set[str] | None = None,
    additional_optional: set[str] | None = None,
    additional_unique: set[str] | None = None,
    additional_checks: set[str] | None = None,
    include_type_status: bool = True,
) -> None:
    """
    Verify a complete relationship table contract.

    Covers columns, nullability, primary key,
    foreign keys, uniqueness, constraints and indexes.
    """

    required_columns = (
        RELATIONSHIP_REQUIRED_COLUMNS
        | {
            source_column,
            target_column,
        }
        | (additional_required or set())
    )

    optional_columns = RELATIONSHIP_OPTIONAL_COLUMNS | (additional_optional or set())

    assert_table_columns(
        inspector,
        table_name,
        required_columns,
        optional_columns,
    )

    assert_primary_key(
        inspector,
        table_name,
        ["id"],
    )

    assert_foreign_key(
        inspector,
        table_name,
        source_column,
        source_table,
        "concept_id",
        ondelete="RESTRICT",
    )

    assert_foreign_key(
        inspector,
        table_name,
        target_column,
        target_table,
        "concept_id",
        ondelete="RESTRICT",
    )

    assert_unique_constraint(
        inspector,
        table_name,
        unique_name,
        {
            source_column,
            target_column,
            "relationship_type",
        }
        | (additional_unique or set()),
    )

    assert_check_constraints(
        inspector,
        table_name,
        relationship_check_names(
            table_name,
            additional_checks,
        ),
    )

    assert_indexes(
        inspector,
        table_name,
        relationship_index_definitions(
            table_name,
            source_column,
            target_column,
            include_type_status=include_type_status,
        ),
    )


# ============================================
# TEST 01 - CONFIGURATION
# ============================================


def test_alembic_configuration(
    migration_config: Config,
) -> None:
    script_location = migration_config.get_main_option("script_location")

    assert script_location is not None

    assert Path(script_location).is_dir()


# ============================================
# TEST 02 - PHASE 04 BASELINE
# ============================================


def test_initial_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0001",
        None,
    )


# ============================================
# TEST 03 - PHASE 06 REVISION
# ============================================


def test_admin_auth_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0002",
        "0001",
    )


# ============================================
# TEST 04 - SINGLE MIGRATION HEAD
# ============================================


def test_migration_history_has_single_head(
    migration_config: Config,
) -> None:
    script = ScriptDirectory.from_config(migration_config)

    assert script.get_heads() == [CURRENT_HEAD]


# ============================================
# TEST 05 - ORM METADATA
# ============================================


def test_metadata_contains_auth_tables() -> None:
    """
    Verify ORM metadata for Phases 01-16.
    """

    assert Base.metadata is not None

    assert set(Base.metadata.tables) == EXPECTED_TABLES


# ============================================
# TEST 06 - INITIAL BASELINE UPGRADE
# ============================================


def test_initial_upgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Upgrade specifically to 0001.

    The Phase 04 baseline must remain empty
    except for Alembic's revision table.
    """

    command.upgrade(
        migration_config,
        "0001",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        table_names = set(inspector.get_table_names())

        assert table_names == {"alembic_version"}

        assert_database_revision(
            engine,
            "0001",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 07 - PHASE 06 UPGRADE
# ============================================


def test_phase06_upgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Upgrade through all migrations to 0002.
    """

    command.upgrade(
        migration_config,
        "0002",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        table_names = set(inspector.get_table_names())

        assert table_names == (AUTH_TABLES | {"alembic_version"})

        assert_database_revision(
            engine,
            "0002",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 08 - AUTHENTICATION TABLE STRUCTURE
# ============================================


def test_authentication_table_columns(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Ensure required authentication columns exist.
    """

    command.upgrade(
        migration_config,
        "head",
    )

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
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Check the structural contract on SQLite.

    SQLite cannot reproduce PostgreSQL-native
    UUID types and server-default comparisons
    exactly, so compare table and column names.

    Strict database-specific drift checking must
    additionally run against PostgreSQL.
    """

    command.upgrade(
        migration_config,
        "head",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        assert (set(inspector.get_table_names()) - {"alembic_version"}) == set(
            Base.metadata.tables
        )

        for (
            table_name,
            model_table,
        ) in Base.metadata.tables.items():
            actual_columns = {
                column["name"] for column in inspector.get_columns(table_name)
            }

            expected_columns = {column.name for column in model_table.columns}

            assert actual_columns == expected_columns

    finally:
        engine.dispose()


# ============================================
# TEST 10 - FOREIGN KEYS AND INDEXES
# ============================================


def test_authentication_constraints(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Confirm session ownership and important
    authentication lookup indexes.
    """

    command.upgrade(
        migration_config,
        "head",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        assert_foreign_key(
            inspector,
            "admin_sessions",
            "user_id",
            "admin_users",
            "id",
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
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Downgrade current head -> 0001.

    Authentication and subsequent phase tables
    must be removed, while the baseline remains.
    """

    command.upgrade(
        migration_config,
        "head",
    )

    command.downgrade(
        migration_config,
        "0001",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        assert set(inspector.get_table_names()) == {"alembic_version"}

        assert_database_revision(
            engine,
            "0001",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 12 - FULL DOWNGRADE
# ============================================


def test_initial_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify all migrations can downgrade
    to an empty baseline in isolated SQLite.
    """

    command.upgrade(
        migration_config,
        "head",
    )

    command.downgrade(
        migration_config,
        "base",
    )

    engine = create_engine(isolated_migration_database)

    try:
        table_names = set(inspect(engine).get_table_names())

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


def test_audit_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0003",
        "0002",
    )


# ============================================
# TEST 14 - PHASE 09 REVISION
# ============================================


def test_phase09_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0004",
        "0003",
    )


# ============================================
# TEST 15 - PHASE 10 REVISION
# ============================================


def test_phase10_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0005",
        "0004",
    )


# ============================================
# TEST 16 - PHASE 10 UPGRADE
# ============================================


def test_phase10_upgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    command.upgrade(
        migration_config,
        "head",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        tables = set(inspector.get_table_names())

        assert CLINICAL_TABLES <= tables

        for table_name in (
            "health_issues",
            "symptoms",
        ):
            assert_foreign_key(
                inspector,
                table_name,
                "concept_id",
                "medical_concepts",
                "id",
            )

            assert_primary_key(
                inspector,
                table_name,
                ["concept_id"],
            )

            columns = {column["name"] for column in inspector.get_columns(table_name)}

            assert {
                "concept_id",
                "description",
                "status",
                "version",
                "created_by",
                "reviewed_by",
                "reviewed_at",
            } <= columns

    finally:
        engine.dispose()


# ============================================
# TEST 17 - PHASE 10 DOWNGRADE
# ============================================


def test_phase10_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    command.upgrade(
        migration_config,
        "0005",
    )

    command.downgrade(
        migration_config,
        "0004",
    )

    engine = create_engine(isolated_migration_database)

    try:
        tables = set(inspect(engine).get_table_names())

        assert not CLINICAL_TABLES & tables

        assert {
            "medical_concepts",
            "concept_aliases",
            "audit_events",
        } <= tables

        assert_database_revision(
            engine,
            "0004",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 18 - PHASE 11 REVISION
# ============================================


def test_phase11_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0006",
        "0005",
    )


# ============================================
# TEST 19 - PHASE 11 UPGRADE AND DOWNGRADE
# ============================================


def test_phase11_upgrade_and_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    command.upgrade(
        migration_config,
        "head",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        for table_name in (
            "products",
            "remedies",
            "ingredients",
        ):
            assert table_name in inspector.get_table_names()

            columns = {column["name"] for column in inspector.get_columns(table_name)}

            assert {
                "concept_id",
                "status",
                "version",
                "source_reference",
                "evidence_notes",
            } <= columns

            assert any(
                index["column_names"] == ["status"]
                for index in inspector.get_indexes(table_name)
            )

            assert_foreign_key(
                inspector,
                table_name,
                "concept_id",
                "medical_concepts",
                "id",
            )

            assert_check_constraints(
                inspector,
                table_name,
                {
                    f"ck_{table_name}_catalog_status",
                    f"ck_{table_name}_catalog_version",
                },
            )

        assert_check_constraints(
            inspector,
            "ingredients",
            {
                "ck_ingredients_reference_amount_positive",
                "ck_ingredients_reference_amount_complete",
            },
        )

        command.downgrade(
            migration_config,
            "0005",
        )

        remaining_tables = set(inspect(engine).get_table_names())

        removed_tables = CATALOG_TABLES | RELATIONSHIP_TABLES | FORMULATION_TABLES

        assert not removed_tables & remaining_tables

        assert CLINICAL_TABLES <= remaining_tables

        assert_database_revision(
            engine,
            "0005",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 20 - PHASE 11 POSTGRESQL SQL
# ============================================


def test_phase11_postgresql_sql_compiles_offline(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sql = compile_postgresql_sql(
        migration_config,
        monkeypatch,
        "0005:0006",
    )

    assert_sql_contains(
        sql,
        {
            "CREATE TABLE products",
            "CREATE TABLE remedies",
            "CREATE TABLE ingredients",
            "NUMERIC(18, 6)",
            "ck_ingredients_reference_amount_complete",
        },
    )


# ============================================
# TEST 21 - PHASE 12 REVISION
# ============================================


def test_phase12_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0007",
        "0006",
    )


# ============================================
# TEST 22 - PHASE 12 UPGRADE AND DOWNGRADE
# ============================================


def test_phase12_upgrade_and_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify health issue symptom relationship schema,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(
        migration_config,
        "0006",
    )

    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())

        assert "disease_symptoms" not in previous_tables

        command.upgrade(
            migration_config,
            "0007",
        )

        inspector = inspect(engine)

        assert set(inspector.get_table_names()) == previous_tables | {
            "disease_symptoms"
        }

        assert_relationship_schema(
            inspector,
            table_name="disease_symptoms",
            source_column="health_issue_id",
            source_table="health_issues",
            target_column="symptom_id",
            target_table="symptoms",
            unique_name="uq_disease_symptoms_pair_type",
            additional_optional={
                "strength",
                "qualifier",
            },
            additional_checks={
                "relationship_strength",
            },
            include_type_status=False,
        )

        assert_database_revision(
            engine,
            "0007",
        )

        command.downgrade(
            migration_config,
            "0006",
        )

        remaining_tables = set(inspect(engine).get_table_names())

        assert remaining_tables == previous_tables

        assert "disease_symptoms" not in remaining_tables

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

        assert_database_revision(
            engine,
            "0006",
        )

        command.upgrade(
            migration_config,
            "0007",
        )

        assert "disease_symptoms" in inspect(engine).get_table_names()

    finally:
        engine.dispose()


# ============================================
# TEST 23 - PHASE 12 POSTGRESQL SQL
# ============================================


def test_phase12_postgresql_sql_compiles_offline(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Compile Phase 12 PostgreSQL SQL
    without connecting to a live database.
    """

    sql = compile_postgresql_sql(
        migration_config,
        monkeypatch,
        "0006:0007",
    )

    expected_fragments = {
        "CREATE TABLE disease_symptoms",
        "REFERENCES health_issues",
        "REFERENCES symptoms",
        "ON DELETE RESTRICT",
        "uq_disease_symptoms_pair_type",
    }

    expected_fragments |= relationship_check_names(
        "disease_symptoms",
        {"relationship_strength"},
    )

    expected_fragments |= set(
        relationship_index_definitions(
            "disease_symptoms",
            "health_issue_id",
            "symptom_id",
            include_type_status=False,
        )
    )

    assert_sql_contains(
        sql,
        expected_fragments,
    )


# ============================================
# TEST 24 - PHASE 13 REVISION
# ============================================


def test_phase13_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0008",
        "0007",
    )


# ============================================
# TEST 25 - PHASE 13 UPGRADE AND DOWNGRADE
# ============================================


def test_phase13_upgrade_and_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify health issue product relationship schema,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(
        migration_config,
        "0007",
    )

    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())

        assert "health_issue_products" not in previous_tables

        command.upgrade(
            migration_config,
            "0008",
        )

        inspector = inspect(engine)

        assert set(inspector.get_table_names()) == previous_tables | {
            "health_issue_products",
        }

        assert_relationship_schema(
            inspector,
            table_name="health_issue_products",
            source_column="health_issue_id",
            source_table="health_issues",
            target_column="product_id",
            target_table="products",
            unique_name="uq_health_issue_products_scope",
            additional_required=(PRODUCT_RELATIONSHIP_COLUMNS),
            additional_unique={
                "region",
                "formulation",
            },
            additional_checks=(PRODUCT_RELATIONSHIP_CHECKS),
        )

        assert_database_revision(
            engine,
            "0008",
        )

        command.downgrade(
            migration_config,
            "0007",
        )

        remaining_tables = set(inspect(engine).get_table_names())

        assert remaining_tables == previous_tables

        assert "health_issue_products" not in remaining_tables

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

        assert_database_revision(
            engine,
            "0007",
        )

        command.upgrade(
            migration_config,
            "0008",
        )

        assert "health_issue_products" in inspect(engine).get_table_names()

        assert_database_revision(
            engine,
            "0008",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 26 - PHASE 13 POSTGRESQL SQL
# ============================================


def test_phase13_postgresql_sql_compiles_offline(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Compile Phase 13 PostgreSQL migration SQL.
    """

    sql = compile_postgresql_sql(
        migration_config,
        monkeypatch,
        "0007:0008",
    )

    expected_fragments = {
        "CREATE TABLE health_issue_products",
        "REFERENCES health_issues",
        "REFERENCES products",
        "ON DELETE RESTRICT",
        "intended_use",
        "conditional",
        "not_recommended",
        "uq_health_issue_products_scope",
    }

    expected_fragments |= relationship_check_names(
        "health_issue_products",
        PRODUCT_RELATIONSHIP_CHECKS,
    )

    expected_fragments |= set(
        relationship_index_definitions(
            "health_issue_products",
            "health_issue_id",
            "product_id",
        )
    )

    assert_sql_contains(
        sql,
        expected_fragments,
    )


# ============================================
# TEST 27 - PHASE 14 REVISION
# ============================================


def test_phase14_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0009",
        "0008",
    )


# ============================================
# TEST 28 - PHASE 14 UPGRADE AND DOWNGRADE
# ============================================


def test_phase14_upgrade_and_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify health issue remedy relationship schema,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(
        migration_config,
        "0008",
    )

    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())

        assert "health_issue_remedies" not in previous_tables

        command.upgrade(
            migration_config,
            "0009",
        )

        inspector = inspect(engine)

        assert set(inspector.get_table_names()) == previous_tables | {
            "health_issue_remedies",
        }

        assert_relationship_schema(
            inspector,
            table_name="health_issue_remedies",
            source_column="health_issue_id",
            source_table="health_issues",
            target_column="remedy_id",
            target_table="remedies",
            unique_name=("uq_health_issue_remedies_pair_type"),
            additional_checks={
                "relationship_limitations",
            },
        )

        assert_database_revision(
            engine,
            "0009",
        )

        command.downgrade(
            migration_config,
            "0008",
        )

        remaining_tables = set(inspect(engine).get_table_names())

        assert remaining_tables == previous_tables

        assert "health_issue_remedies" not in remaining_tables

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

        assert_database_revision(
            engine,
            "0008",
        )

        command.upgrade(
            migration_config,
            "0009",
        )

        assert "health_issue_remedies" in inspect(engine).get_table_names()

        assert_database_revision(
            engine,
            "0009",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 29 - PHASE 14 POSTGRESQL SQL
# ============================================


def test_phase14_postgresql_sql_compiles_offline(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Compile Phase 14 PostgreSQL migration SQL.
    """

    sql = compile_postgresql_sql(
        migration_config,
        monkeypatch,
        "0008:0009",
    )

    expected_fragments = {
        "CREATE TABLE health_issue_remedies",
        "REFERENCES health_issues",
        "REFERENCES remedies",
        "ON DELETE RESTRICT",
        "helps",
        "avoid",
        "caution",
        "applicability",
        "limitations",
        "source_reference",
        "evidence_notes",
        "version",
        "reviewed_by",
        "review_notes",
        "reviewed_at",
        "uq_health_issue_remedies_pair_type",
    }

    expected_fragments |= relationship_check_names(
        "health_issue_remedies",
        {"relationship_limitations"},
    )

    expected_fragments |= set(
        relationship_index_definitions(
            "health_issue_remedies",
            "health_issue_id",
            "remedy_id",
        )
    )

    assert_sql_contains(
        sql,
        expected_fragments,
    )


# ============================================
# TEST 30 - PHASE 15 REVISION
# ============================================


def test_phase15_revision_exists(
    migration_config: Config,
) -> None:
    assert_revision(
        migration_config,
        "0010",
        "0009",
    )


# ============================================
# TEST 31 - PHASE 15 UPGRADE AND DOWNGRADE
# ============================================


def test_phase15_upgrade_and_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify symptom product and symptom remedy relationship
    schemas, foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(
        migration_config,
        "0009",
    )

    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())

        new_tables = {
            "symptom_products",
            "symptom_remedies",
        }

        assert not new_tables & previous_tables

        command.upgrade(
            migration_config,
            "0010",
        )

        inspector = inspect(engine)

        assert set(inspector.get_table_names()) == previous_tables | new_tables

        # ============================================
        # SYMPTOM PRODUCT RELATIONSHIP
        # ============================================

        assert_relationship_schema(
            inspector,
            table_name="symptom_products",
            source_column="symptom_id",
            source_table="symptoms",
            target_column="product_id",
            target_table="products",
            unique_name="uq_symptom_products_pair_scope",
            additional_required=(PRODUCT_RELATIONSHIP_COLUMNS),
            additional_optional={
                "qualifier",
            },
            additional_unique={
                "region",
                "formulation",
            },
            additional_checks=(PRODUCT_RELATIONSHIP_CHECKS),
        )

        # ============================================
        # SYMPTOM REMEDY RELATIONSHIP
        # ============================================

        assert_relationship_schema(
            inspector,
            table_name="symptom_remedies",
            source_column="symptom_id",
            source_table="symptoms",
            target_column="remedy_id",
            target_table="remedies",
            unique_name="uq_symptom_remedies_pair_type",
            additional_optional={
                "qualifier",
            },
            additional_checks={
                "relationship_limitations",
            },
        )

        assert_database_revision(
            engine,
            "0010",
        )

        # Downgrade Phase 15 -> Phase 14.

        command.downgrade(
            migration_config,
            "0009",
        )

        remaining_tables = set(inspect(engine).get_table_names())

        assert not new_tables & remaining_tables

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

        assert_database_revision(
            engine,
            "0009",
        )

        # Verify Phase 15 can be upgraded again.

        command.upgrade(
            migration_config,
            "0010",
        )

        upgraded_tables = set(inspect(engine).get_table_names())

        assert upgraded_tables == (previous_tables | new_tables)

        assert_database_revision(
            engine,
            "0010",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 32 - PHASE 15 POSTGRESQL SQL
# ============================================


def test_phase15_postgresql_sql_compiles_offline(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Compile Phase 15 PostgreSQL migration SQL
    without connecting to a live database.
    """

    sql = compile_postgresql_sql(
        migration_config,
        monkeypatch,
        "0009:0010",
    )

    expected_fragments = {
        "CREATE TABLE symptom_products",
        "CREATE TABLE symptom_remedies",
        "REFERENCES symptoms",
        "REFERENCES products",
        "REFERENCES remedies",
        "ON DELETE RESTRICT",
        "intended_use",
        "conditional",
        "not_recommended",
        "helps",
        "avoid",
        "caution",
        "qualifier",
        "applicability",
        "limitations",
        "source_reference",
        "evidence_notes",
        "region",
        "formulation",
        "version",
        "reviewed_by",
        "review_notes",
        "reviewed_at",
        "uq_symptom_products_pair_scope",
        "uq_symptom_remedies_pair_type",
    }

    expected_fragments |= relationship_check_names(
        "symptom_products",
        PRODUCT_RELATIONSHIP_CHECKS,
    )

    expected_fragments |= relationship_check_names(
        "symptom_remedies",
        {"relationship_limitations"},
    )

    expected_fragments |= set(
        relationship_index_definitions(
            "symptom_products",
            "symptom_id",
            "product_id",
        )
    )

    expected_fragments |= set(
        relationship_index_definitions(
            "symptom_remedies",
            "symptom_id",
            "remedy_id",
        )
    )

    assert_sql_contains(
        sql,
        expected_fragments,
    )


# ============================================
# TEST 33 - PHASE 16 REVISION
# ============================================


def test_phase16_revision_exists(
    migration_config: Config,
) -> None:
    """
    Verify Phase 16 follows Phase 15.

    Revision:
        0011

    Parent revision:
        0010
    """

    assert_revision(
        migration_config,
        "0011",
        "0010",
    )


# ============================================
# TEST 34 - PHASE 16 ORM METADATA
# ============================================


def test_phase16_metadata() -> None:
    """
    Verify formulation ORM models are registered
    with the central SQLAlchemy metadata.
    """

    assert FORMULATION_TABLES <= set(Base.metadata.tables)

    formulation_table = Base.metadata.tables["formulation_versions"]

    ingredient_table = Base.metadata.tables["product_ingredients"]

    assert set(formulation_table.columns.keys()) == (
        FORMULATION_REQUIRED_COLUMNS | FORMULATION_OPTIONAL_COLUMNS
    )

    assert set(ingredient_table.columns.keys()) == (
        PRODUCT_INGREDIENT_REQUIRED_COLUMNS | PRODUCT_INGREDIENT_OPTIONAL_COLUMNS
    )

    # Verify exact decimal precision.

    serving_amount_type = formulation_table.c.serving_amount.type

    ingredient_amount_type = ingredient_table.c.amount.type

    assert serving_amount_type.precision == 18
    assert serving_amount_type.scale == 6
    assert serving_amount_type.asdecimal is True

    assert ingredient_amount_type.precision == 18
    assert ingredient_amount_type.scale == 6
    assert ingredient_amount_type.asdecimal is True

    # Unknown ingredient amounts remain nullable.

    assert ingredient_table.c.amount.nullable is True

    assert ingredient_table.c.unit.nullable is True

    # Serving information is required.

    assert formulation_table.c.serving_amount.nullable is False

    assert formulation_table.c.serving_unit.nullable is False

    assert formulation_table.c.serving_basis.nullable is False


# ============================================
# TEST 35 - PHASE 16 UPGRADE AND DOWNGRADE
# ============================================


def test_phase16_upgrade_and_downgrade(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify product ingredient formulation tables,
    exact amounts, serving basis, versioning,
    foreign keys, constraints, indexes and downgrade.
    """

    command.upgrade(
        migration_config,
        "0010",
    )

    engine = create_engine(isolated_migration_database)

    try:
        previous_tables = set(inspect(engine).get_table_names())

        assert not (FORMULATION_TABLES & previous_tables)

        # Upgrade Phase 15 -> Phase 16.

        command.upgrade(
            migration_config,
            "0011",
        )

        inspector = inspect(engine)

        current_tables = set(inspector.get_table_names())

        assert current_tables == (previous_tables | FORMULATION_TABLES)

        # ============================================
        # FORMULATION VERSION TABLE
        # ============================================

        assert_table_columns(
            inspector,
            "formulation_versions",
            FORMULATION_REQUIRED_COLUMNS,
            FORMULATION_OPTIONAL_COLUMNS,
        )

        assert_primary_key(
            inspector,
            "formulation_versions",
            ["id"],
        )

        # Product ownership.

        assert_foreign_key(
            inspector,
            "formulation_versions",
            "product_id",
            "products",
            "concept_id",
            ondelete="RESTRICT",
        )

        # Formulation version lineage.

        assert_foreign_key(
            inspector,
            "formulation_versions",
            "supersedes_id",
            "formulation_versions",
            "id",
            ondelete="RESTRICT",
        )

        # Prevent duplicate formulation versions
        # within the same product.

        assert_unique_constraint(
            inspector,
            "formulation_versions",
            "uq_formulation_versions_product_version",
            {
                "product_id",
                "version",
            },
        )

        assert_check_constraints(
            inspector,
            "formulation_versions",
            FORMULATION_CHECKS,
        )

        assert_indexes(
            inspector,
            "formulation_versions",
            {
                "ix_formulation_versions_product_status": [
                    "product_id",
                    "status",
                ],
            },
        )

        # Verify serving amount precision.

        formulation_columns = {
            column["name"]: column
            for column in inspector.get_columns("formulation_versions")
        }

        serving_amount_type = formulation_columns["serving_amount"]["type"]

        assert serving_amount_type.precision == 18
        assert serving_amount_type.scale == 6

        # ============================================
        # PRODUCT INGREDIENT TABLE
        # ============================================

        assert_table_columns(
            inspector,
            "product_ingredients",
            PRODUCT_INGREDIENT_REQUIRED_COLUMNS,
            PRODUCT_INGREDIENT_OPTIONAL_COLUMNS,
        )

        assert_primary_key(
            inspector,
            "product_ingredients",
            ["id"],
        )

        # An ingredient must belong to an exact
        # formulation version.

        assert_foreign_key(
            inspector,
            "product_ingredients",
            "formulation_version_id",
            "formulation_versions",
            "id",
            ondelete="RESTRICT",
        )

        # Ingredient identity must reference
        # the existing ingredient catalog.

        assert_foreign_key(
            inspector,
            "product_ingredients",
            "ingredient_id",
            "ingredients",
            "concept_id",
            ondelete="RESTRICT",
        )

        # Prevent duplicate ingredients
        # within the same formulation version.

        assert_unique_constraint(
            inspector,
            "product_ingredients",
            ("uq_product_ingredients_version_ingredient"),
            {
                "formulation_version_id",
                "ingredient_id",
            },
        )

        assert_check_constraints(
            inspector,
            "product_ingredients",
            PRODUCT_INGREDIENT_CHECKS,
        )

        assert_indexes(
            inspector,
            "product_ingredients",
            {
                "ix_product_ingredients_ingredient_id": [
                    "ingredient_id",
                ],
            },
        )

        # Verify exact ingredient dosage precision.

        ingredient_columns = {
            column["name"]: column
            for column in inspector.get_columns("product_ingredients")
        }

        ingredient_amount_type = ingredient_columns["amount"]["type"]

        assert ingredient_amount_type.precision == 18
        assert ingredient_amount_type.scale == 6

        # Unknown dosage must not be represented
        # as a required or default zero amount.

        assert ingredient_columns["amount"]["nullable"] is True

        assert ingredient_columns["unit"]["nullable"] is True

        assert ingredient_columns["amount"]["default"] is None

        assert ingredient_columns["unit"]["default"] is None

        # Confirm current database revision.

        assert_database_revision(
            engine,
            "0011",
        )

        # ============================================
        # PHASE 16 DOWNGRADE
        # ============================================

        command.downgrade(
            migration_config,
            "0010",
        )

        remaining_tables = set(inspect(engine).get_table_names())

        assert not (FORMULATION_TABLES & remaining_tables)

        assert remaining_tables == previous_tables

        # All previous clinical entities,
        # catalog entities and relationships remain.

        assert (
            EXPECTED_TABLES - FORMULATION_TABLES - DOCUMENT_TABLES
        ) <= remaining_tables

        assert_database_revision(
            engine,
            "0010",
        )

        # ============================================
        # PHASE 16 RE-UPGRADE
        # ============================================

        command.upgrade(
            migration_config,
            "0011",
        )

        upgraded_tables = set(inspect(engine).get_table_names())

        assert upgraded_tables == (previous_tables | FORMULATION_TABLES)

        assert_database_revision(
            engine,
            "0011",
        )

    finally:
        engine.dispose()


# ============================================
# TEST 36 - PHASE 16 POSTGRESQL SQL
# ============================================


def test_phase16_postgresql_sql_compiles_offline(
    migration_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Compile Phase 16 PostgreSQL migration SQL.

    Verify:
        - Formulation version table.
        - Product ingredient table.
        - Foreign key relationships.
        - Exact decimal dosage precision.
        - Serving basis.
        - Versioning metadata.
        - Database constraints.
        - Database indexes.
        - Immutability trigger declarations.
        - Row-level security declarations.

    No PostgreSQL database connection is required.
    """

    sql = compile_postgresql_sql(
        migration_config,
        monkeypatch,
        "0010:0011",
    )

    # ============================================
    # TABLES AND FOREIGN KEYS
    # ============================================

    expected_fragments = {
        "CREATE TABLE formulation_versions",
        "CREATE TABLE product_ingredients",
        "REFERENCES products",
        "REFERENCES ingredients",
        "REFERENCES formulation_versions",
        "ON DELETE RESTRICT",
    }

    # ============================================
    # EXACT DECIMAL PRECISION
    # ============================================

    expected_fragments |= {
        "NUMERIC(18, 6)",
        "serving_amount",
        "serving_unit",
        "serving_basis",
        "amount",
        "unit",
    }

    # ============================================
    # VERSIONING AND REVIEW METADATA
    # ============================================

    expected_fragments |= {
        "product_id",
        "formulation_version_id",
        "ingredient_id",
        "supersedes_id",
        "version",
        "revision",
        "status",
        "draft",
        "in_review",
        "approved",
        "created_by",
        "updated_by",
        "reviewed_by",
        "review_notes",
        "reviewed_at",
        "source_reference",
        "ingredient_role",
        "preparation",
    }

    # ============================================
    # UNIQUE CONSTRAINTS
    # ============================================

    expected_fragments |= {
        "uq_formulation_versions_product_version",
        "uq_product_ingredients_version_ingredient",
    }

    # ============================================
    # DATABASE CHECK CONSTRAINTS
    # ============================================

    expected_fragments |= FORMULATION_CHECKS

    expected_fragments |= PRODUCT_INGREDIENT_CHECKS

    # ============================================
    # DATABASE INDEXES
    # ============================================

    expected_fragments |= {
        "ix_formulation_versions_product_status",
        "ix_product_ingredients_ingredient_id",
    }

    # ============================================
    # APPROVED FORMULATION IMMUTABILITY
    # ============================================

    expected_fragments |= {
        "protect_approved_formulation",
        "protect_approved_formulation_ingredients",
        "trg_protect_approved_formulation",
        "trg_protect_approved_formulation_ingredients",
        "BEFORE UPDATE OR DELETE",
        "BEFORE INSERT OR UPDATE OR DELETE",
        "FOR EACH ROW",
        "EXECUTE FUNCTION",
        "LANGUAGE plpgsql",
        "Approved formulations are immutable",
        ("Approved formulation ingredients are immutable"),
        "Ingredients may only be written to drafts",
    }

    # ============================================
    # SUPABASE ROW LEVEL SECURITY
    # ============================================

    expected_fragments |= {
        "ALTER TABLE formulation_versions",
        "ALTER TABLE product_ingredients",
        "ENABLE ROW LEVEL SECURITY",
    }

    assert_sql_contains(
        sql,
        expected_fragments,
    )

    # Verify exact dosage precision exists for
    # both serving amounts and ingredient amounts.

    assert sql.count("NUMERIC(18, 6)") >= 2

    # Verify RLS is enabled for both new tables.

    normalized_sql = " ".join(sql.split())

    assert (
        "ALTER TABLE formulation_versions ENABLE ROW LEVEL SECURITY" in normalized_sql
    )

    assert "ALTER TABLE product_ingredients ENABLE ROW LEVEL SECURITY" in normalized_sql


# ============================================
# TEST 37 - PHASE 16 COMPLETE MIGRATION CHAIN
# ============================================


def test_phase16_complete_migration_chain(
    migration_config: Config,
) -> None:
    """
    Verify the complete migration chain remains linear.

    Phase 16 must not create a second branch
    or break any previous migration parent.
    """

    script = ScriptDirectory.from_config(migration_config)

    expected_revisions = [
        "0012",
        "0011",
        "0010",
        "0009",
        "0008",
        "0007",
        "0006",
        "0005",
        "0004",
        "0003",
        "0002",
        "0001",
    ]

    actual_revisions = [revision.revision for revision in script.walk_revisions()]

    assert actual_revisions == expected_revisions

    assert script.get_heads() == [CURRENT_HEAD]

    assert script.get_bases() == ["0001"]

    for index, revision_id in enumerate(expected_revisions):
        revision = script.get_revision(revision_id)

        assert revision is not None

        if index == len(expected_revisions) - 1:
            assert revision.down_revision is None
        else:
            assert revision.down_revision == (expected_revisions[index + 1])


# ============================================
# TEST 38 - PHASE 16 FULL HEAD TABLE CONTRACT
# ============================================


def test_phase16_full_head_table_contract(
    migration_config: Config,
    isolated_migration_database: str,
) -> None:
    """
    Verify a clean database can upgrade through
    all migrations to the Phase 16 head.

    No previous phase table should be missing.
    """

    command.upgrade(
        migration_config,
        "head",
    )

    engine = create_engine(isolated_migration_database)

    try:
        inspector = inspect(engine)

        actual_tables = set(inspector.get_table_names())

        assert actual_tables == (EXPECTED_TABLES | {"alembic_version"})

        assert FORMULATION_TABLES <= actual_tables

        assert RELATIONSHIP_TABLES <= actual_tables

        assert CATALOG_TABLES <= actual_tables

        assert CLINICAL_TABLES <= actual_tables

        assert AUTH_TABLES <= actual_tables

        assert_database_revision(
            engine,
            CURRENT_HEAD,
        )

    finally:
        engine.dispose()


def test_phase17_document_registry(migration_config, isolated_migration_database):
    """Check upgrade, version lineage constraints, and isolated downgrade."""
    assert_revision(migration_config, "0012", "0011")
    command.upgrade(migration_config, "0011")
    engine = create_engine(isolated_migration_database)
    try:
        before = set(inspect(engine).get_table_names())
        command.upgrade(migration_config, "0012")
        inspector = inspect(engine)
        assert set(inspector.get_table_names()) == before | DOCUMENT_TABLES
        uniques = {
            tuple(item["column_names"])
            for item in inspector.get_unique_constraints("document_versions")
        }
        assert ("document_id", "version") in uniques
        assert ("document_id", "id") in uniques
        assert ("document_id", "supersedes_id") in uniques
        assert any(
            item["constrained_columns"] == ["document_id", "supersedes_id"]
            and item["referred_table"] == "document_versions"
            for item in inspector.get_foreign_keys("document_versions")
        )
        assert_database_revision(engine, "0012")
        command.downgrade(migration_config, "0011")
        assert set(inspect(engine).get_table_names()) == before
        assert_database_revision(engine, "0011")
        command.upgrade(migration_config, "0012")
        assert set(inspect(engine).get_table_names()) == before | DOCUMENT_TABLES
    finally:
        engine.dispose()


def test_phase17_postgresql_sql_compiles_offline(migration_config, monkeypatch):
    sql = compile_postgresql_sql(migration_config, monkeypatch, "0011:0012")
    assert_sql_contains(
        sql,
        {
            "CREATE TABLE documents",
            "CREATE TABLE document_versions",
            "CREATE FUNCTION protect_document_version()",
            "CREATE TRIGGER trg_protect_document_version",
            "Document metadata versions are immutable",
            "Document versions cannot be deleted",
            "Invalid document version lineage",
        },
    )
    normalized_sql = " ".join(sql.split())
    for table in DOCUMENT_TABLES:
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY" in normalized_sql


# ============================================
# TEST 39 - PHASE 16 ORM FOREIGN KEY CONTRACT
# ============================================


def test_phase16_orm_foreign_key_contract() -> None:
    """
    Verify ORM foreign key definitions match
    the formulation migration contract.
    """

    formulation_table = Base.metadata.tables["formulation_versions"]

    ingredient_table = Base.metadata.tables["product_ingredients"]

    formulation_foreign_keys = {
        (
            foreign_key.parent.name,
            foreign_key.target_fullname,
            foreign_key.ondelete,
        )
        for foreign_key in formulation_table.foreign_keys
    }

    assert {
        (
            "product_id",
            "products.concept_id",
            "RESTRICT",
        ),
        (
            "supersedes_id",
            "formulation_versions.id",
            "RESTRICT",
        ),
    } <= formulation_foreign_keys

    ingredient_foreign_keys = {
        (
            foreign_key.parent.name,
            foreign_key.target_fullname,
            foreign_key.ondelete,
        )
        for foreign_key in ingredient_table.foreign_keys
    }

    assert {
        (
            "formulation_version_id",
            "formulation_versions.id",
            "RESTRICT",
        ),
        (
            "ingredient_id",
            "ingredients.concept_id",
            "RESTRICT",
        ),
    } <= ingredient_foreign_keys


# ============================================
# TEST 40 - PHASE 16 FORMULATION CONSTRAINTS
# ============================================


def test_phase16_orm_constraint_contract() -> None:
    """
    Verify the formulation ORM metadata contains
    required constraints and indexes.
    """

    formulation_table = Base.metadata.tables["formulation_versions"]

    ingredient_table = Base.metadata.tables["product_ingredients"]

    formulation_constraints = {
        constraint.name for constraint in formulation_table.constraints
    }

    ingredient_constraints = {
        constraint.name for constraint in ingredient_table.constraints
    }

    assert FORMULATION_CHECKS <= formulation_constraints

    assert PRODUCT_INGREDIENT_CHECKS <= ingredient_constraints

    assert "uq_formulation_versions_product_version" in formulation_constraints

    assert "uq_product_ingredients_version_ingredient" in ingredient_constraints

    formulation_indexes = {index.name for index in formulation_table.indexes}

    ingredient_indexes = {index.name for index in ingredient_table.indexes}

    assert "ix_formulation_versions_product_status" in formulation_indexes

    assert "ix_product_ingredients_ingredient_id" in ingredient_indexes
