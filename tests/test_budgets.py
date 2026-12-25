"""Tests for monthly budget validation and records."""

import sqlite3

import pytest

from database.budget_repository import insert_budget
from models import (
    Budget,
    BudgetProgress,
    month_date_bounds,
    validate_month_key,
)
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
