"""Tests for transaction service and repository behaviour."""

import sqlite3

import pytest

from database.seed import seed_defaults
from services.transaction_service import TransactionService


@pytest.fixture
def seeded_connection(connection: sqlite3.Connection) -> sqlite3.Connection:
    """Provide an in-memory database with the default account and categories."""
    seed_defaults(connection)
    return connection


def account_id(connection: sqlite3.Connection, name: str = "Cash") -> int:
    row = connection.execute(
        "SELECT id FROM accounts WHERE name = ?",
        (name,),
    ).fetchone()
    assert row is not None
    return int(row["id"])


def category_id(
    connection: sqlite3.Connection,
    name: str = "Groceries",
) -> int:
    row = connection.execute(
        "SELECT id FROM categories WHERE name = ?",
        (name,),
    ).fetchone()
    assert row is not None
    return int(row["id"])


def test_create_expense_persists_transaction(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)

    transaction = service.create_transaction(
        account_id=account_id(seeded_connection),
        type="expense",
        amount_paise=15050,
        occurred_on="2026-12-24",
        category_id=category_id(seeded_connection),
        note="Weekly shop",
    )

    assert transaction.id is not None
    assert transaction.amount_paise == 15050
    row = seeded_connection.execute(
        "SELECT * FROM transactions WHERE id = ?",
        (transaction.id,),
    ).fetchone()
    assert row is not None
    assert row["account_id"] == transaction.account_id
    assert row["category_id"] == transaction.category_id
    assert row["type"] == "expense"
    assert row["amount_paise"] == 15050
    assert row["occurred_on"] == "2026-12-24"
    assert row["note"] == "Weekly shop"


def test_create_income_without_category(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)

    transaction = service.create_transaction(
        account_id=account_id(seeded_connection),
        type="income",
        amount_paise=500000,
        occurred_on="2026-12-01",
        note="Freelance payment",
    )

    assert transaction.id is not None
    assert transaction.category_id is None
    row = seeded_connection.execute(
        "SELECT * FROM transactions WHERE id = ?",
        (transaction.id,),
    ).fetchone()
    assert row["type"] == "income"
    assert row["amount_paise"] == 500000
