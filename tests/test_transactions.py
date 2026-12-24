"""Tests for transaction service and repository behaviour."""

import asyncio
from pathlib import Path
import sqlite3

import pytest

from database.db import get_connection
from database.seed import seed_defaults
from main import BagelApp
from screens.confirm import ConfirmScreen
from screens.transaction_form import TransactionFormScreen
from screens.transactions import TransactionsScreen
from services.money import format_paise
from services.transaction_service import TransactionNotFoundError, TransactionService
from textual.widgets import DataTable, Input, Select, Static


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
        app = BagelApp(":memory:")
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


def test_transaction_form_creates_expense() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            results: list[object] = []
            app.push_screen(
                TransactionFormScreen(app.transaction_service),
                callback=results.append,
            )
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)

            category = app.transaction_service.list_categories()[0]
            form.query_one("#tx-amount", Input).value = "150.50"
            form.query_one("#tx-date", Input).value = "2026-12-24"
            form.query_one("#tx-category", Select).value = str(category.id)
            form.query_one("#tx-note", Input).value = "Weekly shop"
            await pilot.click("#tx-save")
            await pilot.pause()

            assert len(results) == 1
            saved = results[0]
            assert saved is not None
            assert saved.type == "expense"
            assert saved.amount_paise == 15050
            assert saved.occurred_on == "2026-12-24"
            assert saved.category_id == category.id
            assert saved.note == "Weekly shop"
            stored = app.transaction_service.list_transactions()
            assert stored == [saved]
            assert not isinstance(app.screen, TransactionFormScreen)

    asyncio.run(run_app())


def test_transaction_form_shows_validation_errors_inline() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            results: list[object] = []
            app.push_screen(
                TransactionFormScreen(app.transaction_service),
                callback=results.append,
            )
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)

            amount_input = form.query_one("#tx-amount", Input)
            error = form.query_one("#tx-error", Static)

            async def save() -> None:
                await pilot.click("#tx-save")
                await pilot.pause(0.3)
                await pilot.pause()

            amount_input.value = "0"
            await pilot.pause()
            await save()
            assert results == []
            assert isinstance(app.screen, TransactionFormScreen)
            assert "greater than zero" in str(error.render())

            amount_input.value = "25.00"
            await pilot.pause()
            await save()
            assert results == []
            assert "must have a category" in str(error.render())

            category = app.transaction_service.list_categories()[0]
            form.query_one("#tx-category", Select).value = str(category.id)
            form.query_one("#tx-date", Input).value = "2024-02-30"
            await pilot.pause()
            await save()
            assert results == []
            assert "valid ISO date" in str(error.render())

            form.query_one("#tx-date", Input).value = "2026-12-24"
            await pilot.pause()
            await save()
            assert len(results) == 1
            assert app.transaction_service.get_transaction(results[0].id) == results[0]

    asyncio.run(run_app())


def test_transaction_form_creates_income_without_category() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            results: list[object] = []
            app.push_screen(
                TransactionFormScreen(app.transaction_service),
                callback=results.append,
            )
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)

            form.query_one("#tx-type", Select).value = "income"
            form.query_one("#tx-amount", Input).value = "5000"
            form.query_one("#tx-date", Input).value = "2026-12-01"
            form.query_one("#tx-note", Input).value = "Salary"
            await pilot.click("#tx-save")
            await pilot.pause()

            assert len(results) == 1
            saved = results[0]
            assert saved.type == "income"
            assert saved.amount_paise == 500000
            assert saved.category_id is None
            assert saved.note == "Salary"

    asyncio.run(run_app())


def test_transaction_form_edits_existing_transaction() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            account = service.list_accounts()[0]
            groceries = service.list_categories()[0]
            shopping = service.list_categories()[-1]
            existing = service.create_transaction(
                account_id=account.id or 0,
                type="expense",
                amount_paise=15050,
                occurred_on="2026-12-24",
                category_id=groceries.id,
                note="Original",
            )
            results: list[object] = []
            app.push_screen(
                TransactionFormScreen(service, existing),
                callback=results.append,
            )
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)

            assert form.query_one("#tx-amount", Input).value == "150.50"
            assert form.query_one("#tx-date", Input).value == "2026-12-24"
            assert form.query_one("#tx-note", Input).value == "Original"
            assert (
                form.query_one("#tx-category", Select).value == str(groceries.id)
            )

            form.query_one("#tx-amount", Input).value = "99.99"
            form.query_one("#tx-date", Input).value = "2026-12-20"
            form.query_one("#tx-category", Select).value = str(shopping.id)
            form.query_one("#tx-note", Input).value = "Edited"
            await pilot.click("#tx-save")
            await pilot.pause()

            assert len(results) == 1
            updated = results[0]
            assert updated.id == existing.id
            assert updated.amount_paise == 9999
            assert updated.occurred_on == "2026-12-20"
            assert updated.category_id == shopping.id
            assert updated.note == "Edited"
            assert service.list_transactions() == [updated]

    asyncio.run(run_app())


