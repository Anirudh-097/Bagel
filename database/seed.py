"""Seed the local Bagel database with starter data."""

import sqlite3

from database.db import DEFAULT_DB_PATH, get_connection, initialize_database

DEFAULT_ACCOUNT_NAME = "Cash"
DEFAULT_ACCOUNT_KIND = "cash"

# (name, nature, parent name) in parent-before-child order.
DEFAULT_CATEGORIES: tuple[tuple[str, str, str | None], ...] = (
    ("Housing", "must", None),
    ("Rent", "must", "Housing"),
    ("Loan Repayment", "must", "Housing"),
    ("Utilities", "must", "Housing"),
    ("Insurance", "must", "Housing"),
    ("Daily Living", "need", None),
    ("Groceries", "need", "Daily Living"),
    ("Public Transport", "need", "Daily Living"),
    ("Health", "need", "Daily Living"),
    ("Education", "need", "Daily Living"),
    ("Lifestyle", "want", None),
    ("Dining Out", "want", "Lifestyle"),
    ("Entertainment", "want", "Lifestyle"),
    ("Shopping", "want", "Lifestyle"),
    ("Travel", "want", "Lifestyle"),
    ("Subscriptions", "want", "Lifestyle"),
)

# These categories were seeded as flat top-level defaults by earlier versions.
LEGACY_DEFAULT_ROOT_NAMES: frozenset[str] = frozenset(
    {
        "Rent",
        "Loan Repayment",
        "Groceries",
        "Public Transport",
        "Entertainment",
        "Shopping",
    }
)


def _find_category_id(
    connection: sqlite3.Connection,
    name: str,
    parent_id: int | None,
) -> int | None:
    if parent_id is None:
        row = connection.execute(
            """
            SELECT id
            FROM categories
            WHERE parent_id IS NULL
              AND name = ? COLLATE NOCASE
            """,
            (name,),
        ).fetchone()
    else:
        row = connection.execute(
            """
            SELECT id
            FROM categories
            WHERE parent_id = ?
              AND name = ? COLLATE NOCASE
            """,
            (parent_id, name),
        ).fetchone()
    if row is None:
        return None
    return int(row["id"])


def seed_defaults(connection: sqlite3.Connection) -> None:
    """Insert a starter account and default category tree when missing."""
    with connection:
        connection.execute(
            """
            INSERT INTO accounts (name, kind, opening_balance_paise)
            SELECT ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1
                FROM accounts
                WHERE name = ? COLLATE NOCASE
            )
            """,
            (
                DEFAULT_ACCOUNT_NAME,
                DEFAULT_ACCOUNT_KIND,
                0,
                DEFAULT_ACCOUNT_NAME,
            ),
        )

        category_ids: dict[str, int] = {}
        for name, nature, parent_name in DEFAULT_CATEGORIES:
            parent_id = (
                category_ids[parent_name]
                if parent_name is not None
                else None
            )
            existing_id = _find_category_id(connection, name, parent_id)
            if existing_id is not None:
                category_ids[name] = existing_id
                continue

            if parent_name is not None and name in LEGACY_DEFAULT_ROOT_NAMES:
                legacy_id = _find_category_id(connection, name, None)
                if legacy_id is not None:
                    connection.execute(
                        """
                        UPDATE categories
                        SET parent_id = ?
                        WHERE id = ?
                          AND parent_id IS NULL
                        """,
                        (parent_id, legacy_id),
                    )
                    category_ids[name] = legacy_id
                    continue

            cursor = connection.execute(
                """
                INSERT INTO categories (name, nature, parent_id)
                VALUES (?, ?, ?)
                """,
                (name, nature, parent_id),
            )
            if cursor.lastrowid is None:
                raise RuntimeError("Failed to seed default category.")
            category_ids[name] = int(cursor.lastrowid)


def main() -> None:
    """Initialise and seed the default local database."""
    connection = get_connection(DEFAULT_DB_PATH)
    try:
        initialize_database(connection)
        seed_defaults(connection)
    finally:
        connection.close()

    print(f"Seeded database at {DEFAULT_DB_PATH}")


if __name__ == "__main__":
    main()
