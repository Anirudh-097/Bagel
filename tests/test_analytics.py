"""Tests for dashboard analytics calculations."""

import asyncio
from datetime import date
import sqlite3

import pytest
from textual.widgets import Static

from main import BagelApp
from models import (
    DailySpending,
    MonthlySummary,
    SavingsProgress,
    Transaction,
    WantsProgress,
    shift_month_key,
)
from screens.dashboard import DashboardScreen
from services.analytics_service import AnalyticsService
from services.transaction_service import TransactionService
from widgets.progress_indicators import (
    format_savings_progress,
    format_wants_progress,
)
from widgets.recent_transactions import format_recent_transactions
from widgets.spending_chart import (
    format_category_breakdown,
    format_daily_spending_chart,
    format_share_bar,
    format_spending_sparkline,
)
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


def _create_known_transactions(
    service: TransactionService,
    ids: dict[str, int],
) -> dict[str, Transaction]:
    """Create the deterministic two-month transaction dataset."""
    return {
        "jan_income_cash": service.create_transaction(
            account_id=ids["Cash"],
            type="income",
            amount_paise=1_000_000,
            occurred_on="2026-01-01",
            note="Salary",
        ),
        "jan_income_bank": service.create_transaction(
            account_id=ids["Bank"],
            type="income",
            amount_paise=250_050,
            occurred_on="2026-01-31",
            note="Interest",
        ),
        "jan_groceries_1": service.create_transaction(
            account_id=ids["Cash"],
            type="expense",
            amount_paise=120_025,
            occurred_on="2026-01-02",
            category_id=ids["Groceries"],
            note="Weekly shop",
        ),
        "jan_dining": service.create_transaction(
            account_id=ids["Bank"],
            type="expense",
            amount_paise=50_000,
            occurred_on="2026-01-02",
            category_id=ids["Dining Out"],
            note="Dinner",
        ),
        "jan_transfer": service.create_transaction(
            account_id=ids["Cash"],
            type="transfer",
            amount_paise=100_000,
            occurred_on="2026-01-10",
            transfer_account_id=ids["Bank"],
            note="Move to savings",
        ),
        "jan_groceries_2": service.create_transaction(
            account_id=ids["Cash"],
            type="expense",
            amount_paise=30_075,
            occurred_on="2026-01-15",
            category_id=ids["Groceries"],
            note="Top-up shop",
        ),
        "feb_rent": service.create_transaction(
            account_id=ids["Cash"],
            type="expense",
            amount_paise=200_000,
            occurred_on="2026-02-01",
            category_id=ids["Rent"],
            note="February rent",
        ),
        "feb_income": service.create_transaction(
            account_id=ids["Cash"],
            type="income",
            amount_paise=100_000,
            occurred_on="2026-02-03",
            note="Freelance",
        ),
    }


@pytest.fixture
def known_finance_records(
    connection: sqlite3.Connection,
) -> tuple[dict[str, int], dict[str, Transaction]]:
    """Seed a deterministic two-month transaction fixture."""
    ids = _seed_accounts_and_categories(connection)
    transactions = _create_known_transactions(
        TransactionService(connection),
        ids,
    )
    return ids, transactions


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


