"""SQLite repository helpers for account records."""

import sqlite3


def account_exists(connection: sqlite3.Connection, account_id: int) -> bool:
    """Return whether an account with the given identifier exists."""
    row = connection.execute(
        "SELECT 1 FROM accounts WHERE id = ?",
        (account_id,),
    ).fetchone()
    return row is not None