def test_transaction_form_cancel_returns_none_and_writes_nothing() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            results: list[object] = []
            app.push_screen(
                TransactionFormScreen(app.transaction_service),
                callback=results.append,
            )
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)
            form.query_one("#tx-amount", Input).value = "10.00"
            await pilot.press("escape")
            await pilot.pause()
            assert results == [None]
            assert app.transaction_service.list_transactions() == []

    asyncio.run(run_app())


def test_transactions_screen_shows_history_newest_first() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            account = service.list_accounts()[0]
            category = service.list_categories()[0]
            service.create_transaction(
                account_id=account.id or 0,
                type="expense",
                amount_paise=15050,
                occurred_on="2026-12-01",
                category_id=category.id,
                note="Older",
            )
            service.create_transaction(
                account_id=account.id or 0,
                type="income",
                amount_paise=500000,
                occurred_on="2026-12-24",
                note="Newer",
            )

            await pilot.press("2")
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 2

            newest = table.get_row_at(0)
            assert newest[0] == "2026-12-24"
            assert newest[1] == "Income"
            assert newest[2] == "—"
            assert newest[3] == f"+{format_paise(500000)}"
            assert newest[4] == "Newer"

            older = table.get_row_at(1)
            assert older[0] == "2026-12-01"
            assert older[1] == "Expense"
            assert older[2] == category.name
            assert older[3] == f"-{format_paise(15050)}"
            assert older[4] == "Older"

            empty_state = app.screen.query_one("#transactions-empty", Static)
            assert empty_state.has_class("hidden")

    asyncio.run(run_app())


def test_transactions_screen_adds_transaction_with_keyboard() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            category = service.list_categories()[0]

            await pilot.press("2")
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            empty_state = app.screen.query_one("#transactions-empty", Static)
            assert not empty_state.has_class("hidden")

            await pilot.press("A")
            await pilot.pause()
            assert isinstance(app.screen, TransactionFormScreen)
            form = app.screen
            form.query_one("#tx-amount", Input).value = "75.25"
            form.query_one("#tx-date", Input).value = "2026-12-24"
            form.query_one("#tx-category", Select).value = str(category.id)
            form.query_one("#tx-note", Input).value = "Coffee beans"
            await pilot.pause()
            await pilot.click("#tx-save")
            await pilot.pause(0.3)
            await pilot.pause()

            assert isinstance(app.screen, TransactionsScreen)
            stored = service.list_transactions()
            assert len(stored) == 1
            assert stored[0].amount_paise == 7525
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 1
            assert table.get_row_at(0)[3] == f"-{format_paise(7525)}"
            assert table.get_row_at(0)[4] == "Coffee beans"
            empty_state = app.screen.query_one("#transactions-empty", Static)
            assert empty_state.has_class("hidden")

    asyncio.run(run_app())


def test_transactions_screen_edits_selected_transaction_with_keyboard() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            account = service.list_accounts()[0]
            categories = service.list_categories()
            groceries = categories[0]
            shopping = categories[-1]
            existing = service.create_transaction(
                account_id=account.id or 0,
                type="expense",
                amount_paise=15050,
                occurred_on="2026-12-24",
                category_id=groceries.id,
                note="Original",
            )

            await pilot.press("2")
            await pilot.pause()
            await pilot.press("E")
            await pilot.pause()
            assert isinstance(app.screen, TransactionFormScreen)
            form = app.screen
            assert form.query_one("#tx-amount", Input).value == "150.50"

            form.query_one("#tx-amount", Input).value = "99.99"
            form.query_one("#tx-category", Select).value = str(shopping.id)
            form.query_one("#tx-note", Input).value = "Edited"
            await pilot.pause()
            await pilot.click("#tx-save")
            await pilot.pause(0.3)
            await pilot.pause()

            assert isinstance(app.screen, TransactionsScreen)
            updated = service.get_transaction(existing.id or 0)
            assert updated.amount_paise == 9999
            assert updated.category_id == shopping.id
            assert updated.note == "Edited"
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 1
            assert table.get_row_at(0)[2] == shopping.name
            assert table.get_row_at(0)[3] == f"-{format_paise(9999)}"
            assert table.get_row_at(0)[4] == "Edited"

    asyncio.run(run_app())


