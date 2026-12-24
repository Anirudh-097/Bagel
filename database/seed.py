"""Seed the local Bagel database with starter data."""

import sqlite3

from database.db import DEFAULT_DB_PATH, get_connection, initialize_database

DEFAULT_ACCOUNT_NAME = "Cash"
DEFAULT_ACCOUNT_KIND = "cash"

DEFAULT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Rent", "must"),
    ("Loan Repayment", "must"),
    ("Groceries", "need"),
    ("Public Transport", "need"),
    ("Entertainment", "want"),
    ("Shopping", "want"),
)


def seed_defaults(connection: sqlite3.Connection) -> None:
    """Insert a starter account and default categories when they are missing."""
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

        for name, nature in DEFAULT_CATEGORIES:
            connection.execute(
                """
                INSERT INTO categories (name, nature)
                SELECT ?, ?
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM categories
                    WHERE parent_id IS NULL
                      AND name = ? COLLATE NOCASE
                )
                """,
                (name, nature, name),
            )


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
