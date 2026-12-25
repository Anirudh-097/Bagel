"""Tests for database setup, schema creation and constraints."""

from pathlib import Path
import sqlite3

import pytest

from database.db import get_connection, initialize_database
from services.budget_service import BudgetService


def insert_account(connection: sqlite3.Connection, name: str = "Cash") -> int:
    cursor = connection.execute(
        "INSERT INTO accounts (name) VALUES (?)",
        (name,),
    )
    connection.commit()
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def insert_category(
    connection: sqlite3.Connection,
    name: str = "Groceries",
    nature: str = "need",
    parent_id: int | None = None,
) -> int:
    cursor = connection.execute(
        "INSERT INTO categories (name, nature, parent_id) VALUES (?, ?, ?)",
        (name, nature, parent_id),
    )
    connection.commit()
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def test_get_connection_configures_connection() -> None:
    connection = get_connection(":memory:")
    try:
        assert connection.row_factory is sqlite3.Row
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        connection.close()


def test_get_connection_creates_parent_directories(tmp_path: Path) -> None:
    database_path = tmp_path / "nested" / "data" / "bagel.db"

    connection = get_connection(database_path)
    initialize_database(connection)
    connection.close()

    assert database_path.exists()


def test_initialize_database_creates_expected_tables(
    connection: sqlite3.Connection,
) -> None:
    tables = {
        row["name"]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            """
        )
    }

    assert tables == {
        "accounts",
        "budgets",
        "categories",
        "settings",
        "transactions",
    }


def test_initialize_database_is_idempotent(connection: sqlite3.Connection) -> None:
    initialize_database(connection)

    account_count = connection.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    assert account_count == 0


def test_foreign_keys_are_enforced(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO transactions (account_id, type, amount_paise, occurred_on)
            VALUES (?, 'income', ?, ?)
            """,
            (999, 1000, "2026-12-24"),
        )


def test_account_name_must_not_be_empty(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("INSERT INTO accounts (name) VALUES (?)", ("   ",))


def test_account_names_are_unique_case_insensitively(
    connection: sqlite3.Connection,
) -> None:
    insert_account(connection, "Cash")

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("INSERT INTO accounts (name) VALUES (?)", ("cash",))


def test_account_kind_must_be_supported(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO accounts (name, kind) VALUES (?, ?)",
            ("Crypto", "crypto"),
        )


def test_category_nature_must_be_supported(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_category(connection, nature="optional")


def test_category_parent_must_exist(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_category(connection, name="Child", parent_id=999)


def test_category_cannot_be_its_own_parent(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO categories (id, name, nature, parent_id)
            VALUES (1, 'Self', 'need', 1)
            """
        )


def test_category_names_are_unique_within_same_parent(
    connection: sqlite3.Connection,
) -> None:
    parent_id = insert_category(connection, "Food", "need")
    insert_category(connection, "Groceries", "need", parent_id)

    with pytest.raises(sqlite3.IntegrityError):
        insert_category(connection, "groceries", "need", parent_id)


def test_transaction_amount_must_be_positive(connection: sqlite3.Connection) -> None:
    account_id = insert_account(connection)

    for amount_paise in (0, -100):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO transactions (account_id, type, amount_paise, occurred_on)
                VALUES (?, 'income', ?, ?)
                """,
                (account_id, amount_paise, "2026-12-24"),
            )


def test_expense_requires_category(connection: sqlite3.Connection) -> None:
    account_id = insert_account(connection)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO transactions (account_id, type, amount_paise, occurred_on)
            VALUES (?, 'expense', ?, ?)
            """,
            (account_id, 5000, "2026-12-24"),
        )


def test_transaction_date_must_be_valid_iso_date(
    connection: sqlite3.Connection,
) -> None:
    account_id = insert_account(connection)

    for invalid_date in ("2024-02-30", "24-12-2026", "not-a-date"):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO transactions (account_id, type, amount_paise, occurred_on)
                VALUES (?, 'income', ?, ?)
                """,
                (account_id, 1000, invalid_date),
            )


def test_valid_expense_can_be_persisted(connection: sqlite3.Connection) -> None:
    account_id = insert_account(connection)
    category_id = insert_category(connection)

    connection.execute(
        """
        INSERT INTO transactions (
            account_id, category_id, type, amount_paise, occurred_on, note
        )
        VALUES (?, ?, 'expense', ?, ?, ?)
        """,
        (account_id, category_id, 15050, "2026-12-24", "Weekly shop"),
    )
    connection.commit()

    row = connection.execute(
        "SELECT * FROM transactions WHERE category_id = ?",
        (category_id,),
    ).fetchone()
    assert row["amount_paise"] == 15050
    assert row["occurred_on"] == "2026-12-24"
    assert row["note"] == "Weekly shop"


def test_transfer_requires_distinct_accounts(connection: sqlite3.Connection) -> None:
    source_id = insert_account(connection, "Cash")
    destination_id = insert_account(connection, "Bank")

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO transactions (
                account_id, type, amount_paise, occurred_on
            )
            VALUES (?, 'transfer', ?, ?)
            """,
            (source_id, 1000, "2026-12-24"),
        )

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO transactions (
                account_id, type, amount_paise, occurred_on, transfer_account_id
            )
            VALUES (?, 'transfer', ?, ?, ?)
            """,
            (source_id, 1000, "2026-12-24", source_id),
        )

    connection.execute(
        """
        INSERT INTO transactions (
            account_id, type, amount_paise, occurred_on, transfer_account_id
        )
        VALUES (?, 'transfer', ?, ?, ?)
        """,
        (source_id, 1000, "2026-12-24", destination_id),
    )
    connection.commit()


def test_transfer_cannot_have_category_or_nature_override(
    connection: sqlite3.Connection,
) -> None:
    source_id = insert_account(connection, "Cash")
    destination_id = insert_account(connection, "Bank")
    category_id = insert_category(connection)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO transactions (
                account_id, category_id, type, amount_paise, occurred_on,
                transfer_account_id
            )
            VALUES (?, ?, 'transfer', ?, ?, ?)
            """,
            (source_id, category_id, 1000, "2026-12-24", destination_id),
        )

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO transactions (
                account_id, type, amount_paise, occurred_on,
                transfer_account_id, nature_override
            )
            VALUES (?, 'transfer', ?, ?, ?, 'need')
            """,
            (source_id, 1000, "2026-12-24", destination_id),
        )


