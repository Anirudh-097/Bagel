"""Tests for transaction service and repository behaviour."""

import asyncio
import sqlite3

import pytest

from database.seed import seed_defaults
from main import BagelApp
from screens.confirm import ConfirmScreen
from services.transaction_service import TransactionNotFoundError, TransactionService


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


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount_paise": 0},
        {"amount_paise": -100},
        {"amount_paise": 12.5},
        {"amount_paise": True},
        {"type": "refund"},
        {"type": "EXPENSE"},
        {"occurred_on": "2024-02-30"},
        {"occurred_on": "24-12-2026"},
        {"occurred_on": "not-a-date"},
        {"category_id": None},
        {"nature_override": "optional"},
        {"account_id": 0},
        {"category_id": 0},
    ],
)
def test_create_transaction_rejects_invalid_input(
    seeded_connection: sqlite3.Connection,
    overrides: dict[str, object],
) -> None:
    service = TransactionService(seeded_connection)
    kwargs: dict[str, object] = {
        "account_id": account_id(seeded_connection),
        "type": "expense",
        "amount_paise": 2500,
        "occurred_on": "2026-12-24",
        "category_id": category_id(seeded_connection),
    }
    kwargs.update(overrides)

    with pytest.raises(ValueError):
        service.create_transaction(**kwargs)

    count = seeded_connection.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]
    assert count == 0


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"account_id": 999}, "Account does not exist."),
        ({"category_id": 999}, "Category does not exist."),
        (
            {
                "type": "transfer",
                "category_id": None,
                "transfer_account_id": 999,
            },
            "Destination account does not exist.",
        ),
    ],
)
def test_create_transaction_rejects_missing_references(
    seeded_connection: sqlite3.Connection,
    overrides: dict[str, object],
    message: str,
) -> None:
    service = TransactionService(seeded_connection)
    kwargs: dict[str, object] = {
        "account_id": account_id(seeded_connection),
        "type": "expense",
        "amount_paise": 2500,
        "occurred_on": "2026-12-24",
        "category_id": category_id(seeded_connection),
    }
    kwargs.update(overrides)

    with pytest.raises(ValueError, match=message):
        service.create_transaction(**kwargs)

    count = seeded_connection.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]
    assert count == 0


def test_transfer_validation_rules(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)

    with pytest.raises(ValueError, match="destination account"):
        service.create_transaction(
            account_id=cash_id,
            type="transfer",
            amount_paise=5000,
            occurred_on="2026-12-24",
        )

    with pytest.raises(ValueError, match="must differ"):
        service.create_transaction(
            account_id=cash_id,
            type="transfer",
            amount_paise=5000,
            occurred_on="2026-12-24",
            transfer_account_id=cash_id,
        )

    with pytest.raises(ValueError, match="cannot have a category"):
        service.create_transaction(
            account_id=cash_id,
            type="transfer",
            amount_paise=5000,
            occurred_on="2026-12-24",
            category_id=category_id(seeded_connection),
            transfer_account_id=cash_id + 1,
        )


def test_list_transactions_orders_by_date_newest_first(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)
    groceries_id = category_id(seeded_connection)

    older = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=1000,
        occurred_on="2026-11-30",
        category_id=groceries_id,
        note="Older",
    )
    same_day_first = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=2000,
        occurred_on="2026-12-24",
        category_id=groceries_id,
        note="First on day",
    )
    same_day_second = service.create_transaction(
        account_id=cash_id,
        type="income",
        amount_paise=3000,
        occurred_on="2026-12-24",
        note="Second on day",
    )
    middle = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=4000,
        occurred_on="2026-12-01",
        category_id=groceries_id,
    )

    assert [transaction.id for transaction in service.list_transactions()] == [
        same_day_second.id,
        same_day_first.id,
        middle.id,
        older.id,
    ]


