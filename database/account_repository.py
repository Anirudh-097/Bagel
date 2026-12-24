"""SQLite repository helpers for account records."""

import sqlite3

from models import Account


def account_exists(connection: sqlite3.Connection, account_id: int) -> bool:
    """Return whether an account with the given identifier exists."""
    row = connection.execute(
        "SELECT 1 FROM accounts WHERE id = ?",
        (account_id,),
    ).fetchone()
    return row is not None


def list_accounts(connection: sqlite3.Connection) -> list[Account]:
    """Return active accounts ordered by name."""
    rows = connection.execute(
        """
        SELECT id, name, kind, opening_balance_paise, is_archived
        FROM accounts
        WHERE is_archived = 0
        ORDER BY name COLLATE NOCASE, id
        """
    ).fetchall()
    return [
        Account(
            id=row["id"],
            name=row["name"],
            kind=row["kind"],
            opening_balance_paise=row["opening_balance_paise"],
            is_archived=bool(row["is_archived"]),
        )
        for row in rows
    ]
