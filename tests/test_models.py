"""Tests for core domain model validation."""

import pytest

from models import Account, Budget, Category, Transaction


def test_valid_account() -> None:
    account = Account(None, "Cash", "cash", 0)

    assert account.name == "Cash"
    assert account.is_archived is False


@pytest.mark.parametrize(
    ("name", "kind", "balance"),
    [
        ("", "cash", 0),
        ("Cash", "crypto", 0),
        ("Cash", "cash", 10.5),
    ],
)
def test_invalid_account_rejected(name: str, kind: str, balance: int) -> None:
    with pytest.raises(ValueError):
        Account(None, name, kind, balance)


def test_valid_category() -> None:
    category = Category(None, "Groceries", "need")

    assert category.parent_id is None


@pytest.mark.parametrize("nature", ["optional", "", "MUST"])
def test_invalid_category_nature_rejected(nature: str) -> None:
    with pytest.raises(ValueError):
        Category(None, "Groceries", nature)


def test_category_cannot_parent_itself() -> None:
    with pytest.raises(ValueError):
        Category(1, "Groceries", "need", parent_id=1)


def test_valid_expense_transaction() -> None:
    transaction = Transaction(
        id=None,
        account_id=1,
        type="expense",
        amount_paise=15050,
        occurred_on="2026-12-24",
        category_id=2,
    )

    assert transaction.amount_paise == 15050


@pytest.mark.parametrize(
    "kwargs",
    [
        {"amount_paise": 0, "category_id": 2},
        {"amount_paise": -100, "category_id": 2},
        {"amount_paise": 100, "category_id": None},
        {"amount_paise": 100, "category_id": 2, "occurred_on": "2024-02-30"},
        {"amount_paise": 100, "category_id": 2, "occurred_on": "24-12-2026"},
        {"amount_paise": 100, "category_id": 2, "nature_override": "optional"},
    ],
)
def test_invalid_transaction_rejected(kwargs: dict) -> None:
    defaults = {
        "id": None,
        "account_id": 1,
        "type": "expense",
        "amount_paise": 100,
        "occurred_on": "2026-12-24",
        "category_id": 2,
    }
    defaults.update(kwargs)

    with pytest.raises(ValueError):
        Transaction(**defaults)


def test_transfer_transaction_rules() -> None:
    with pytest.raises(ValueError):
        Transaction(None, 1, "transfer", 100, "2026-12-24")

    with pytest.raises(ValueError):
        Transaction(
            None,
            1,
            "transfer",
            100,
            "2026-12-24",
            transfer_account_id=1,
        )

    with pytest.raises(ValueError):
        Transaction(
            None,
            1,
            "transfer",
            100,
            "2026-12-24",
            category_id=2,
            transfer_account_id=3,
        )

    transaction = Transaction(
        None,
        1,
        "transfer",
        100,
        "2026-12-24",
        transfer_account_id=3,
    )
    assert transaction.transfer_account_id == 3


def test_valid_spending_and_savings_budgets() -> None:
    spending = Budget(None, "2026-12", 50000, category_id=2)
    savings = Budget(None, "2026-12", 50000, kind="savings")

    assert spending.kind == "spending"
    assert savings.category_id is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"month": "2026-13"},
        {"month": "202612"},
        {"amount_paise": 0},
        {"amount_paise": -100},
        {"kind": "spending", "category_id": None},
        {"kind": "savings", "category_id": 2},
        {"kind": "savings", "include_descendants": True},
        {"kind": "other"},
    ],
)
def test_invalid_budget_rejected(kwargs: dict) -> None:
    defaults = {
        "id": None,
        "month": "2026-12",
        "amount_paise": 50000,
        "category_id": 2,
    }
    defaults.update(kwargs)

    with pytest.raises(ValueError):
        Budget(**defaults)
