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


def _row_to_transaction(row: sqlite3.Row) -> Transaction:
    return Transaction(
        id=row["id"],
        account_id=row["account_id"],
        type=row["type"],
        amount_paise=row["amount_paise"],
        occurred_on=row["occurred_on"],
        category_id=row["category_id"],
        transfer_account_id=row["transfer_account_id"],
        nature_override=row["nature_override"],
        note=row["note"],
    )


def fetch_transactions(connection: sqlite3.Connection) -> list[Transaction]:
    """Return all transactions ordered by date, newest first."""
    rows = connection.execute(
        """
        SELECT *
        FROM transactions
        ORDER BY occurred_on DESC, id DESC
        """
    ).fetchall()
    return [_row_to_transaction(row) for row in rows]