def test_category_breakdown_formatting_bars_and_truncation(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    long_category = connection.execute(
        "INSERT INTO categories (name, nature) VALUES (?, 'want')",
        ("A very long category name for truncation",),
    ).lastrowid
    assert long_category is not None
    for category_id, amount in (
        (ids["Groceries"], 6000),
        (ids["Dining Out"], 3000),
        (int(long_category), 1000),
    ):
        _insert_transaction(
            connection,
            account_id=ids["Cash"],
            transaction_type="expense",
            amount_paise=amount,
            occurred_on="2026-12-02",
            category_id=category_id,
        )
    connection.commit()
    breakdown = AnalyticsService(connection).aggregate_spending_by_category(
        "2026-12"
    )
    rendered = format_category_breakdown(
        breakdown,
        total_paise=10000,
        bar_width=10,
        label_width=28,
    )
    lines = rendered.splitlines()
    assert len(lines) == 3
    assert "Groceries" in lines[0]
    assert "₹60.00" in lines[0]
    assert " 60%  ██████░░░░" in lines[0]
    assert "Dining Out" in lines[1]
    assert " 30%  ███░░░░░░░" in lines[1]
    assert "A very long category name f…" in lines[2]
    assert " 10%  █░░░░░░░░░" in lines[2]
    assert format_share_bar(0) == "░░░░░░░░░░"
    assert format_share_bar(1) == "█░░░░░░░░░"
    assert format_share_bar(100) == "██████████"
    assert format_share_bar(150) == "██████████"
    with pytest.raises(ValueError, match="Percent"):
        format_share_bar(True)
    with pytest.raises(ValueError, match="width"):
        format_share_bar(50, width=0)
    with pytest.raises(ValueError, match="Total"):
        format_category_breakdown(breakdown, total_paise=-1)
    with pytest.raises(ValueError, match="Label width"):
        format_category_breakdown(breakdown, total_paise=100, label_width=3)


def test_dashboard_category_breakdown_updates_with_month() -> None:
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
        dining = categories["Dining Out"]
        assert groceries.id is not None and dining.id is not None
        for category_id, amount, day in (
            (groceries.id, 30000, f"{month}-01"),
            (dining.id, 60000, f"{month}-02"),
        ):
            app.transaction_service.create_transaction(
                account_id=account.id,
                type="expense",
                amount_paise=amount,
                occurred_on=day,
                category_id=category_id,
            )

        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            breakdown = screen.query_one("#category-breakdown", Static)
            empty = screen.query_one("#category-breakdown-empty", Static)
            text = str(breakdown.render())
            assert "Lifestyle / Dining Out" in text
            assert "₹600.00" in text
            assert "66%" in text
            assert "██████░░░░" in text
            assert "Daily Living / Groceries" in text
            assert "₹300.00" in text
            assert "33%" in text
            assert text.index("Dining Out") < text.index("Groceries")
            assert breakdown.has_class("hidden") is False
            assert empty.has_class("hidden") is True

            await pilot.press("n")
            await pilot.pause()
            assert screen.month == next_month
            assert breakdown.has_class("hidden") is True
            assert empty.has_class("hidden") is False
            assert "No spending" in str(empty.render())

            await pilot.press("p")
            await pilot.pause()
            assert "₹600.00" in str(breakdown.render())
            assert breakdown.has_class("hidden") is False

    asyncio.run(run_app())


def test_daily_spending_chart_marks_zero_days_and_scales_peak() -> None:
    series = [
        DailySpending(date="2026-12-01", spent_paise=10000),
        DailySpending(date="2026-12-02", spent_paise=0),
        DailySpending(date="2026-12-03", spent_paise=20000),
    ]
    assert format_spending_sparkline(series) == "▄·█"
    rendered = format_daily_spending_chart(series)
    lines = rendered.splitlines()
    assert lines[0] == "▄·█"
    assert lines[1].startswith("1")
    assert "3" in lines[1]
    assert "Peak 12-03: ₹200.00" in lines[2]
    assert "Zero-spend days: 1" in lines[2]
    assert "Total: ₹300.00" in lines[2]

    empty_series = [
        DailySpending(date=f"2026-12-{day:02d}", spent_paise=0)
        for day in range(1, 32)
    ]
    assert format_spending_sparkline(empty_series) == "·" * 31
    empty_rendered = format_daily_spending_chart(empty_series)
    assert empty_rendered.splitlines()[0] == "·" * 31
    assert "No spending recorded in this month." in empty_rendered
    assert format_daily_spending_chart([]) == ""
    assert format_spending_sparkline([]) == ""


def test_dashboard_daily_spending_chart_updates_with_month() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        month = date.today().strftime("%Y-%m")
        next_month = shift_month_key(month, 1)
        account = app.transaction_service.list_accounts()[0]
        assert account.id is not None
        groceries = next(
            category
            for category in app.transaction_service.list_categories()
            if category.name == "Groceries"
        )
        assert groceries.id is not None
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="expense",
            amount_paise=10000,
            occurred_on=f"{month}-01",
            category_id=groceries.id,
        )
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="expense",
            amount_paise=20000,
            occurred_on=f"{month}-03",
            category_id=groceries.id,
        )

        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            chart = screen.query_one("#daily-spending-chart", Static)
            lines = str(chart.render()).splitlines()
            assert len(lines) == 3
            assert lines[0].startswith("▄·█")
            day_count = len(lines[0])
            assert day_count >= 28
            assert lines[0].count("·") == day_count - 2
            assert f"Peak {month[5:]}-03: ₹200.00" in lines[2]
            assert "Zero-spend days:" in lines[2]
            assert "Total: ₹300.00" in lines[2]

            await pilot.press("n")
            await pilot.pause()
            assert screen.month == next_month
            lines = str(chart.render()).splitlines()
            assert set(lines[0]) == {"·"}
            assert "No spending recorded in this month." in lines[2]

            await pilot.press("p")
            await pilot.pause()
            lines = str(chart.render()).splitlines()
            assert lines[0].startswith("▄·█")
            assert "Total: ₹300.00" in lines[2]

    asyncio.run(run_app())


