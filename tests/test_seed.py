"""Tests for default database seeding."""

import sqlite3

from database.seed import (
    DEFAULT_ACCOUNT_NAME,
    DEFAULT_CATEGORIES,
    LEGACY_DEFAULT_ROOT_NAMES,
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

    rows = connection.execute(
        "SELECT id, name, nature, parent_id FROM categories"
    ).fetchall()
    names_by_id = {row["id"]: row["name"] for row in rows}
    categories = {
        (
            row["name"],
            row["nature"],
            names_by_id[row["parent_id"]] if row["parent_id"] else None,
        )
        for row in rows
    }
    assert categories == set(DEFAULT_CATEGORIES)
    assert len(rows) == len(DEFAULT_CATEGORIES)


def test_seed_defaults_builds_expected_parent_groups(
    connection: sqlite3.Connection,
) -> None:
    seed_defaults(connection)

    roots = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM categories WHERE parent_id IS NULL"
        )
    }
    assert roots == {
        name
        for name, _, parent_name in DEFAULT_CATEGORIES
        if parent_name is None
    }
    for parent_name in roots:
        children = {
            row["name"]
            for row in connection.execute(
                """
                SELECT child.name
                FROM categories AS child
                JOIN categories AS parent ON parent.id = child.parent_id
                WHERE parent.name = ?
                """,
                (parent_name,),
            )
        }
        assert children == {
            name
            for name, _, parent in DEFAULT_CATEGORIES
            if parent == parent_name
        }


def test_seed_defaults_is_idempotent(connection: sqlite3.Connection) -> None:
    seed_defaults(connection)
    seed_defaults(connection)

    account_count = connection.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    category_count = connection.execute(
        "SELECT COUNT(*) FROM categories"
    ).fetchone()[0]

    assert account_count == 1
    assert category_count == len(DEFAULT_CATEGORIES)


def test_seed_defaults_preserves_user_edits(connection: sqlite3.Connection) -> None:
    seed_defaults(connection)
    connection.execute(
        "UPDATE categories SET nature = 'want' WHERE name = 'Groceries'"
    )
    connection.execute(
        "INSERT INTO categories (name, nature) VALUES ('Hobbies', 'want')"
    )
    connection.commit()

    seed_defaults(connection)

    row = connection.execute(
        "SELECT nature FROM categories WHERE name = 'Groceries'"
    ).fetchone()
    assert row is not None
    assert row["nature"] == "want"
    assert (
        connection.execute(
            "SELECT COUNT(*) FROM categories WHERE name = 'Hobbies'"
        ).fetchone()[0]
        == 1
    )
    assert (
        connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        == len(DEFAULT_CATEGORIES) + 1
    )


def test_seed_defaults_attaches_legacy_flat_defaults_to_starter_parents(
    connection: sqlite3.Connection,
) -> None:
    legacy_ids: dict[str, int] = {}
    legacy_natures = {
        "Rent": "must",
        "Loan Repayment": "must",
        "Groceries": "need",
        "Public Transport": "need",
        "Entertainment": "want",
        "Shopping": "want",
    }
    assert set(legacy_natures) == LEGACY_DEFAULT_ROOT_NAMES
    for name, nature in legacy_natures.items():
        cursor = connection.execute(
            "INSERT INTO categories (name, nature) VALUES (?, ?)",
            (name, nature),
        )
        assert cursor.lastrowid is not None
        legacy_ids[name] = int(cursor.lastrowid)
    connection.execute(
        "UPDATE categories SET nature = 'must' WHERE name = 'Shopping'"
    )
    connection.commit()

    seed_defaults(connection)

    assert (
        connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        == len(DEFAULT_CATEGORIES)
    )
    for name, legacy_id in legacy_ids.items():
        row = connection.execute(
            """
            SELECT child.id, child.parent_id, child.nature
            FROM categories AS child
            WHERE child.id = ?
            """,
            (legacy_id,),
        ).fetchone()
        assert row is not None
        assert row["parent_id"] is not None
    shopping = connection.execute(
        "SELECT nature FROM categories WHERE id = ?",
        (legacy_ids["Shopping"],),
    ).fetchone()
    assert shopping is not None
    assert shopping["nature"] == "must"