def test_budget_month_must_use_yyyy_mm(connection: sqlite3.Connection) -> None:
    category_id = insert_category(connection)

    for invalid_month in ("2026-13", "2026-1", "202612", "2026-00"):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO budgets (month, category_id, amount_paise)
                VALUES (?, ?, ?)
                """,
                (invalid_month, category_id, 50000),
            )


def test_spending_budget_requires_category_and_positive_amount(
    connection: sqlite3.Connection,
) -> None:
    category_id = insert_category(connection)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO budgets (month, amount_paise) VALUES (?, ?)",
            ("2026-12", 50000),
        )

    for invalid_amount in (0, -100):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO budgets (month, category_id, amount_paise)
                VALUES (?, ?, ?)
                """,
                ("2026-12", category_id, invalid_amount),
            )


def test_savings_target_has_no_category(connection: sqlite3.Connection) -> None:
    category_id = insert_category(connection)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO budgets (month, category_id, amount_paise, kind)
            VALUES (?, ?, ?, 'savings')
            """,
            ("2026-12", category_id, 50000),
        )

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO budgets (
                month, amount_paise, kind, include_descendants
            )
            VALUES (?, ?, 'savings', 1)
            """,
            ("2026-12", 50000),
        )

    connection.execute(
        """
        INSERT INTO budgets (month, amount_paise, kind)
        VALUES (?, ?, 'savings')
        """,
        ("2026-12", 50000),
    )
    connection.commit()


