"""Tests for database setup, schema creation and constraints."""

from pathlib import Path
import sqlite3

import pytest

from database.db import get_connection, initialize_database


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
