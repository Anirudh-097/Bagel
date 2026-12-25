"""Tests for monthly budget validation and records."""

import sqlite3

import pytest

from database.budget_repository import insert_budget
from models import Budget, month_date_bounds, validate_month_key
from services.budget_service import BudgetNotFoundError, BudgetService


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
