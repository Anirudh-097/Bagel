"""Tests for monthly budget validation and records."""

import asyncio
from datetime import date
from pathlib import Path
import sqlite3

import pytest
from textual.widgets import Button, DataTable, Input, Select, Static

from database.budget_repository import insert_budget
from main import BagelApp
from models import (
    Budget,
    BudgetProgress,
    month_date_bounds,
    shift_month_key,
    validate_month_key,
)
from screens.budget_form import BudgetFormScreen
from screens.budgets import BudgetsScreen
from screens.confirm import ConfirmScreen
from services.budget_service import BudgetNotFoundError, BudgetService
from services.percentage import (
    format_percentage_bps,
    format_percentage_bps_input,
    parse_percentage_to_bps,
)
from widgets.budget_progress import (
    format_progress_bar,
    progress_bar_label,
    status_label,
)


@pytest.mark.parametrize(
    ("month", "expected"),
    [
        ("2026-01", ("2026-01-01", "2026-02-01")),
        ("2026-04", ("2026-04-01", "2026-05-01")),
        ("2026-12", ("2026-12-01", "2027-01-01")),
    ],
)
def test_month_date_bounds_cover_calendar_month(
    month: str,
    expected: tuple[str, str],
) -> None:
    assert month_date_bounds(month) == expected


@pytest.mark.parametrize(
    "month",
    ["", "2026-00", "2026-13", "2026-1", "202612", "2026-12-01", "abcd-ef"],
)
def test_invalid_month_keys_are_rejected(month: str) -> None:
    with pytest.raises(ValueError, match="YYYY-MM"):
        validate_month_key(month)


