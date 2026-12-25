"""Budget service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.budget_repository import (
    delete_budget as delete_budget_record,
    fetch_budget,
    fetch_budgets,
    find_budget_for_category_month,
    insert_budget,
    sum_expenses_in_period,
    update_budget as update_budget_record,
)
from database.category_repository import (
    fetch_category,
    list_categories as list_category_records,
)
from models import (
    BUDGET_KINDS,
    Budget,
    BudgetProgress,
    Category,
    month_date_bounds,
    validate_month_key,
)


class BudgetNotFoundError(LookupError):
    """Raised when a budget identifier does not match a stored record."""


class BudgetService:
    """Read and manage monthly spending budgets and savings targets."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_budget(
        self,
        *,
        month: str,
        category_id: int,
        amount_paise: int,
        include_descendants: bool = False,
    ) -> Budget:
        """Validate and persist a fixed-amount spending budget."""
        validate_month_key(month)
        self._validate_category(category_id)
        self._ensure_available_slot(
            month,
            category_id,
            budget_id=None,
        )
        budget = Budget(
            id=None,
            month=month,
            amount_paise=amount_paise,
            category_id=category_id,
            kind="spending",
            include_descendants=include_descendants,
        )
        with self._connection:
            budget_id = insert_budget(self._connection, budget)
        return replace(budget, id=budget_id)

    def get_budget(self, budget_id: int) -> Budget:
        """Return one budget or raise when the identifier is missing."""
        self._validate_budget_id(budget_id)
        budget = fetch_budget(self._connection, budget_id)
        if budget is None:
            raise BudgetNotFoundError(f"Budget {budget_id} does not exist.")
        return budget

    def update_budget(
        self,
        budget_id: int,
        *,
        month: str,
        category_id: int,
        amount_paise: int,
        include_descendants: bool = False,
    ) -> Budget:
        """Validate and persist changes to an existing fixed spending budget."""
        self._validate_budget_id(budget_id)
        existing = self.get_budget(budget_id)
        if existing.kind != "spending":
            raise ValueError("Only spending budgets can be edited with this form.")
        validate_month_key(month)
        self._validate_category(category_id)
        self._ensure_available_slot(
            month,
            category_id,
            budget_id=budget_id,
        )
        updated = Budget(
            id=budget_id,
            month=month,
            amount_paise=amount_paise,
            category_id=category_id,
            kind=existing.kind,
            include_descendants=include_descendants,
        )
        with self._connection:
            if not update_budget_record(self._connection, updated):
                raise BudgetNotFoundError(f"Budget {budget_id} does not exist.")
        return updated

    def delete_budget(self, budget_id: int) -> None:
        """Delete an existing budget or raise when the identifier is missing."""
        self._validate_budget_id(budget_id)
        with self._connection:
            if not delete_budget_record(self._connection, budget_id):
                raise BudgetNotFoundError(f"Budget {budget_id} does not exist.")

    def calculate_period_spending(
        self,
        *,
        month: str,
        category_id: int,
        include_descendants: bool = False,
    ) -> int:
        """Return actual expense spending for a category in a calendar month."""
        validate_month_key(month)
        if (
            not isinstance(category_id, int)
            or isinstance(category_id, bool)
            or category_id <= 0
        ):
            raise ValueError("Category id must be a positive integer.")
        if fetch_category(self._connection, category_id) is None:
            raise ValueError("Category does not exist.")
        if not isinstance(include_descendants, bool):
            raise ValueError("include_descendants must be a boolean.")
        date_from, date_to = month_date_bounds(month)
        return sum_expenses_in_period(
            self._connection,
            date_from=date_from,
            date_to=date_to,
            category_id=category_id,
            include_descendants=include_descendants,
        )

    def calculate_budget_spending(self, budget_id: int) -> int:
        """Return actual expense spending for a stored spending budget."""
        budget = self.get_budget(budget_id)
        if budget.kind != "spending" or budget.category_id is None:
            raise ValueError("Savings targets are not spending budgets.")
        return self.calculate_period_spending(
            month=budget.month,
            category_id=budget.category_id,
            include_descendants=budget.include_descendants,
        )

    def get_budget_progress(self, budget_id: int) -> BudgetProgress:
        """Return limit, spending, remaining amount and status for a budget."""
        budget = self.get_budget(budget_id)
        if budget.kind != "spending" or budget.category_id is None:
            raise ValueError("Savings targets are not spending budgets.")
        if budget.amount_paise is None:
            raise ValueError("Budget amount is not fixed.")
        return BudgetProgress(
            budget=budget,
            limit_paise=budget.amount_paise,
            spent_paise=self.calculate_budget_spending(budget_id),
        )

    def list_budget_progress(self, month: str) -> list[BudgetProgress]:
        """Return spending budget progress for a month ordered by category."""
        validate_month_key(month)
        budgets = self.list_budgets(month=month, kind="spending")
        progress: list[BudgetProgress] = []
        for budget in budgets:
            if budget.id is None or budget.amount_paise is None:
                continue
            spent = self.calculate_budget_spending(budget.id)
            progress.append(
                BudgetProgress(
                    budget=budget,
                    limit_paise=budget.amount_paise,
                    spent_paise=spent,
                )
            )

        def sort_key(item: BudgetProgress) -> tuple[str, int]:
            category_id = item.budget.category_id
            category = (
                fetch_category(self._connection, category_id)
                if category_id is not None
                else None
            )
            name = category.name.casefold() if category is not None else ""
            return (name, item.budget.id or 0)

        return sorted(progress, key=sort_key)

    def list_categories(self) -> list[Category]:
        """Return active categories available for budget creation."""
        return list_category_records(self._connection)

    def list_budgets(
        self,
        *,
        month: str | None = None,
        kind: str | None = None,
    ) -> list[Budget]:
        """Return budgets, optionally filtered by month and kind."""
        if month is not None:
            validate_month_key(month)
        if kind is not None and kind not in BUDGET_KINDS:
            raise ValueError(
                "Budget kind must be one of: "
                f"{', '.join(sorted(BUDGET_KINDS))}."
            )
        return fetch_budgets(
            self._connection,
            month=month,
            kind=kind,
        )

    def _validate_category(self, category_id: int) -> None:
        if (
            not isinstance(category_id, int)
            or isinstance(category_id, bool)
            or category_id <= 0
        ):
            raise ValueError("Category id must be a positive integer.")
        category = fetch_category(self._connection, category_id)
        if category is None:
            raise ValueError("Category does not exist.")
        if category.is_archived:
            raise ValueError("Category is archived.")

    def _ensure_available_slot(
        self,
        month: str,
        category_id: int,
        *,
        budget_id: int | None,
    ) -> None:
        existing = find_budget_for_category_month(
            self._connection,
            month,
            category_id,
        )
        if existing is not None and existing.id != budget_id:
            raise ValueError(
                "A budget for this category and month already exists."
            )

    @staticmethod
    def _validate_budget_id(budget_id: int) -> None:
        if (
            not isinstance(budget_id, int)
            or isinstance(budget_id, bool)
            or budget_id <= 0
        ):
            raise ValueError("Budget id must be a positive integer.")
