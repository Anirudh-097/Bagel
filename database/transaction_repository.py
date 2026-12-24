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


def fetch_transactions(
    connection: sqlite3.Connection,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    transaction_type: str | None = None,
    category_id: int | None = None,
) -> list[Transaction]:
    """Return transactions matching optional filters, newest first."""
    clauses: list[str] = []
    parameters: list[object] = []
    if date_from is not None:
        clauses.append("occurred_on >= ?")
        parameters.append(date_from)
    if date_to is not None:
        clauses.append("occurred_on <= ?")
        parameters.append(date_to)
    if transaction_type is not None:
        clauses.append("type = ?")
        parameters.append(transaction_type)
    if category_id is not None:
        clauses.append("category_id = ?")
        parameters.append(category_id)

    where_clause = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = connection.execute(
        f"""
        SELECT *
        FROM transactions{where_clause}
        ORDER BY occurred_on DESC, id DESC
        """,
        parameters,
    ).fetchall()
    return [_row_to_transaction(row) for row in rows]


def fetch_transaction(
    connection: sqlite3.Connection,
    transaction_id: int,
) -> Transaction | None:
    """Return a single transaction by identifier, or None when missing."""
    row = connection.execute(
        "SELECT * FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_transaction(row)


def update_transaction(
    connection: sqlite3.Connection,
    transaction: Transaction,
) -> bool:
    """Update an existing transaction and report whether a row was changed."""
    if transaction.id is None:
        raise ValueError("Cannot update a transaction without an id.")
    cursor = connection.execute(
        """
        UPDATE transactions
        SET account_id = ?,
            category_id = ?,
            type = ?,
            amount_paise = ?,
            occurred_on = ?,
            transfer_account_id = ?,
            nature_override = ?,
            note = ?
        WHERE id = ?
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
            transaction.id,
        ),
    )
    return cursor.rowcount > 0


def delete_transaction(
    connection: sqlite3.Connection,
    transaction_id: int,
) -> bool:
    """Delete a transaction by identifier and report whether a row was removed."""
    cursor = connection.execute(
        "DELETE FROM transactions WHERE id = ?",
        (transaction_id,),
    )
    return cursor.rowcount > 0