def test_savings_progress_uses_net_cash_flow_and_ignores_savings_as_expense(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=150000,
        occurred_on="2026-12-01",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=60000,
        occurred_on="2026-12-02",
        category_id=ids["Groceries"],
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="transfer",
        amount_paise=50000,
        occurred_on="2026-12-03",
        transfer_account_id=ids["Bank"],
    )
    connection.commit()
    from services.budget_service import BudgetService

    budget_service = BudgetService(connection)
    service = AnalyticsService(connection)

    no_target = service.calculate_savings_progress("2026-12")
    assert no_target == SavingsProgress(
        month="2026-12",
        target_paise=None,
        saved_paise=90000,
        net_balance_paise=90000,
    )
    assert no_target.status == "no_target"
    assert no_target.remaining_paise is None
    assert no_target.percent == 0
    assert "No savings target set for 2026-12" in format_savings_progress(no_target)

    budget_service.set_savings_target(month="2026-12", amount_paise=100000)
    summary = service.calculate_monthly_summary("2026-12")
    assert summary.expense_paise == 60000
    progress = service.calculate_savings_progress("2026-12")
    assert progress.target_paise == 100000
    assert progress.saved_paise == 90000
    assert progress.remaining_paise == 10000
    assert progress.percent == 90
    assert progress.status == "under"
    rendered = format_savings_progress(progress)
    assert "Savings target: ₹1,000.00" in rendered
    assert "Saved: ₹900.00 (90%)" in rendered
    assert "₹100.00 remaining" in rendered
    assert "█████████░ 90%" in rendered
    assert "In progress" in rendered

    budget_service.update_savings_target(
        budget_service.get_savings_target("2026-12").id or 0,
        month="2026-12",
        percentage_bps=5000,
    )
    percent_target = service.calculate_savings_progress("2026-12")
    assert percent_target.target_paise == 75000
    assert percent_target.saved_paise == 90000
    assert percent_target.remaining_paise == -15000
    assert percent_target.percent == 120
    assert percent_target.status == "reached"
    rendered = format_savings_progress(percent_target)
    assert "₹150.00 beyond target" in rendered
    assert "Target reached" in rendered


def test_savings_progress_reports_zero_saved_for_negative_cash_flow(
    connection: sqlite3.Connection,
) -> None:
    ids = _seed_accounts_and_categories(connection)
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="income",
        amount_paise=20000,
        occurred_on="2026-12-01",
    )
    _insert_transaction(
        connection,
        account_id=ids["Cash"],
        transaction_type="expense",
        amount_paise=50000,
        occurred_on="2026-12-02",
        category_id=ids["Dining Out"],
    )
    connection.commit()
    from services.budget_service import BudgetService

    BudgetService(connection).set_savings_target(
        month="2026-12",
        amount_paise=10000,
    )
    progress = AnalyticsService(connection).calculate_savings_progress("2026-12")
    assert progress.saved_paise == 0
    assert progress.net_balance_paise == -30000
    assert progress.status == "under"
    assert progress.percent == 0
    rendered = format_savings_progress(progress)
    assert "Saved: ₹0.00 (0%)" in rendered
    assert "net cash flow -₹300.00" in rendered


