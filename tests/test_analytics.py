"""Tests for dashboard analytics calculations."""

import asyncio
from datetime import date
import sqlite3

import pytest
from textual.widgets import Static

from main import BagelApp
from models import DailySpending, MonthlySummary, shift_month_key
from screens.dashboard import DashboardScreen
from services.analytics_service import AnalyticsService
from widgets.summary_card import SummaryCard


def _insert_transaction(
    connection: sqlite3.Connection,
    *,
    account_id: int,
    transaction_type: str,
    amount_paise: int,
    occurred_on: str,
    category_id: int | None = None,
    transfer_account_id: int | None = None,
    nature_override: str | None = None,
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO transactions (
            account_id,
            category_id,
            type,
            amount_paise,
            occurred_on,
            transfer_account_id,
            nature_override
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            account_id,
            category_id,
            transaction_type,
            amount_paise,
            occurred_on,
            transfer_account_id,
            nature_override,
        ),
    )
    assert cursor.lastrowid is not None
    return int(cursor.lastrowid)


def _seed_accounts_and_categories(
    connection: sqlite3.Connection,
) -> dict[str, int]:
    ids: dict[str, int] = {}
    for name in ("Cash", "Bank"):
        cursor = connection.execute(
            "INSERT INTO accounts (name) VALUES (?)",
            (name,),
        )
        assert cursor.lastrowid is not None
        ids[name] = int(cursor.lastrowid)
    for name, nature in (
        ("Groceries", "need"),
        ("Dining Out", "want"),
        ("Rent", "must"),
    ):
        cursor = connection.execute(
            "INSERT INTO categories (name, nature) VALUES (?, ?)",
            (name, nature),
        )
        assert cursor.lastrowid is not None
        ids[name] = int(cursor.lastrowid)
    connection.commit()
    return ids


@pytest.mark.parametrize(
    "month",
    ["", "2026-00", "2026-13", "2026-1", "202612", "2026-12-01"],
)
def test_invalid_month_keys_are_rejected(month: str) -> None:
    with pytest.raises(ValueError, match="YYYY-MM"):
        MonthlySummary(month=month, income_paise=0, expense_paise=0)


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("income_paise", -1),
        ("expense_paise", -1),
        ("income_paise", 10.5),
        ("expense_paise", True),
    ],
)
def test_monthly_summary_rejects_invalid_amounts(
    field_name: str,
    value: object,
) -> None:
    values: dict[str, object] = {
        "month": "2026-12",
        "income_paise": 0,
        "expense_paise": 0,
    }
    values[field_name] = value
    with pytest.raises(ValueError, match="non-negative integer"):
        MonthlySummary(**values)  # type: ignore[arg-type]


def test_monthly_summary_excludes_transfers_and_other_months(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=100000,
        occurred_on="2026-12-01",
    )
    _insert_transaction(
        connection,
        account_id=ids["Bank"],
        transaction_type="income",
        amount_paise=50000,
        occurred_on="2026-12-15",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=20000,
        occurred_on="2026-12-05",
        category_id=ids["Groceries"],
    )
    _insert_transaction(
        connection,
        account_id=ids["Bank"],
        transaction_type="expense",
        amount_paise=30000,
        occurred_on="2026-12-20",
        category_id=ids["Rent"],
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="transfer",
        amount_paise=99999,
        occurred_on="2026-12-06",
        transfer_account_id=ids["Bank"],
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=88888,
        occurred_on="2026-11-30",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=77777,
        occurred_on="2027-01-01",
        category_id=ids["Groceries"],
    )
    connection.commit()

    service = AnalyticsService(connection)

    summary = service.calculate_monthly_summary("2026-12")
    assert summary == MonthlySummary(
        month="2026-12",
        income_paise=150000,
        expense_paise=50000,
    )
    assert summary.balance_paise == 100000
    assert service.calculate_monthly_summary("2026-11") == MonthlySummary(
        month="2026-11",
        income_paise=88888,
        expense_paise=0,
    )
    assert service.calculate_monthly_summary("2027-02") == MonthlySummary(
        month="2027-02",
        income_paise=0,
        expense_paise=0,
    )


def test_monthly_summary_reports_negative_balance_when_expenses_exceed_income(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=25000,
        occurred_on="2026-12-01",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=45000,
        occurred_on="2026-12-02",
        category_id=ids["Dining Out"],
    )
    connection.commit()

    summary = AnalyticsService(connection).calculate_monthly_summary("2026-12")
    assert summary.income_paise == 25000
    assert summary.expense_paise == 45000
    assert summary.balance_paise == -20000