def test_budget_is_unique_per_month_and_category(
    connection: sqlite3.Connection,
) -> None:
    category_id = insert_category(connection)
    connection.execute(
        """
        INSERT INTO budgets (month, category_id, amount_paise)
        VALUES (?, ?, ?)
        """,
        ("2026-12", category_id, 50000),
    )
    connection.commit()

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO budgets (month, category_id, amount_paise)
            VALUES (?, ?, ?)
            """,
            ("2026-12", category_id, 60000),
        )


def test_setting_key_must_not_be_empty(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)",
            ("   ", "value"),
        )


def test_budget_allocation_requires_exactly_one_of_amount_or_percentage(
    connection: sqlite3.Connection,
) -> None:
    category_id = insert_category(connection)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO budgets (month, category_id)
            VALUES (?, ?)
            """,
            ("2026-12", category_id),
        )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO budgets (
                month, category_id, amount_paise, percentage_bps
            )
            VALUES (?, ?, ?, ?)
            """,
            ("2026-12", category_id, 50000, 1000),
        )
    for invalid_percentage in (0, -100, 10001):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO budgets (month, category_id, percentage_bps)
                VALUES (?, ?, ?)
                """,
                ("2026-12", category_id, invalid_percentage),
            )

    connection.execute(
        """
        INSERT INTO budgets (month, category_id, percentage_bps)
        VALUES (?, ?, ?)
        """,
        ("2026-12", category_id, 1000),
    )
    connection.commit()
    row = connection.execute(
        "SELECT amount_paise, percentage_bps FROM budgets"
    ).fetchone()
    assert row["amount_paise"] is None
    assert row["percentage_bps"] == 1000


def test_initialize_database_migrates_legacy_budgets_safely(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(database_path)
    legacy.row_factory = sqlite3.Row
    legacy.executescript(
        """
        CREATE TABLE categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL CHECK (length(trim(name)) > 0),
            parent_id INTEGER REFERENCES categories (id) ON DELETE RESTRICT,
            nature TEXT NOT NULL CHECK (nature IN ('must', 'need', 'want')),
            is_archived INTEGER NOT NULL DEFAULT 0
                CHECK (is_archived IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (parent_id IS NULL OR parent_id <> id)
        );
        CREATE TABLE budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT NOT NULL CHECK (
                month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
                AND substr(month, 6, 2) BETWEEN '01' AND '12'
            ),
            category_id INTEGER REFERENCES categories (id) ON DELETE RESTRICT,
            amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
            kind TEXT NOT NULL DEFAULT 'spending'
                CHECK (kind IN ('spending', 'savings')),
            include_descendants INTEGER NOT NULL DEFAULT 0
                CHECK (include_descendants IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (kind <> 'spending' OR category_id IS NOT NULL),
            CHECK (
                kind <> 'savings'
                OR (category_id IS NULL AND include_descendants = 0)
            )
        );
        CREATE UNIQUE INDEX uq_budgets_category_month
            ON budgets (month, category_id)
            WHERE category_id IS NOT NULL;
        CREATE UNIQUE INDEX uq_budgets_savings_month
            ON budgets (month)
            WHERE kind = 'savings';
        INSERT INTO categories (name, nature) VALUES ('Groceries', 'need');
        INSERT INTO budgets (
            month, category_id, amount_paise, include_descendants, created_at
        )
        VALUES ('2026-12', 1, 50000, 1, '2026-01-02 03:04:05');
        INSERT INTO budgets (month, amount_paise, kind, created_at)
        VALUES ('2026-12', 75000, 'savings', '2026-01-02 03:04:05');
        """
    )
    legacy.commit()
    legacy.close()

    connection = get_connection(database_path)
    try:
        initialize_database(connection)
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(budgets)")
        }
        assert "percentage_bps" in columns
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        rows = connection.execute(
            """
            SELECT id, month, category_id, amount_paise, percentage_bps,
                   kind, include_descendants, created_at
            FROM budgets
            ORDER BY id
            """
        ).fetchall()
        assert [dict(row) for row in rows] == [
            {
                "id": 1,
                "month": "2026-12",
                "category_id": 1,
                "amount_paise": 50000,
                "percentage_bps": None,
                "kind": "spending",
                "include_descendants": 1,
                "created_at": "2026-01-02 03:04:05",
            },
            {
                "id": 2,
                "month": "2026-12",
                "category_id": None,
                "amount_paise": 75000,
                "percentage_bps": None,
                "kind": "savings",
                "include_descendants": 0,
                "created_at": "2026-01-02 03:04:05",
            },
        ]
        service = BudgetService(connection)
        percentage_budget = service.create_budget(
            month="2027-01",
            category_id=1,
            percentage_bps=1250,
        )
        assert percentage_budget.amount_paise is None
        assert percentage_budget.percentage_bps == 1250
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO budgets (month, category_id, amount_paise)
                VALUES ('2026-12', 1, 60000)
                """
            )
        initialize_database(connection)
        assert len(service.list_budgets()) == 3
    finally:
        connection.close()