def test_wants_progress_uses_effective_nature_and_avoids_overlapping_budgets(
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
    connection.commit()
    for category_id, amount, nature_override in (
        (ids["Dining Out"], 30000, None),
        (ids["Dining Out"], 10000, "need"),
        (ids["Groceries"], 20000, "want"),
        (ids["Rent"], 40000, None),
    ):
        _insert_transaction(
            connection,
            account_id=ids["Cash"],
            transaction_type="expense",
            amount_paise=amount,
            occurred_on="2026-12-02",
            category_id=category_id,
            nature_override=nature_override,
        )
    connection.commit()
    service = AnalyticsService(connection)
    from services.budget_service import BudgetService

    budget_service = BudgetService(connection)
    no_budgets = service.calculate_wants_progress("2026-12")
    assert no_budgets == WantsProgress(
        month="2026-12",
        target_paise=None,
        spent_paise=50000,
    )
    assert no_budgets.status == "no_target"
    assert no_budgets.remaining_paise is None
    assert "No wants budgets set for 2026-12" in format_wants_progress(
        no_budgets
    )

    budget_service.create_budget(
        month="2026-12",
        category_id=int(lifestyle_id),
        amount_paise=100000,
        include_descendants=True,
    )
    budget_service.create_budget(
        month="2026-12",
        category_id=ids["Dining Out"],
        amount_paise=40000,
    )
    budget_service.create_budget(
        month="2026-12",
        category_id=ids["Groceries"],
        amount_paise=90000,
    )
    progress = service.calculate_wants_progress("2026-12")
    assert progress.target_paise == 100000
    assert progress.spent_paise == 50000
    assert progress.remaining_paise == 50000
    assert progress.percent == 50
    assert progress.status == "under"
    rendered = format_wants_progress(progress)
    assert "Wants budget: ₹1,000.00" in rendered
    assert "Wants spent: ₹500.00 (50%)" in rendered
    assert "₹500.00 remaining" in rendered
    assert "Under" in rendered

    budget_service.delete_budget(
        next(
            budget.id
            for budget in budget_service.list_budgets(month="2026-12")
            if budget.category_id == ids["Dining Out"]
        )
        or 0
    )
    budget_service.delete_budget(
        next(
            budget.id
            for budget in budget_service.list_budgets(month="2026-12")
            if budget.category_id == int(lifestyle_id)
        )
        or 0
    )
    # Recreate root without descendant roll-up and a separate child budget.
    budget_service.create_budget(
        month="2026-12",
        category_id=int(lifestyle_id),
        amount_paise=30000,
        include_descendants=False,
    )
    budget_service.create_budget(
        month="2026-12",
        category_id=ids["Dining Out"],
        amount_paise=25000,
    )
    layered = service.calculate_wants_progress("2026-12")
    assert layered.target_paise == 55000
    assert layered.status == "warning"
    assert layered.percent == 90
    assert "Near limit" in format_wants_progress(layered)

    for budget in budget_service.list_budgets(month="2026-12"):
        if budget.category_id in (int(lifestyle_id), ids["Dining Out"]):
            assert budget.id is not None
            budget_service.delete_budget(budget.id)
    budget_service.create_budget(
        month="2026-12",
        category_id=ids["Dining Out"],
        amount_paise=40000,
    )
    exceeded = service.calculate_wants_progress("2026-12")
    assert exceeded.target_paise == 40000
    assert exceeded.remaining_paise == -10000
    assert exceeded.status == "exceeded"
    rendered = format_wants_progress(exceeded)
    assert "₹100.00 over budget" in rendered
    assert "Exceeded" in rendered
    assert exceeded.percent == 125


def test_dashboard_savings_and_wants_progress_update_with_month() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        month = date.today().strftime("%Y-%m")
        account = app.transaction_service.list_accounts()[0]
        assert account.id is not None
        categories = {
            category.name: category
            for category in app.transaction_service.list_categories()
        }
        dining = categories["Dining Out"]
        assert dining.id is not None
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="income",
            amount_paise=150000,
            occurred_on=f"{month}-01",
        )
        app.transaction_service.create_transaction(
            account_id=account.id,
            type="expense",
            amount_paise=60000,
            occurred_on=f"{month}-02",
            category_id=dining.id,
        )
        app.budget_service.set_savings_target(
            month=month,
            amount_paise=100000,
        )
        app.budget_service.create_budget(
            month=month,
            category_id=dining.id,
            amount_paise=50000,
        )

        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            savings = screen.query_one("#savings-progress", Static)
            wants = screen.query_one("#wants-progress", Static)
            savings_text = str(savings.render())
            wants_text = str(wants.render())
            assert "Savings target: ₹1,000.00" in savings_text
            assert "Saved: ₹900.00 (90%)" in savings_text
            assert "₹100.00 remaining" in savings_text
            assert "In progress" in savings_text
            assert "Wants budget: ₹500.00" in wants_text
            assert "Wants spent: ₹600.00 (120%)" in wants_text
            assert "₹100.00 over budget" in wants_text
            assert "Exceeded" in wants_text

            await pilot.press("n")
            await pilot.pause()
            assert "No savings target set" in str(savings.render())
            assert "No wants budgets set" in str(wants.render())

            await pilot.press("p")
            await pilot.pause()
            assert "Saved: ₹900.00 (90%)" in str(savings.render())
            assert "Exceeded" in str(wants.render())

    asyncio.run(run_app())


