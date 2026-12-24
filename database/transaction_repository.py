"""SQLite repository for transaction records."""

import sqlite3

from models import Transaction


def insert_transaction(
    connection: sqlite3.Connection,
    transaction: Transaction,
) -> int:
    """Insert a new transaction and return its generated identifier."""
    cursor = connection.execute(
        """
        INSERT INTO transactions (
            account_id,
            category_id,
            type,
            amount_paise,
            occurred_on,
            transfer_account_id,
            nature_override,
            note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            transaction.account_id,
            transaction.category_id,
            transaction.type,
            transaction.amount_paise,
            transaction.occurred_on,
            transaction.transfer_account_id,
            transaction.nature_override,
            transaction.note,
        ),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("Failed to insert transaction.")
    return int(cursor.lastrowid)