def test_category_spending_aggregation_uses_hierarchy_and_excludes_transfers(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    lifestyle_id = connection.execute(
        "INSERT INTO categories (name, nature) VALUES ('Lifestyle', 'want')"
    ).lastrowid
    assert lifestyle_id is not None
    connection.execute(
        "UPDATE categories SET parent_id = ? WHERE id = ?",
        (int(lifestyle_id), ids["Dining Out"]),
    )
    archived_id = connection.execute(
        """
        INSERT INTO categories (name, nature, is_archived)
        VALUES ('Old Hobby', 'want', 1)
        """
    ).lastrowid
    assert archived_id is not None
    connection.commit()

    for account_id, category_id, amount, day in (
        (ids["Cash"], ids["Groceries"], 20000, "2026-12-02"),
        (ids["Bank"], ids["Groceries"], 5000, "2026-12-10"),
        (ids["Cash"], ids["Dining Out"], 30000, "2026-12-04"),
        (ids["Bank"], int(archived_id), 10000, "2026-12-08"),
    ):
        _insert_transaction(
            connection,
            account_id=account_id,
            transaction_type="expense",
            amount_paise=amount,
            occurred_on=day,
            category_id=category_id,
        )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=500000,
        occurred_on="2026-12-01",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="transfer",
        amount_paise=500000,
        occurred_on="2026-12-05",
        transfer_account_id=ids["Bank"],
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=100000,
        occurred_on="2027-01-01",
        category_id=ids["Groceries"],
    )
    connection.commit()

    service = AnalyticsService(connection)
    breakdown = service.aggregate_spending_by_category("2026-12")

    assert [
        (item.category_name, item.path, item.nature, item.spent_paise)
        for item in breakdown
    ] == [
        ("Dining Out", "Lifestyle / Dining Out", "want", 30000),
        ("Groceries", "Groceries", "need", 25000),
        ("Old Hobby", "Old Hobby", "want", 10000),
    ]
    assert [item.category_id for item in breakdown] == [
        ids["Dining Out"],
        ids["Groceries"],
        int(archived_id),
    ]
    assert sum(item.spent_paise for item in breakdown) == 65000
    assert sum(item.spent_paise for item in breakdown) == (
        service.calculate_monthly_summary("2026-12").expense_paise
    )
    assert breakdown[0].share_percent_of(65000) == 46
    assert breakdown[0].share_percent_of(0) == 0
    assert service.aggregate_spending_by_category("2027-02") == []

    with pytest.raises(ValueError, match="YYYY-MM"):
        service.aggregate_spending_by_category("2026-13")
    with pytest.raises(ValueError, match="non-negative"):
        breakdown[0].share_percent_of(-1)


def test_daily_spending_series_includes_zero_spend_days_and_sums_expenses(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    for amount, day in (
        (12000, "2026-12-01"),
        (5000, "2026-12-01"),
        (7000, "2026-12-15"),
    ):
        _insert_transaction(
            connection,
            account_id=ids["Cash"],
            transaction_type="expense",
            amount_paise=amount,
            occurred_on=day,
            category_id=ids["Groceries"],
        )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=99999,
        occurred_on="2026-12-02",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="transfer",
        amount_paise=99999,
        occurred_on="2026-12-03",
        transfer_account_id=ids["Bank"],
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=88888,
        occurred_on="2027-01-01",
        category_id=ids["Groceries"],
    )
    connection.commit()

    service = AnalyticsService(connection)
    series = service.build_daily_spending_series("2026-12")

    assert len(series) == 31
    assert series[0] == DailySpending(date="2026-12-01", spent_paise=17000)
    assert series[1] == DailySpending(date="2026-12-02", spent_paise=0)
    assert series[14] == DailySpending(date="2026-12-15", spent_paise=7000)
    assert series[-1] == DailySpending(date="2026-12-31", spent_paise=0)
    assert [entry.date for entry in series] == [
        f"2026-12-{day:02d}" for day in range(1, 32)
    ]
    assert sum(entry.spent_paise for entry in series) == 24000
    assert sum(entry.spent_paise for entry in series) == (
        service.calculate_monthly_summary("2026-12").expense_paise
    )
    assert service.build_daily_spending_series("2027-02")[0] == DailySpending(
        date="2027-02-01",
        spent_paise=0,
    )

    with pytest.raises(ValueError, match="YYYY-MM"):
        service.build_daily_spending_series("2026-13")