def test_recent_transactions_format_signs_categories_notes_and_limit() -> None:
    transactions = [
        Transaction(
            id=6,
            account_id=1,
            type="income",
            amount_paise=50000,
            occurred_on="2026-12-06",
            note="Salary",
        ),
        Transaction(
            id=5,
            account_id=1,
            type="expense",
            amount_paise=12050,
            occurred_on="2026-12-05",
            category_id=1,
            note="A very long note that should be shortened",
        ),
        Transaction(
            id=4,
            account_id=1,
            type="transfer",
            amount_paise=20000,
            occurred_on="2026-12-04",
            transfer_account_id=2,
            note="Move to savings",
        ),
        Transaction(
            id=3,
            account_id=1,
            type="expense",
            amount_paise=700,
            occurred_on="2026-12-03",
            category_id=99,
        ),
    ]
    rendered = format_recent_transactions(
        transactions,
        {1: "Daily Living / Groceries"},
        limit=3,
        category_width=24,
        note_width=12,
    )
    lines = rendered.splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("2026-12-06  Income")
    assert "+₹500.00" in lines[0]
    assert "Daily Living / Groceries" in lines[1]
    assert "-₹120.50" in lines[1]
    assert "A very long…" in lines[1]
    assert "Transfer" in lines[2]
    assert "₹200.00" in lines[2]
    assert "+₹200.00" not in lines[2]
    assert "-₹200.00" not in lines[2]
    assert format_recent_transactions([], {}) == ""
    with pytest.raises(ValueError, match="limit"):
        format_recent_transactions(transactions, {}, limit=0)
    with pytest.raises(ValueError, match="Category width"):
        format_recent_transactions(transactions, {}, category_width=3)
    with pytest.raises(ValueError, match="Note width"):
        format_recent_transactions(transactions, {}, note_width=3)


def test_dashboard_recent_transactions_show_latest_and_update_with_month() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        month = date.today().strftime("%Y-%m")
        account = app.transaction_service.list_accounts()[0]
        assert account.id is not None
        dining = next(
            category
            for category in app.transaction_service.list_categories()
            if category.name == "Dining Out"
        )
        assert dining.id is not None
        for day in range(1, 7):
            app.transaction_service.create_transaction(
                account_id=account.id,
                type="expense",
                amount_paise=10000 + day,
                occurred_on=f"{month}-{day:02d}",
                category_id=dining.id,
                note=f"Note {day}",
            )

        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            recent = screen.query_one("#dashboard-recent-transactions", Static)
            empty = screen.query_one("#dashboard-recent-empty", Static)
            text = str(recent.render())
            lines = text.splitlines()
            assert len(lines) == 5
            assert f"{month}-06" in lines[0]
            assert f"{month}-02" in lines[-1]
            assert f"{month}-01" not in text
            assert "Lifestyle / Dining Out" in lines[0]
            assert "-₹100.06" in lines[0]
            assert "Note 6" in lines[0]
            assert recent.has_class("hidden") is False
            assert empty.has_class("hidden") is True

            await pilot.press("n")
            await pilot.pause()
            assert recent.has_class("hidden") is True
            assert empty.has_class("hidden") is False
            assert "No transactions recorded" in str(empty.render())

            await pilot.press("p")
            await pilot.pause()
            assert recent.has_class("hidden") is False
            assert f"{month}-06" in str(recent.render())

    asyncio.run(run_app())


