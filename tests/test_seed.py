"""Tests for default database seeding."""

import sqlite3

from database.seed import (
    DEFAULT_ACCOUNT_NAME,
    DEFAULT_CATEGORIES,
    seed_defaults,
)


def test_seed_defaults_creates_starter_account_and_categories(
    connection: sqlite3.Connection,
) -> None:
    seed_defaults(connection)

    account = connection.execute(
        "SELECT * FROM accounts WHERE name = ?",
        (DEFAULT_ACCOUNT_NAME,),
    ).fetchone()
    assert account is not None
    assert account["kind"] == "cash"
    assert account["opening_balance_paise"] == 0

    categories = {
        row["name"]: row["nature"]
        for row in connection.execute(
            "SELECT name, nature FROM categories WHERE parent_id IS NULL"
        )
    }
    assert categories == dict(DEFAULT_CATEGORIES)


def test_seed_defaults_is_idempotent(connection: sqlite3.Connection) -> None:
    seed_defaults(connection)
    seed_defaults(connection)

    account_count = connection.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    category_count = connection.execute(
        "SELECT COUNT(*) FROM categories"
    ).fetchone()[0]

    assert account_count == 1
    assert category_count == len(DEFAULT_CATEGORIES)