@pytest.mark.parametrize(
    ("month", "days"),
    [
        ("2025-02", 28),
        ("2024-02", 29),
        ("2026-04", 30),
        ("2026-12", 31),
    ],
)
def test_daily_spending_series_covers_every_calendar_day(
    connection: sqlite3.Connection,
    month: str,
    days: int,
) -> None:
    series = AnalyticsService(connection).build_daily_spending_series(month)
    assert len(series) == days
    assert series[0].date.startswith(f"{month}-01")
    assert all(entry.spent_paise == 0 for entry in series)


@pytest.mark.parametrize("day", ["", "2026-12-1", "2026-02-30", "20261201"])
def test_daily_spending_rejects_invalid_dates(day: str) -> None:
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        DailySpending(date=day, spent_paise=0)


def test_daily_spending_rejects_negative_amount() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        DailySpending(date="2026-12-01", spent_paise=-1)


def test_dashboard_month_navigation_updates_selected_month() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            current_month = date.today().strftime("%Y-%m")
            assert screen.month == current_month
            label = screen.query_one("#dashboard-month-label", Static)
            assert current_month in str(label.render())

            await pilot.press("n")
            await pilot.pause()
            next_month = shift_month_key(current_month, 1)
            assert screen.month == next_month
            assert next_month in str(label.render())

            await pilot.press("p")
            await pilot.pause()
            assert screen.month == current_month

            await pilot.click("#dashboard-prev-month")
            await pilot.pause()
            assert screen.month == shift_month_key(current_month, -1)
            assert shift_month_key(current_month, -1) in str(label.render())

            await pilot.click("#dashboard-next-month")
            await pilot.pause()
            assert screen.month == current_month

    asyncio.run(run_app())


def test_dashboard_month_navigation_handles_year_boundary() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            screen._month = "2026-12"
            screen._update_month_label()
            await pilot.pause()
            await pilot.press("n")
            await pilot.pause()
            assert screen.month == "2027-01"
            await pilot.press("p")
            await pilot.pause()
            assert screen.month == "2026-12"
            screen._month = "2026-01"
            screen._update_month_label()
            await pilot.pause()
            await pilot.press("p")
            await pilot.pause()
            assert screen.month == "2025-12"

    asyncio.run(run_app())


def test_dashboard_summary_cards_show_income_spending_and_balance() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        month = date.today().strftime("%Y-%m")
        next_month = shift_month_key(month, 1)
        account = app.transaction_service.list_accounts()[0]
        assert account.id is not None
        categories = {
            category.name: category
            for category in app.transaction_service.list_categories()
        }
        groceries = categories["Groceries"]
        rent = categories["Rent"]
        assert groceries.id is not None and rent.id is not None
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="income",
            amount_paise=100000,
            occurred_on=f"{month}-01",
        )
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="expense",
            amount_paise=30000,
            occurred_on=f"{month}-02",
            category_id=groceries.id,
        )
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="income",
            amount_paise=50000,
            occurred_on=f"{next_month}-01",
        )
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="expense",
            amount_paise=70000,
            occurred_on=f"{next_month}-02",
            category_id=rent.id,
        )

        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            assert screen.month == month
            income_card = screen.query_one("#summary-income", SummaryCard)
            spending_card = screen.query_one("#summary-spending", SummaryCard)
            balance_card = screen.query_one("#summary-balance", SummaryCard)
            assert income_card.value == "₹1,000.00"
            assert spending_card.value == "₹300.00"
            assert balance_card.value == "₹700.00"
            assert "Surplus" in balance_card.label
            assert "₹1,000.00" in str(income_card.render())
            assert "₹300.00" in str(spending_card.render())
            assert "₹700.00" in str(balance_card.render())
            assert balance_card.has_class("summary-card-positive")
            assert income_card.has_class("summary-card-positive")

            await pilot.press("n")
            await pilot.pause()
            assert screen.month == next_month
            assert income_card.value == "₹500.00"
            assert spending_card.value == "₹700.00"
            assert balance_card.value == "-₹200.00"
            assert "Deficit" in balance_card.label
            assert balance_card.has_class("summary-card-negative")
            assert "-₹200.00" in str(balance_card.render())

            await pilot.press("p")
            await pilot.pause()
            assert screen.month == month
            assert balance_card.value == "₹700.00"
            assert balance_card.has_class("summary-card-positive")

    asyncio.run(run_app())


def test_dashboard_summary_cards_handle_empty_month_with_break_even_balance() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            assert screen.query_one("#summary-income", SummaryCard).value == "₹0.00"
            assert screen.query_one("#summary-spending", SummaryCard).value == "₹0.00"
            balance_card = screen.query_one("#summary-balance", SummaryCard)
            assert balance_card.value == "₹0.00"
            assert "Break even" in balance_card.label
            assert balance_card.tone == "neutral"

    asyncio.run(run_app())