def test_transactions_screen_delete_requires_confirmation() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            account = service.list_accounts()[0]
            category = service.list_categories()[0]
            existing = service.create_transaction(
                account_id=account.id or 0,
                type="expense",
                amount_paise=2500,
                occurred_on="2026-12-24",
                category_id=category.id,
                note="Delete me",
            )

            await pilot.press("2")
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            assert service.get_transaction(existing.id or 0) == existing
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 1

            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.press("y")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            assert service.list_transactions() == []
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 0
            empty_state = app.screen.query_one("#transactions-empty", Static)
            assert not empty_state.has_class("hidden")

    asyncio.run(run_app())


def test_transactions_screen_buttons_open_form_and_delete_dialog() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("2")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, TransactionsScreen)

            await pilot.click("#tx-add")
            await pilot.pause()
            assert isinstance(app.screen, TransactionFormScreen)
            form = app.screen
            await pilot.click("#tx-cancel")
            await pilot.pause(0.3)
            await pilot.pause()
            assert app.screen is screen

            await pilot.click("#tx-delete")
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)

    asyncio.run(run_app())


def test_editing_transaction_date_updates_listing_order(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)
    groceries_id = category_id(seeded_connection)
    older = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=1000,
        occurred_on="2026-11-01",
        category_id=groceries_id,
        note="Older",
    )
    newer = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=2000,
        occurred_on="2026-12-24",
        category_id=groceries_id,
        note="Newer",
    )
    assert older.id is not None

    service.update_transaction(
        older.id,
        account_id=cash_id,
        type="expense",
        amount_paise=1000,
        occurred_on="2026-12-31",
        category_id=groceries_id,
        note="Moved",
    )

    assert [transaction.id for transaction in service.list_transactions()] == [
        older.id,
        newer.id,
    ]
    assert [
        transaction.id
        for transaction in service.list_transactions(date_from="2026-12-01")
    ] == [older.id, newer.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(date_to="2026-11-30")
    ] == []


def test_transactions_persist_across_app_restarts(tmp_path: Path) -> None:
    db_path = tmp_path / "bagel-test.db"

    async def first_session() -> None:
        app = BagelApp(db_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            category = next(
                category
                for category in service.list_categories()
                if category.name == "Groceries"
            )
            await pilot.press("2")
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)

            await pilot.press("A")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)
            form.query_one("#tx-amount", Input).value = "42.75"
            form.query_one("#tx-date", Input).value = "2026-12-20"
            form.query_one("#tx-category", Select).value = str(category.id)
            form.query_one("#tx-note", Input).value = "Persisted"
            await pilot.pause()
            await pilot.click("#tx-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 1

            table.focus()
            await pilot.pause()
            await pilot.press("E")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, TransactionFormScreen)
            assert form.query_one("#tx-amount", Input).value == "42.75"
            form.query_one("#tx-amount", Input).value = "50.00"
            form.query_one("#tx-note", Input).value = "Persisted edit"
            await pilot.pause()
            await pilot.click("#tx-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            assert table.row_count == 1
            assert table.get_row_at(0)[3] == f"-{format_paise(5000)}"
            assert table.get_row_at(0)[4] == "Persisted edit"

    async def second_session() -> None:
        app = BagelApp(db_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("2")
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            table = app.screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 1
            assert table.get_row_at(0)[0] == "2026-12-20"
            assert table.get_row_at(0)[2] == "Groceries"
            assert table.get_row_at(0)[3] == f"-{format_paise(5000)}"
            assert table.get_row_at(0)[4] == "Persisted edit"

            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, TransactionsScreen)
            assert table.row_count == 0

    asyncio.run(first_session())
    asyncio.run(second_session())

    connection = get_connection(db_path)
    try:
        remaining = connection.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
    finally:
        connection.close()
    assert remaining == 0


def test_list_transactions_filters_by_date_type_and_category(
    seeded_connection: sqlite3.Connection,
) -> None:
    service = TransactionService(seeded_connection)
    cash_id = account_id(seeded_connection)
    groceries_id = category_id(seeded_connection)
    shopping_id = category_id(seeded_connection, "Shopping")

    groceries = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=15000,
        occurred_on="2026-11-15",
        category_id=groceries_id,
        note="Groceries",
    )
    salary = service.create_transaction(
        account_id=cash_id,
        type="income",
        amount_paise=500000,
        occurred_on="2026-12-01",
        note="Salary",
    )
    shopping = service.create_transaction(
        account_id=cash_id,
        type="expense",
        amount_paise=30000,
        occurred_on="2026-12-24",
        category_id=shopping_id,
        note="Shoes",
    )

    assert [
        transaction.id
        for transaction in service.list_transactions(
            date_from="2026-12-01",
            date_to="2026-12-01",
        )
    ] == [salary.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(date_from="2026-12-01")
    ] == [shopping.id, salary.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(date_to="2026-11-30")
    ] == [groceries.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(type="expense")
    ] == [shopping.id, groceries.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(type="income")
    ] == [salary.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(
            category_id=groceries_id
        )
    ] == [groceries.id]
    assert [
        transaction.id
        for transaction in service.list_transactions(
            date_from="2026-12-01",
            date_to="2026-12-31",
            type="expense",
            category_id=shopping_id,
        )
    ] == [shopping.id]
    assert service.list_transactions(type="transfer") == []