def test_analytics_reconciles_known_transaction_fixture_across_months(
    connection: sqlite3.Connection,
    known_finance_records: tuple[dict[str, int], dict[str, Transaction]],
) -> None:
    _, _transactions = known_finance_records
    service = AnalyticsService(connection)
    transaction_service = TransactionService(connection)
    history = transaction_service.list_transactions()

    expected_totals = {
        "2026-01": (1_250_050, 200_100, 1_049_950, 31),
        "2026-02": (100_000, 200_000, -100_000, 28),
    }
    expected_categories = {
        "2026-01": [("Groceries", 150_100), ("Dining Out", 50_000)],
        "2026-02": [("Rent", 200_000)],
    }
    expected_non_zero_days = {
        "2026-01": {
            "2026-01-02": 170_025,
            "2026-01-15": 30_075,
        },
        "2026-02": {"2026-02-01": 200_000},
    }
    for month, (income, expense, balance, day_count) in expected_totals.items():
        month_history = [
            transaction
            for transaction in history
            if transaction.occurred_on.startswith(f"{month}-")
        ]
        history_income = sum(
            transaction.amount_paise
            for transaction in month_history
            if transaction.type == "income"
        )
        history_expense = sum(
            transaction.amount_paise
            for transaction in month_history
            if transaction.type == "expense"
        )
        assert (history_income, history_expense) == (income, expense)

        summary = service.calculate_monthly_summary(month)
        assert summary == MonthlySummary(
            month=month,
            income_paise=income,
            expense_paise=expense,
        )
        assert summary.balance_paise == balance

        breakdown = service.aggregate_spending_by_category(month)
        assert [
            (item.category_name, item.spent_paise) for item in breakdown
        ] == expected_categories[month]
        assert sum(item.spent_paise for item in breakdown) == expense

        series = service.build_daily_spending_series(month)
        assert len(series) == day_count
        assert [entry.date for entry in series] == [
            f"{month}-{day:02d}" for day in range(1, day_count + 1)
        ]
        assert {
            entry.date: entry.spent_paise
            for entry in series
            if entry.spent_paise > 0
        } == expected_non_zero_days[month]
        assert sum(entry.spent_paise for entry in series) == expense

    january_breakdown = service.aggregate_spending_by_category("2026-01")
    assert [
        item.share_percent_of(200_100) for item in january_breakdown
    ] == [75, 24]
    assert (
        service.aggregate_spending_by_category("2026-02")[0].share_percent_of(
            200_000
        )
        == 100
    )