def test_get_transaction_returns_stored_record_and_rejects_missing(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    created = service.create_transaction(
        account_id=account_id(seeded_connection),
        type="expense",
        amount_paise=2500,
        occurred_on="2026-12-24",
        category_id=category_id(seeded_connection),
        note="Lunch",
    )

    fetched = service.get_transaction(created.id or 0)
    assert fetched == created

    with pytest.raises(TransactionNotFoundError):
        service.get_transaction(999)

    for invalid_id in (0, -1, True, "1"):
        with pytest.raises(ValueError):
            service.get_transaction(invalid_id)  # type: ignore[arg-type]


def test_update_transaction_persists_changed_fields(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)
    created = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=2500,
        occurred_on="2026-12-24",
        category_id=category_id(seeded_connection),
        note="Lunch",
    )
    assert created.id is not None

    updated = service.update_transaction(
        created.id,
        account_id=cash_id,
        type="expense",
        amount_paise=9999,
        occurred_on="2026-12-20",
        category_id=category_id(seeded_connection, "Shopping"),
        note="Updated note",
    )

    assert updated.id == created.id
    assert service.get_transaction(created.id) == updated
    row = seeded_connection.execute(
        "SELECT * FROM transactions WHERE id = ?",
        (created.id,),
    ).fetchone()
    assert row["amount_paise"] == 9999
    assert row["occurred_on"] == "2026-12-20"
    assert row["category_id"] == category_id(seeded_connection, "Shopping")
    assert row["note"] == "Updated note"


def test_update_transaction_can_change_type_and_clear_category(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)
    created = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=2500,
        occurred_on="2026-12-24",
        category_id=category_id(seeded_connection),
    )
    assert created.id is not None

    updated = service.update_transaction(
        created.id,
        account_id=cash_id,
        type="income",
        amount_paise=5000,
        occurred_on="2026-12-24",
        note="Refund",
    )

    assert updated.type == "income"
    assert updated.category_id is None
    assert service.get_transaction(created.id) == updated


def test_update_transaction_rejects_invalid_changes_without_altering_row(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)
    groceries_id = category_id(seeded_connection)
    created = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=2500,
        occurred_on="2026-12-24",
        category_id=groceries_id,
        note="Original",
    )
    assert created.id is not None

    with pytest.raises(ValueError):
        service.update_transaction(
            created.id,
            account_id=cash_id,
            type="income",
            amount_paise=0,
            occurred_on="2026-12-24",
        )

    with pytest.raises(ValueError, match="Category does not exist"):
        service.update_transaction(
            created.id,
            account_id=cash_id,
            type="expense",
            amount_paise=2500,
            occurred_on="2026-12-24",
            category_id=999,
        )

    assert service.get_transaction(created.id) == created

    with pytest.raises(TransactionNotFoundError):
        service.update_transaction(
            999,
            account_id=cash_id,
            type="expense",
            amount_paise=2500,
            occurred_on="2026-12-24",
            category_id=groceries_id,
        )


def test_delete_transaction_removes_row(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    created = service.create_transaction(
        account_id=account_id(seeded_connection),
        type="expense",
        amount_paise=2500,
        occurred_on="2026-12-24",
        category_id=category_id(seeded_connection),
    )
    assert created.id is not None

    service.delete_transaction(created.id)

    assert service.list_transactions() == []
    with pytest.raises(TransactionNotFoundError):
        service.get_transaction(created.id)
    with pytest.raises(TransactionNotFoundError):
        service.delete_transaction(created.id)

    for invalid_id in (0, -1, True):
        with pytest.raises(ValueError):
            service.delete_transaction(invalid_id)  # type: ignore[arg-type]


def test_confirm_dialog_returns_choice() -> None:
    async def run_app() -> None:
        app = BagelApp()
        results: list[bool | None] = []
        async with app.run_test() as pilot:
            await pilot.pause()
            app.push_screen(
                ConfirmScreen("Delete transaction", "This cannot be undone."),
                callback=results.append,
            )
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.press("y")
            await pilot.pause()
            assert results == [True]

            app.push_screen(
                ConfirmScreen("Delete transaction", "This cannot be undone."),
                callback=results.append,
            )
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            assert results == [True, False]

            app.push_screen(
                ConfirmScreen("Delete transaction", "This cannot be undone."),
                callback=results.append,
            )
            await pilot.pause()
            await pilot.click("#confirm-accept")
            await pilot.pause()
            assert results == [True, False, True]

            app.push_screen(
                ConfirmScreen("Delete transaction", "This cannot be undone."),
                callback=results.append,
            )
            await pilot.pause()
            await pilot.press("n")
            await pilot.pause()
            assert results == [True, False, True, False]

    asyncio.run(run_app())