@pytest.mark.parametrize(
    ("filters", "message"),
    [
        ({"date_from": "2026-02-30"}, "valid ISO date"),
        ({"date_to": "24-12-2026"}, "valid ISO date"),
        (
            {"date_from": "2026-12-31", "date_to": "2026-12-01"},
            "must not be after",
        ),
        ({"type": "refund"}, "Transaction type must be one of"),
        ({"category_id": 0}, "positive integer"),
        ({"category_id": True}, "positive integer"),
        ({"category_id": 999_999}, "Category does not exist"),
    ],
)
def test_list_transactions_rejects_invalid_filters(
    seeded_connection: sqlite3.Connection,
    filters: dict[str, object],
    message: str,
) -> None:
    service = TransactionService(seeded_connection)

    with pytest.raises(ValueError, match=message):
        service.list_transactions(**filters)


def test_transactions_screen_filters_and_clears_history() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.transaction_service
            cash_id = service.list_accounts()[0].id or 0
            categories = service.list_categories()
            groceries = next(
                category for category in categories if category.name == "Groceries"
            )
            shopping = next(
                category for category in categories if category.name == "Shopping"
            )
            service.create_transaction(
                account_id=cash_id,
                type="expense",
                amount_paise=15000,
                occurred_on="2026-11-15",
                category_id=groceries.id,
                note="Nov groceries",
            )
            service.create_transaction(
                account_id=cash_id,
                type="income",
                amount_paise=500000,
                occurred_on="2026-12-01",
                note="Salary",
            )
            shopping_transaction = service.create_transaction(
                account_id=cash_id,
                type="expense",
                amount_paise=30000,
                occurred_on="2026-12-24",
                category_id=shopping.id,
                note="Shoes",
            )

            await pilot.press("2")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, TransactionsScreen)
            table = screen.query_one("#transactions-table", DataTable)
            assert table.row_count == 3

            async def apply_filters() -> None:
                await pilot.click("#filter-apply")
                await pilot.pause(0.3)
                await pilot.pause()

            screen.query_one("#filter-type", Select).value = "expense"
            await pilot.pause()
            await apply_filters()
            assert table.row_count == 2
            assert table.get_row_at(0)[4] == "Shoes"
            assert table.get_row_at(1)[4] == "Nov groceries"

            screen.query_one("#filter-category", Select).value = str(shopping.id)
            await pilot.pause()
            await apply_filters()
            assert table.row_count == 1
            assert table.get_row_at(0)[4] == "Shoes"

            screen.query_one("#filter-type", Select).value = "all"
            screen.query_one("#filter-category", Select).value = "all"
            screen.query_one("#filter-date-from", Input).value = "2026-12-01"
            screen.query_one("#filter-date-to", Input).value = "2026-12-31"
            await pilot.pause()
            await apply_filters()
            assert table.row_count == 2
            assert table.get_row_at(0)[4] == "Shoes"
            assert table.get_row_at(1)[4] == "Salary"

            screen.query_one("#filter-type", Select).value = "transfer"
            await pilot.pause()
            await apply_filters()
            assert table.row_count == 0
            empty_state = screen.query_one("#transactions-empty", Static)
            assert not empty_state.has_class("hidden")
            assert "match the current filters" in str(empty_state.render())

            screen.query_one("#filter-type", Select).value = "expense"
            screen.query_one("#filter-date-from", Input).value = "2026-13-01"
            await pilot.pause()
            await apply_filters()
            error = screen.query_one("#filter-error", Static)
            assert "valid ISO date" in str(error.render())
            assert table.row_count == 0

            await pilot.click("#filter-clear")
            await pilot.pause(0.3)
            await pilot.pause()
            assert screen.query_one("#filter-type", Select).value == "all"
            assert screen.query_one("#filter-category", Select).value == "all"
            assert screen.query_one("#filter-date-from", Input).value == ""
            assert screen.query_one("#filter-date-to", Input).value == ""
            assert str(error.render()) == ""
            assert table.row_count == 3

            screen.query_one("#filter-type", Select).value = "expense"
            await pilot.pause()
            await apply_filters()
            assert table.row_count == 2
            await pilot.press("E")
            await pilot.pause()
            assert isinstance(app.screen, TransactionFormScreen)
            assert app.screen.query_one("#tx-amount", Input).value == "300.00"
            await pilot.press("escape")
            await pilot.pause(0.3)
            await pilot.pause()
            assert app.screen is screen
            assert shopping_transaction.id is not None

    asyncio.run(run_app())