def test_budget_records_round_trip_through_repository(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    category_id = connection.execute(
        "INSERT INTO categories (name, nature) VALUES ('Groceries', 'need')"
    ).lastrowid
    assert account_id is not None and category_id is not None
    budget = Budget(
        id=None,
        month="2026-12",
        amount_paise=250000,
        category_id=int(category_id),
        include_descendants=True,
    )
    with connection:
        budget_id = insert_budget(connection, budget)
    connection.commit()

    service = BudgetService(connection)

    stored = service.get_budget(budget_id)
    assert stored == Budget(
        id=budget_id,
        month="2026-12",
        amount_paise=250000,
        category_id=int(category_id),
        include_descendants=True,
    )
    assert service.list_budgets(month="2026-12") == [stored]
    assert service.list_budgets(month="2026-11") == []
    assert service.list_budgets(kind="savings") == []


def test_budget_service_rejects_missing_and_invalid_records(
    connection: sqlite3.Connection,
) -> None:
    service = BudgetService(connection)

    with pytest.raises(BudgetNotFoundError):
        service.get_budget(999)
    with pytest.raises(ValueError, match="positive integer"):
        service.get_budget(0)
    with pytest.raises(ValueError, match="YYYY-MM"):
        service.list_budgets(month="2026-13")
    with pytest.raises(ValueError, match="kind"):
        service.list_budgets(kind="other")


def _seed_budget_categories(connection: sqlite3.Connection) -> dict[str, int]:
    names = ("Food", "Groceries", "Travel")
    category_ids: dict[str, int] = {}
    for name in names:
        cursor = connection.execute(
            "INSERT INTO categories (name, nature) VALUES (?, ?)",
            (name, "need" if name != "Travel" else "want"),
        )
        assert cursor.lastrowid is not None
        category_ids[name] = int(cursor.lastrowid)
    connection.commit()
    return category_ids


def test_create_update_and_delete_fixed_monthly_budget(
    connection: sqlite3.Connection,
) -> None:
    category_ids = _seed_budget_categories(connection)
    service = BudgetService(connection)

    created = service.create_budget(
        month="2026-12",
        category_id=category_ids["Groceries"],
        amount_paise=500000,
        include_descendants=False,
    )
    assert created.id is not None
    assert created.month == "2026-12"
    assert created.amount_paise == 500000
    assert created.kind == "spending"

    updated = service.update_budget(
        created.id,
        month="2027-01",
        category_id=category_ids["Food"],
        amount_paise=650000,
        include_descendants=True,
    )
    assert updated == Budget(
        id=created.id,
        month="2027-01",
        amount_paise=650000,
        category_id=category_ids["Food"],
        kind="spending",
        include_descendants=True,
    )
    assert service.list_budgets(month="2026-12") == []
    assert service.list_budgets(month="2027-01") == [updated]

    service.delete_budget(created.id)
    assert service.list_budgets(month="2027-01") == []
    with pytest.raises(BudgetNotFoundError):
        service.delete_budget(created.id)


def test_create_budget_validates_amount_month_and_category(
    connection: sqlite3.Connection,
) -> None:
    category_ids = _seed_budget_categories(connection)
    archived_id = connection.execute(
        "INSERT INTO categories (name, nature, is_archived) VALUES ('Old', 'need', 1)"
    ).lastrowid
    assert archived_id is not None
    connection.commit()
    service = BudgetService(connection)

    with pytest.raises(ValueError, match="positive integer"):
        service.create_budget(
            month="2026-12",
            category_id=category_ids["Groceries"],
            amount_paise=0,
        )
    with pytest.raises(ValueError, match="positive integer"):
        service.create_budget(
            month="2026-12",
            category_id=category_ids["Groceries"],
            amount_paise=10.5,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="YYYY-MM"):
        service.create_budget(
            month="2026-13",
            category_id=category_ids["Groceries"],
            amount_paise=1000,
        )
    with pytest.raises(ValueError, match="does not exist"):
        service.create_budget(
            month="2026-12",
            category_id=999,
            amount_paise=1000,
        )
    with pytest.raises(ValueError, match="archived"):
        service.create_budget(
            month="2026-12",
            category_id=int(archived_id),
            amount_paise=1000,
        )


def test_budget_slot_is_unique_per_category_and_month(
    connection: sqlite3.Connection,
) -> None:
    category_ids = _seed_budget_categories(connection)
    service = BudgetService(connection)
    groceries = service.create_budget(
        month="2026-12",
        category_id=category_ids["Groceries"],
        amount_paise=100000,
    )
    travel = service.create_budget(
        month="2026-12",
        category_id=category_ids["Travel"],
        amount_paise=200000,
    )
    same_category_other_month = service.create_budget(
        month="2027-01",
        category_id=category_ids["Groceries"],
        amount_paise=100000,
    )

    with pytest.raises(ValueError, match="already exists"):
        service.create_budget(
            month="2026-12",
            category_id=category_ids["Groceries"],
            amount_paise=150000,
        )
    assert travel.id is not None and groceries.id is not None
    with pytest.raises(ValueError, match="already exists"):
        service.update_budget(
            travel.id,
            month="2026-12",
            category_id=category_ids["Groceries"],
            amount_paise=250000,
        )
    assert service.get_budget(travel.id).category_id == category_ids["Travel"]

    same_budget = service.update_budget(
        groceries.id,
        month="2026-12",
        category_id=category_ids["Groceries"],
        amount_paise=120000,
    )
    assert same_budget.amount_paise == 120000
    assert same_category_other_month.id is not None
    with pytest.raises(BudgetNotFoundError):
        service.update_budget(
            999,
            month="2026-12",
            category_id=category_ids["Travel"],
            amount_paise=1000,
        )


def _insert_transaction(
    connection: sqlite3.Connection,
    *,
    account_id: int,
    transaction_type: str,
    amount_paise: int,
    occurred_on: str,
    category_id: int | None = None,
    transfer_account_id: int | None = None,
) -> None:
    connection.execute(
        """
        INSERT INTO transactions (
            account_id,
            category_id,
            type,
            amount_paise,
            occurred_on,
            transfer_account_id
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            account_id,
            category_id,
            transaction_type,
            amount_paise,
            occurred_on,
            transfer_account_id,
        ),
    )


def test_period_spending_sums_only_matching_expenses_in_month(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    other_account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Bank')"
    ).lastrowid
    assert account_id is not None and other_account_id is not None
    category_ids = _seed_budget_categories(connection)
    groceries_id = category_ids["Groceries"]
    travel_id = category_ids["Travel"]
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=15000,
        occurred_on="2026-12-01",
        category_id=groceries_id,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=25000,
        occurred_on="2026-12-31",
        category_id=groceries_id,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=99999,
        occurred_on="2026-11-30",
        category_id=groceries_id,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=88888,
        occurred_on="2027-01-01",
        category_id=groceries_id,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=7000,
        occurred_on="2026-12-15",
        category_id=travel_id,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="income",
        amount_paise=500000,
        occurred_on="2026-12-10",
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="transfer",
        amount_paise=100000,
        occurred_on="2026-12-12",
        transfer_account_id=int(other_account_id),
    )
    connection.commit()
    service = BudgetService(connection)

    assert service.calculate_period_spending(
        month="2026-12",
        category_id=groceries_id,
    ) == 40000
    assert service.calculate_period_spending(
        month="2026-12",
        category_id=travel_id,
    ) == 7000
    assert service.calculate_period_spending(
        month="2026-01",
        category_id=groceries_id,
    ) == 0


def test_period_spending_can_include_descendant_categories(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    assert account_id is not None
    food_id = connection.execute(
        "INSERT INTO categories (name, nature) VALUES ('Food', 'need')"
    ).lastrowid
    groceries_id = connection.execute(
        "INSERT INTO categories (name, nature, parent_id) VALUES ('Groceries', 'need', ?)",
        (food_id,),
    ).lastrowid
    snacks_id = connection.execute(
        "INSERT INTO categories (name, nature, parent_id) VALUES ('Snacks', 'want', ?)",
        (groceries_id,),
    ).lastrowid
    travel_id = connection.execute(
        "INSERT INTO categories (name, nature) VALUES ('Travel', 'want')"
    ).lastrowid
    assert food_id is not None and groceries_id is not None
    assert snacks_id is not None and travel_id is not None
    for category_id, amount, day in (
        (int(food_id), 1000, "2026-12-02"),
        (int(groceries_id), 2000, "2026-12-03"),
        (int(snacks_id), 3000, "2026-12-04"),
        (int(travel_id), 9000, "2026-12-05"),
    ):
        _insert_transaction(
            connection,
            account_id=int(account_id),
            transaction_type="expense",
            amount_paise=amount,
            occurred_on=day,
            category_id=category_id,
        )
    connection.commit()
    service = BudgetService(connection)

    assert service.calculate_period_spending(
        month="2026-12",
        category_id=int(food_id),
    ) == 1000
    assert service.calculate_period_spending(
        month="2026-12",
        category_id=int(food_id),
        include_descendants=True,
    ) == 6000
    root_budget = service.create_budget(
        month="2026-12",
        category_id=int(food_id),
        amount_paise=8000,
        include_descendants=True,
    )
    assert root_budget.id is not None
    assert service.calculate_budget_spending(root_budget.id) == 6000
    with pytest.raises(BudgetNotFoundError):
        service.calculate_budget_spending(999)
    with pytest.raises(ValueError, match="YYYY-MM"):
        service.calculate_period_spending(
            month="2026-13",
            category_id=int(food_id),
        )
    with pytest.raises(ValueError, match="does not exist"):
        service.calculate_period_spending(
            month="2026-12",
            category_id=999,
        )


def test_budget_progress_reports_remaining_and_overspend_status(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    assert account_id is not None
    category_ids = _seed_budget_categories(connection)
    groceries_id = category_ids["Groceries"]
    travel_id = category_ids["Travel"]
    service = BudgetService(connection)
    groceries_budget = service.create_budget(
        month="2026-12",
        category_id=groceries_id,
        amount_paise=100000,
    )
    travel_budget = service.create_budget(
        month="2026-12",
        category_id=travel_id,
        amount_paise=50000,
    )
    assert groceries_budget.id is not None and travel_budget.id is not None
    service.create_budget(
        month="2027-01",
        category_id=groceries_id,
        amount_paise=99999,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=60000,
        occurred_on="2026-12-05",
        category_id=groceries_id,
    )
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=75000,
        occurred_on="2026-12-06",
        category_id=travel_id,
    )
    connection.commit()

    groceries_progress = service.get_budget_progress(groceries_budget.id)
    assert groceries_progress == BudgetProgress(
        budget=groceries_budget,
        limit_paise=100000,
        spent_paise=60000,
    )
    assert groceries_progress.remaining_paise == 40000
    assert groceries_progress.is_exceeded is False
    assert groceries_progress.used_percent == 60
    assert groceries_progress.status == "under"

    travel_progress = service.get_budget_progress(travel_budget.id)
    assert travel_progress.remaining_paise == -25000
    assert travel_progress.is_exceeded is True
    assert travel_progress.used_percent == 150
    assert travel_progress.status == "exceeded"

    listed = service.list_budget_progress("2026-12")
    assert [item.budget.id for item in listed] == [
        groceries_budget.id,
        travel_budget.id,
    ]
    assert service.list_budget_progress("2026-11") == []


def test_budget_progress_at_exact_limit_is_reached_not_exceeded(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    assert account_id is not None
    category_ids = _seed_budget_categories(connection)
    groceries_id = category_ids["Groceries"]
    service = BudgetService(connection)
    budget = service.create_budget(
        month="2026-12",
        category_id=groceries_id,
        amount_paise=50000,
    )
    assert budget.id is not None
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=50000,
        occurred_on="2026-12-10",
        category_id=groceries_id,
    )
    connection.commit()

    progress = service.get_budget_progress(budget.id)

    assert progress.spent_paise == 50000
    assert progress.remaining_paise == 0
    assert progress.is_exceeded is False
    assert progress.status == "reached"
    assert progress.used_percent == 100


def test_shift_month_key_handles_year_boundaries() -> None:
    assert shift_month_key("2026-12", 1) == "2027-01"
    assert shift_month_key("2026-01", -1) == "2025-12"
    assert shift_month_key("2026-12", -12) == "2025-12"
    with pytest.raises(ValueError, match="integer"):
        shift_month_key("2026-12", 1.5)  # type: ignore[arg-type]


def test_budget_progress_warning_status_and_progress_bar_labels(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    assert account_id is not None
    category_ids = _seed_budget_categories(connection)
    service = BudgetService(connection)
    budget = service.create_budget(
        month="2026-12",
        category_id=category_ids["Groceries"],
        amount_paise=100000,
    )
    assert budget.id is not None
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=79999,
        occurred_on="2026-12-02",
        category_id=category_ids["Groceries"],
    )
    connection.commit()

    under = service.get_budget_progress(budget.id)
    assert under.status == "under"
    assert status_label(under.status) == "✓ Under"
    assert progress_bar_label(under, width=10) == "███████░░░ 79%"

    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=1,
        occurred_on="2026-12-03",
        category_id=category_ids["Groceries"],
    )
    connection.commit()
    warning = service.get_budget_progress(budget.id)
    assert warning.status == "warning"
    assert warning.remaining_paise == 20000
    assert status_label(warning.status) == "▲ Near limit"
    assert progress_bar_label(warning, width=10) == "████████░░ 80%"
    assert format_progress_bar(150, width=5) == "█████"
    assert status_label("reached") == "● Limit reached"
    assert status_label("exceeded") == "! Exceeded"


def test_budgets_screen_displays_progress_bars_warning_and_overspend() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            month = date.today().strftime("%Y-%m")
            service = app.budget_service
            account = app.transaction_service.list_accounts()[0]
            assert account.id is not None
            categories = {
                category.name: category
                for category in service.list_categories()
            }
            for name in ("Groceries", "Travel", "Rent"):
                assert name in categories
            groceries = categories["Groceries"]
            travel = categories["Travel"]
            rent = categories["Rent"]
            assert (
                groceries.id is not None
                and travel.id is not None
                and rent.id is not None
            )
            service.create_budget(
                month=month,
                category_id=groceries.id,
                amount_paise=100000,
            )
            service.create_budget(
                month=month,
                category_id=travel.id,
                amount_paise=50000,
            )
            service.create_budget(
                month=month,
                category_id=rent.id,
                amount_paise=1000000,
                include_descendants=False,
            )
            for category_id, amount in (
                (groceries.id, 85000),
                (travel.id, 75000),
                (rent.id, 200000),
            ):
                app.transaction_service.create_transaction(
                    account_id=account.id,
                    type="expense",
                    amount_paise=amount,
                    occurred_on=f"{month}-05",
                    category_id=category_id,
                )

            await pilot.press("3")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BudgetsScreen)
            table = screen.query_one("#budgets-table", DataTable)
            rows = {
                str(table.get_row_at(index)[0]): table.get_row_at(index)
                for index in range(table.row_count)
            }
            assert set(rows) == {"Groceries", "Rent", "Travel"}

            groceries_row = rows["Groceries"]
            assert groceries_row[1] == "₹1,000.00"
            assert groceries_row[2] == "₹850.00"
            assert groceries_row[3] == "₹150.00"
            assert "████" in groceries_row[4] and "85%" in groceries_row[4]
            assert groceries_row[5] == "▲ Near limit"

            travel_row = rows["Travel"]
            assert travel_row[1] == "₹500.00"
            assert travel_row[2] == "₹750.00"
            assert travel_row[3] == "-₹250.00"
            assert "██████████" in travel_row[4] and "150%" in travel_row[4]
            assert travel_row[5] == "! Exceeded"

            rent_row = rows["Rent"]
            assert rent_row[3] == "₹8,000.00"
            assert rent_row[5] == "✓ Under"

            await pilot.press("n")
            await pilot.pause()
            assert shift_month_key(month, 1) in str(
                screen.query_one("#budget-month-label", Static).render()
            )
            assert table.row_count == 0
            await pilot.press("p")
            await pilot.pause()
            assert month in str(
                screen.query_one("#budget-month-label", Static).render()
            )
            assert table.row_count == 3

    asyncio.run(run_app())


def test_budgets_screen_adds_edits_and_deletes_budget() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            month = date.today().strftime("%Y-%m")
            service = app.budget_service
            groceries = next(
                category
                for category in service.list_categories()
                if category.name == "Groceries"
            )
            assert groceries.id is not None

            await pilot.press("3")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BudgetsScreen)
            table = screen.query_one("#budgets-table", DataTable)
            assert table.row_count == 0

            await pilot.press("A")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, BudgetFormScreen)
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetFormScreen)
            error = form.query_one("#budget-error", Static)
            assert "amount" in str(error.render()).lower()

            form.query_one("#budget-amount", Input).value = "500"
            form.query_one("#budget-category", Select).value = str(groceries.id)
            form.query_one("#budget-scope", Select).value = "descendants"
            await pilot.pause()
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            assert table.row_count == 1
            assert table.get_row_at(0)[0] == "Groceries (+ subcategories)"
            created = service.list_budgets(month=month)[0]
            assert created.amount_paise == 50000
            assert created.include_descendants is True
            assert created.id is not None

            table.focus()
            table.move_cursor(row=0)
            await pilot.pause()
            await pilot.press("E")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, BudgetFormScreen)
            assert form.query_one("#budget-amount", Input).value == "500.00"
            assert form.query_one("#budget-category", Select).value == str(
                groceries.id
            )
            assert form.query_one("#budget-scope", Select).value == "descendants"
            form.query_one("#budget-amount", Input).value = "650.50"
            form.query_one("#budget-scope", Select).value = "exact"
            await pilot.pause()
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            updated = service.get_budget(created.id)
            assert updated.amount_paise == 65050
            assert updated.include_descendants is False
            assert table.get_row_at(0)[0] == "Groceries"

            table.focus()
            table.move_cursor(row=0)
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            assert table.row_count == 0
            assert service.list_budgets(month=month) == []

    asyncio.run(run_app())


def test_budget_changes_persist_across_app_restarts(tmp_path: Path) -> None:
    db_path = tmp_path / "bagel-budgets.db"
    month = date.today().strftime("%Y-%m")

    async def create_session() -> None:
        app = BagelApp(db_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.budget_service
            groceries = next(
                category
                for category in service.list_categories()
                if category.name == "Groceries"
            )
            assert groceries.id is not None
            created = service.create_budget(
                month=month,
                category_id=groceries.id,
                amount_paise=250000,
            )
            assert created.id is not None
            app.transaction_service.create_transaction(
                account_id=app.transaction_service.list_accounts()[0].id or 0,
                type="expense",
                amount_paise=120000,
                occurred_on=f"{month}-04",
                category_id=groceries.id,
            )

    async def verify_session() -> None:
        app = BagelApp(db_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("3")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BudgetsScreen)
            table = screen.query_one("#budgets-table", DataTable)
            assert table.row_count == 1
            row = table.get_row_at(0)
            assert row[0] == "Groceries"
            assert row[1] == "₹2,500.00"
            assert row[2] == "₹1,200.00"
            assert row[3] == "₹1,300.00"
            assert "48%" in row[4]
            assert row[5] == "✓ Under"

    asyncio.run(create_session())
    asyncio.run(verify_session())


def test_savings_target_is_tracked_separately_from_spending(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    assert account_id is not None
    category_ids = _seed_budget_categories(connection)
    groceries_id = category_ids["Groceries"]
    service = BudgetService(connection)
    budget = service.create_budget(
        month="2026-12",
        category_id=groceries_id,
        amount_paise=100000,
    )
    assert budget.id is not None
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="expense",
        amount_paise=40000,
        occurred_on="2026-12-04",
        category_id=groceries_id,
    )
    connection.commit()

    target = service.set_savings_target(
        month="2026-12",
        amount_paise=150000,
    )
    assert target.id is not None
    assert target.kind == "savings"
    assert target.category_id is None
    assert target.include_descendants is False
    assert service.get_savings_target("2026-12") == target
    assert service.get_savings_target("2026-11") is None

    progress = service.list_budget_progress("2026-12")
    assert len(progress) == 1
    assert progress[0].budget.id == budget.id
    assert progress[0].limit_paise == 100000
    assert progress[0].spent_paise == 40000
    assert progress[0].remaining_paise == 60000
    assert progress[0].status == "under"
    assert {item.kind for item in service.list_budgets(month="2026-12")} == {
        "spending",
        "savings",
    }

    with pytest.raises(ValueError, match="not spending budgets"):
        service.calculate_budget_spending(target.id)
    with pytest.raises(ValueError, match="not spending budgets"):
        service.get_budget_progress(target.id)
    with pytest.raises(ValueError, match="positive integer"):
        service.set_savings_target(month="2026-12", amount_paise=0)
    with pytest.raises(ValueError, match="YYYY-MM"):
        service.set_savings_target(month="2026-13", amount_paise=1000)

    replaced = service.set_savings_target(
        month="2026-12",
        amount_paise=175000,
    )
    assert replaced.id == target.id
    assert replaced.amount_paise == 175000
    assert len(service.list_budgets(month="2026-12", kind="savings")) == 1

    moved = service.update_savings_target(
        target.id,
        month="2027-01",
        amount_paise=200000,
    )
    assert moved.month == "2027-01"
    assert service.get_savings_target("2026-12") is None
    assert service.get_savings_target("2027-01") == moved
    service.update_savings_target(
        target.id,
        month="2027-01",
        amount_paise=210000,
    )
    service.set_savings_target(month="2027-02", amount_paise=50000)
    with pytest.raises(ValueError, match="already exists"):
        service.update_savings_target(
            target.id,
            month="2027-02",
            amount_paise=60000,
        )

    service.delete_savings_target("2027-02")
    assert service.get_savings_target("2027-02") is None
    with pytest.raises(BudgetNotFoundError):
        service.delete_savings_target("2027-02")


def test_budgets_screen_configures_savings_target_separately() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            month = date.today().strftime("%Y-%m")
            service = app.budget_service

            await pilot.press("3")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BudgetsScreen)
            summary = screen.query_one("#savings-summary", Static)
            assert "No savings target" in str(summary.render())
            assert screen.query_one("#budget-savings-clear", Button).has_class(
                "hidden"
            )

            await pilot.press("S")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, BudgetFormScreen)
            assert form.query_one("#budget-kind", Select).value == "savings"
            assert form.query_one("#budget-category", Select).disabled is True
            assert form.query_one("#budget-scope", Select).disabled is True
            assert "not counted as spending" in str(
                form.query_one("#budget-hint", Static).render()
            )
            form.query_one("#budget-amount", Input).value = "1000"
            await pilot.pause()
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            target = service.get_savings_target(month)
            assert target is not None
            assert target.id is not None
            assert target.amount_paise == 100000
            assert target.category_id is None
            assert "₹1,000.00" in str(summary.render())
            assert "not counted as spending" in str(summary.render())
            assert screen.query_one("#budgets-table", DataTable).row_count == 0
            assert not screen.query_one("#budget-savings-clear", Button).has_class(
                "hidden"
            )

            await pilot.press("S")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, BudgetFormScreen)
            assert form.query_one("#budget-kind", Select).disabled is True
            assert form.query_one("#budget-amount", Input).value == "1000.00"
            form.query_one("#budget-amount", Input).value = "1250.75"
            await pilot.pause()
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            updated = service.get_savings_target(month)
            assert updated is not None
            assert updated.id == target.id
            assert updated.amount_paise == 125075
            assert "₹1,250.75" in str(summary.render())

            await pilot.press("X")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            assert service.get_savings_target(month) is None
            assert "No savings target" in str(summary.render())
            assert screen.query_one("#budget-savings-clear", Button).has_class(
                "hidden"
            )

    asyncio.run(run_app())


def test_percentage_helpers_parse_and_format_basis_points() -> None:
    assert parse_percentage_to_bps("12.5") == 1250
    assert parse_percentage_to_bps(" 10% ") == 1000
    assert parse_percentage_to_bps(".5") == 50
    assert parse_percentage_to_bps("100") == 10000
    assert format_percentage_bps(1250) == "12.5%"
    assert format_percentage_bps(1000) == "10%"
    assert format_percentage_bps(3333) == "33.33%"
    assert format_percentage_bps(0) == "0%"
    assert format_percentage_bps_input(1250) == "12.5"

    for invalid in ("", "  ", "0", "0.00", "-1", "100.01", "101", "1.234", "abc"):
        with pytest.raises(ValueError):
            parse_percentage_to_bps(invalid)


def test_percentage_budget_uses_monthly_income_basis(
    connection: sqlite3.Connection,
) -> None:
    cash_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    bank_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Bank')"
    ).lastrowid
    assert cash_id is not None and bank_id is not None
    category_ids = _seed_budget_categories(connection)
    groceries_id = category_ids["Groceries"]
    travel_id = category_ids["Travel"]
    _insert_transaction(
        connection,
        account_id=int(cash_id),
        transaction_type="income",
        amount_paise=100000,
        occurred_on="2026-12-01",
    )
    _insert_transaction(
        connection,
        account_id=int(bank_id),
        transaction_type="income",
        amount_paise=50000,
        occurred_on="2026-12-15",
    )
    _insert_transaction(
        connection,
        account_id=int(cash_id),
        transaction_type="expense",
        amount_paise=20000,
        occurred_on="2026-12-05",
        category_id=groceries_id,
    )
    _insert_transaction(
        connection,
        account_id=int(cash_id),
        transaction_type="transfer",
        amount_paise=99999,
        occurred_on="2026-12-06",
        transfer_account_id=int(bank_id),
    )
    _insert_transaction(
        connection,
        account_id=int(cash_id),
        transaction_type="income",
        amount_paise=999999,
        occurred_on="2027-01-01",
    )
    connection.commit()
    service = BudgetService(connection)

    assert service.calculate_monthly_income("2026-12") == 150000
    assert service.calculate_monthly_income("2026-11") == 0
    groceries = service.create_budget(
        month="2026-12",
        category_id=groceries_id,
        percentage_bps=1250,
    )
    travel = service.create_budget(
        month="2026-12",
        category_id=travel_id,
        amount_paise=50000,
    )
    assert groceries.amount_paise is None
    assert groceries.percentage_bps == 1250
    assert groceries.is_percentage is True
    assert service.resolve_budget_limit_paise(groceries) == 18750
    assert service.resolve_budget_limit_paise(travel) == 50000
    assert (
        service.resolve_budget_limit_paise(
            Budget(
                id=None,
                month="2026-12",
                amount_paise=None,
                category_id=groceries_id,
                percentage_bps=3333,
            ),
            month_income_paise=333333,
        )
        == 333333 * 3333 // 10000
    )

    target = service.set_savings_target(
        month="2026-12",
        percentage_bps=5000,
    )
    assert target.kind == "savings"
    assert target.amount_paise is None
    assert target.percentage_bps == 5000
    assert service.resolve_budget_limit_paise(target) == 75000

    progress = {
        item.budget.category_id: item
        for item in service.list_budget_progress("2026-12")
    }
    groceries_progress = progress[groceries_id]
    assert groceries_progress.limit_paise == 18750
    assert groceries_progress.spent_paise == 20000
    assert groceries_progress.remaining_paise == -1250
    assert groceries_progress.status == "exceeded"
    assert progress[travel_id].limit_paise == 50000


def test_percentage_allocations_must_total_at_most_100_percent(
    connection: sqlite3.Connection,
) -> None:
    category_ids = _seed_budget_categories(connection)
    service = BudgetService(connection)
    food = service.create_budget(
        month="2026-12",
        category_id=category_ids["Food"],
        percentage_bps=6000,
    )
    travel = service.create_budget(
        month="2026-12",
        category_id=category_ids["Travel"],
        percentage_bps=4000,
    )
    assert food.id is not None and travel.id is not None

    with pytest.raises(ValueError, match="cannot exceed 100%"):
        service.create_budget(
            month="2026-12",
            category_id=category_ids["Groceries"],
            percentage_bps=1,
        )
    with pytest.raises(ValueError, match="cannot exceed 100%"):
        service.update_budget(
            food.id,
            month="2026-12",
            category_id=category_ids["Food"],
            percentage_bps=6001,
        )
    updated = service.update_budget(
        food.id,
        month="2026-12",
        category_id=category_ids["Food"],
        percentage_bps=5000,
    )
    assert updated.percentage_bps == 5000
    with pytest.raises(ValueError, match="cannot exceed 100%"):
        service.set_savings_target(month="2026-12", percentage_bps=1001)
    service.set_savings_target(month="2026-12", percentage_bps=1000)
    service.create_budget(
        month="2026-12",
        category_id=category_ids["Groceries"],
        amount_paise=50000,
    )
    other_month = service.create_budget(
        month="2027-01",
        category_id=category_ids["Groceries"],
        percentage_bps=10000,
    )
    assert other_month.percentage_bps == 10000

    with pytest.raises(ValueError, match="not both"):
        service.create_budget(
            month="2027-03",
            category_id=category_ids["Groceries"],
            amount_paise=1000,
            percentage_bps=1000,
        )
    with pytest.raises(ValueError, match="either a fixed amount"):
        service.create_budget(
            month="2027-02",
            category_id=category_ids["Groceries"],
        )
    with pytest.raises(ValueError, match="basis points"):
        service.create_budget(
            month="2027-02",
            category_id=category_ids["Groceries"],
            percentage_bps=10001,
        )
    with pytest.raises(ValueError, match="basis points"):
        service.set_savings_target(month="2027-02", percentage_bps=0)


def test_budgets_screen_supports_percentage_budgets() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            month = date.today().strftime("%Y-%m")
            service = app.budget_service
            account = app.transaction_service.list_accounts()[0]
            groceries = next(
                category
                for category in service.list_categories()
                if category.name == "Groceries"
            )
            assert account.id is not None and groceries.id is not None
            app.transaction_service.create_transaction(
                account_id=account.id,
                type="income",
                amount_paise=100000,
                occurred_on=f"{month}-01",
                note="Salary",
            )

            await pilot.press("3")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BudgetsScreen)
            assert "₹1,000.00" in str(
                screen.query_one("#budget-income-basis", Static).render()
            )

            await pilot.press("A")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, BudgetFormScreen)
            assert form.query_one("#budget-mode", Select).value == "fixed"
            form.query_one("#budget-mode", Select).value = "percentage"
            await pilot.pause()
            assert form.query_one("#budget-amount", Input).disabled is True
            assert form.query_one("#budget-percentage", Input).disabled is False
            assert "income transactions" in str(
                form.query_one("#budget-hint", Static).render()
            )
            form.query_one("#budget-percentage", Input).value = "12.5"
            form.query_one("#budget-category", Select).value = str(groceries.id)
            await pilot.pause()
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            table = screen.query_one("#budgets-table", DataTable)
            assert table.row_count == 1
            row = table.get_row_at(0)
            assert row[0] == "Groceries"
            assert row[1] == "₹125.00 (12.5%)"
            assert row[2] == "₹0.00"
            assert row[3] == "₹125.00"
            assert row[5] == "✓ Under"

            table.focus()
            table.move_cursor(row=0)
            await pilot.pause()
            await pilot.press("E")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, BudgetFormScreen)
            assert form.query_one("#budget-mode", Select).value == "percentage"
            assert form.query_one("#budget-percentage", Input).value == "12.5"
            assert form.query_one("#budget-amount", Input).disabled is True
            form.query_one("#budget-percentage", Input).value = "20"
            await pilot.pause()
            await pilot.click("#budget-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, BudgetsScreen)
            assert table.get_row_at(0)[1] == "₹200.00 (20%)"

    asyncio.run(run_app())


@pytest.mark.parametrize(
    (
        "spent_paise",
        "expected_remaining",
        "expected_used_percent",
        "expected_status",
        "expected_exceeded",
    ),
    [
        (0, 100000, 0, "under", False),
        (79999, 20001, 79, "under", False),
        (80000, 20000, 80, "warning", False),
        (100000, 0, 100, "reached", False),
        (100001, -1, 100, "exceeded", True),
        (150000, -50000, 150, "exceeded", True),
    ],
)
@pytest.mark.parametrize("uses_percentage", [False, True])
def test_budget_calculation_covers_under_limit_exact_limit_and_overspend(
    connection: sqlite3.Connection,
    spent_paise: int,
    expected_remaining: int,
    expected_used_percent: int,
    expected_status: str,
    expected_exceeded: bool,
    uses_percentage: bool,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    assert account_id is not None
    category_ids = _seed_budget_categories(connection)
    groceries_id = category_ids["Groceries"]
    service = BudgetService(connection)
    _insert_transaction(
        connection,
        account_id=int(account_id),
        transaction_type="income",
        amount_paise=100000,
        occurred_on="2026-12-01",
    )
    if spent_paise > 0:
        _insert_transaction(
            connection,
            account_id=int(account_id),
            transaction_type="expense",
            amount_paise=spent_paise,
            occurred_on="2026-12-15",
            category_id=groceries_id,
        )
    connection.commit()

    if uses_percentage:
        budget = service.create_budget(
            month="2026-12",
            category_id=groceries_id,
            percentage_bps=10000,
        )
    else:
        budget = service.create_budget(
            month="2026-12",
            category_id=groceries_id,
            amount_paise=100000,
        )
    assert budget.id is not None
    service.set_savings_target(month="2026-12", amount_paise=50000)

    progress = service.get_budget_progress(budget.id)
    assert progress.limit_paise == 100000
    assert progress.spent_paise == spent_paise
    assert progress.remaining_paise == expected_remaining
    assert progress.used_percent == expected_used_percent
    assert progress.status == expected_status
    assert progress.is_exceeded is expected_exceeded
    assert service.list_budget_progress("2026-12") == [progress]