def test_editing_and_deleting_transactions_updates_analytics_reports(
    connection: sqlite3.Connection,
    known_finance_records: tuple[dict[str, int], dict[str, Transaction]],
) -> None:
    ids, transactions = known_finance_records
    service = AnalyticsService(connection)
    transaction_service = TransactionService(connection)
    moved = transactions["jan_groceries_1"]
    assert moved.id is not None

    transaction_service.update_transaction(
        moved.id,
        account_id=ids["Cash"],
        type="expense",
        amount_paise=25_000,
        occurred_on="2026-02-05",
        category_id=ids["Dining Out"],
        note="Moved from January",
    )

    january = service.calculate_monthly_summary("2026-01")
    assert (
        january.income_paise,
        january.expense_paise,
        january.balance_paise,
    ) == (1_250_050, 80_075, 1_169_975)
    february = service.calculate_monthly_summary("2026-02")
    assert (
        february.income_paise,
        february.expense_paise,
        february.balance_paise,
    ) == (100_000, 225_000, -125_000)
    assert [
        (item.category_name, item.spent_paise)
        for item in service.aggregate_spending_by_category("2026-01")
    ] == [("Dining Out", 50_000), ("Groceries", 30_075)]
    assert [
        (item.category_name, item.spent_paise)
        for item in service.aggregate_spending_by_category("2026-02")
    ] == [("Rent", 200_000), ("Dining Out", 25_000)]
    assert {
        entry.date: entry.spent_paise
        for entry in service.build_daily_spending_series("2026-01")
        if entry.spent_paise > 0
    } == {"2026-01-02": 50_000, "2026-01-15": 30_075}
    assert {
        entry.date: entry.spent_paise
        for entry in service.build_daily_spending_series("2026-02")
        if entry.spent_paise > 0
    } == {"2026-02-01": 200_000, "2026-02-05": 25_000}

    transaction_service.delete_transaction(moved.id)

    assert service.calculate_monthly_summary("2026-01") == january
    february = service.calculate_monthly_summary("2026-02")
    assert (
        february.income_paise,
        february.expense_paise,
        february.balance_paise,
    ) == (100_000, 200_000, -100_000)
    assert [
        (item.category_name, item.spent_paise)
        for item in service.aggregate_spending_by_category("2026-02")
    ] == [("Rent", 200_000)]
    assert {
        entry.date: entry.spent_paise
        for entry in service.build_daily_spending_series("2026-02")
        if entry.spent_paise > 0
    } == {"2026-02-01": 200_000}


def test_dashboard_known_fixture_updates_every_widget_across_months() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        with app._connection:
            app._connection.execute(
                "INSERT INTO accounts (name, kind) VALUES ('Bank', 'bank')"
            )
        accounts = {
            account.name: account
            for account in app.transaction_service.list_accounts()
        }
        categories = {
            category.name: category
            for category in app.transaction_service.list_categories()
        }
        ids = {
            "Cash": accounts["Cash"].id,
            "Bank": accounts["Bank"].id,
            "Groceries": categories["Groceries"].id,
            "Dining Out": categories["Dining Out"].id,
            "Rent": categories["Rent"].id,
        }
        assert all(value is not None for value in ids.values())
        numeric_ids = {
            name: int(value)
            for name, value in ids.items()
            if value is not None
        }
        _create_known_transactions(app.transaction_service, numeric_ids)
        app.budget_service.set_savings_target(
            month="2026-01",
            amount_paise=500_000,
        )
        app.budget_service.create_budget(
            month="2026-01",
            category_id=numeric_ids["Dining Out"],
            amount_paise=40_000,
        )
        app.budget_service.set_savings_target(
            month="2026-02",
            amount_paise=150_000,
        )
        app.budget_service.create_budget(
            month="2026-02",
            category_id=numeric_ids["Dining Out"],
            amount_paise=100_000,
        )

        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DashboardScreen)
            screen._month = "2026-01"
            screen._update_month_label()
            screen._refresh_dashboard()
            await pilot.pause()

            income_card = screen.query_one("#summary-income", SummaryCard)
            spending_card = screen.query_one("#summary-spending", SummaryCard)
            balance_card = screen.query_one("#summary-balance", SummaryCard)
            breakdown = screen.query_one("#category-breakdown", Static)
            breakdown_empty = screen.query_one(
                "#category-breakdown-empty",
                Static,
            )
            daily_chart = screen.query_one("#daily-spending-chart", Static)
            savings = screen.query_one("#savings-progress", Static)
            wants = screen.query_one("#wants-progress", Static)
            recent = screen.query_one("#dashboard-recent-transactions", Static)

            assert income_card.value == "₹12,500.50"
            assert spending_card.value == "₹2,001.00"
            assert balance_card.value == "₹10,499.50"
            assert "Surplus" in balance_card.label
            breakdown_text = str(breakdown.render())
            assert "Daily Living / Groceries" in breakdown_text
            assert "₹1,501.00" in breakdown_text
            assert "75%" in breakdown_text
            assert "Lifestyle / Dining Out" in breakdown_text
            assert "₹500.00" in breakdown_text
            assert "24%" in breakdown_text
            assert breakdown_text.index("Groceries") < breakdown_text.index(
                "Dining Out"
            )
            assert breakdown.has_class("hidden") is False
            assert breakdown_empty.has_class("hidden") is True
            daily_lines = str(daily_chart.render()).splitlines()
            assert len(daily_lines) == 3
            assert len(daily_lines[0]) == 31
            assert daily_lines[0][1] == "█"
            assert daily_lines[0][14] == "▂"
            assert daily_lines[0].count("·") == 29
            assert "Peak 01-02: ₹1,700.25" in daily_lines[2]
            assert "Zero-spend days: 29" in daily_lines[2]
            assert "Total: ₹2,001.00" in daily_lines[2]
            savings_text = str(savings.render())
            assert "Savings target: ₹5,000.00" in savings_text
            assert "Saved: ₹10,499.50 (209%)" in savings_text
            assert "₹5,499.50 beyond target" in savings_text
            assert "Target reached" in savings_text
            wants_text = str(wants.render())
            assert "Wants budget: ₹400.00" in wants_text
            assert "Wants spent: ₹500.00 (125%)" in wants_text
            assert "₹100.00 over budget" in wants_text
            assert "Exceeded" in wants_text
            recent_lines = str(recent.render()).splitlines()
            assert len(recent_lines) == 5
            assert "2026-01-31" in recent_lines[0]
            assert "+₹2,500.50" in recent_lines[0]
            assert "Transfer" in str(recent.render())
            assert "-₹1,200.25" in str(recent.render())
            assert "2026-01-01" not in str(recent.render())

            await pilot.press("n")
            await pilot.pause()
            assert screen.month == "2026-02"
            assert income_card.value == "₹1,000.00"
            assert spending_card.value == "₹2,000.00"
            assert balance_card.value == "-₹1,000.00"
            assert "Deficit" in balance_card.label
            assert balance_card.has_class("summary-card-negative")
            breakdown_text = str(breakdown.render())
            assert "Housing / Rent" in breakdown_text
            assert "₹2,000.00" in breakdown_text
            assert "100%" in breakdown_text
            assert "Dining Out" not in breakdown_text
            daily_lines = str(daily_chart.render()).splitlines()
            assert len(daily_lines[0]) == 28
            assert daily_lines[0][0] == "█"
            assert daily_lines[0].count("·") == 27
            assert "Peak 02-01: ₹2,000.00" in daily_lines[2]
            assert "Zero-spend days: 27" in daily_lines[2]
            assert "Total: ₹2,000.00" in daily_lines[2]
            savings_text = str(savings.render())
            assert "Savings target: ₹1,500.00" in savings_text
            assert "Saved: ₹0.00 (0%)" in savings_text
            assert "₹1,500.00 remaining" in savings_text
            assert "net cash flow -₹1,000.00" in savings_text
            assert "In progress" in savings_text
            wants_text = str(wants.render())
            assert "Wants budget: ₹1,000.00" in wants_text
            assert "Wants spent: ₹0.00 (0%)" in wants_text
            assert "₹1,000.00 remaining" in wants_text
            assert "Under" in wants_text
            recent_text = str(recent.render())
            assert len(recent_text.splitlines()) == 2
            assert "2026-02-03" in recent_text
            assert "+₹1,000.00" in recent_text
            assert "Housing / Rent" in recent_text
            assert "-₹2,000.00" in recent_text

            await pilot.press("p")
            await pilot.pause()
            assert screen.month == "2026-01"
            assert income_card.value == "₹12,500.50"
            assert balance_card.has_class("summary-card-positive")
            assert "Daily Living / Groceries" in str(breakdown.render())
            assert "Peak 01-02: ₹1,700.25" in str(daily_chart.render())
            assert "Target reached" in str(savings.render())
            assert "Exceeded" in str(wants.render())
            assert "2026-01-31" in str(recent.render())

    asyncio.run(run_app())
