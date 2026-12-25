"""Budget service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.budget_repository import (
    delete_budget as delete_budget_record,
    fetch_budget,
    fetch_budgets,
    find_budget_for_category_month,
    find_savings_budget_for_month,
    insert_budget,
    sum_expenses_in_period,
    sum_income_in_period,
    sum_percentage_allocations_for_month,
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
    """Read and manage monthly spending budgets and savings targets.

    Fixed and percentage budgets may be mixed. Percentage limits are
    calculated from total income transactions (type ``income``) recorded in
    the same calendar month across all accounts. Transfers, expenses and
    other months' income are excluded, and the derived limit is rounded down
    to whole paise.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_budget(
        self,
        *,
        month: str,
        category_id: int,
        amount_paise: int | None = None,
        include_descendants: bool = False,
        percentage_bps: int | None = None,
    ) -> Budget:
        """Validate and persist a fixed or percentage spending budget."""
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
            percentage_bps=percentage_bps,
        )
        self._ensure_percentage_consistency(budget, exclude_budget_id=None)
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
        amount_paise: int | None = None,
        include_descendants: bool = False,
        percentage_bps: int | None = None,
    ) -> Budget:
        """Validate and persist changes to an existing spending budget."""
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
            percentage_bps=percentage_bps,
        )
        self._ensure_percentage_consistency(
            updated,
            exclude_budget_id=budget_id,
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

    def get_savings_target(self, month: str) -> Budget | None:
        """Return the savings target for a month, or None when not set."""
        validate_month_key(month)
        return find_savings_budget_for_month(self._connection, month)

    def set_savings_target(
        self,
        *,
        month: str,
        amount_paise: int | None = None,
        percentage_bps: int | None = None,
    ) -> Budget:
        """Create or replace the savings target for a month.

        Savings targets are budget targets tracked separately from spending;
        they are never treated as expenses.
        """
        validate_month_key(month)
        existing = find_savings_budget_for_month(self._connection, month)
        if existing is not None:
            if existing.id is None:
                raise BudgetNotFoundError("Savings target has no identifier.")
            return self.update_savings_target(
                existing.id,
                month=month,
                amount_paise=amount_paise,
                percentage_bps=percentage_bps,
            )
        target = Budget(
            id=None,
            month=month,
            amount_paise=amount_paise,
            category_id=None,
            kind="savings",
            include_descendants=False,
            percentage_bps=percentage_bps,
        )
        self._ensure_percentage_consistency(target, exclude_budget_id=None)
        with self._connection:
            target_id = insert_budget(self._connection, target)
        return replace(target, id=target_id)

    def update_savings_target(
        self,
        budget_id: int,
        *,
        month: str,
        amount_paise: int | None = None,
        percentage_bps: int | None = None,
    ) -> Budget:
        """Validate and persist changes to an existing savings target."""
        self._validate_budget_id(budget_id)
        existing = self.get_budget(budget_id)
        if existing.kind != "savings":
            raise ValueError("Only savings targets can be edited with this form.")
        validate_month_key(month)
        other = find_savings_budget_for_month(self._connection, month)
        if other is not None and other.id != budget_id:
            raise ValueError(
                "A savings target already exists for this month."
            )
        updated = Budget(
            id=budget_id,
            month=month,
            amount_paise=amount_paise,
            category_id=None,
            kind="savings",
            include_descendants=False,
            percentage_bps=percentage_bps,
        )
        self._ensure_percentage_consistency(
            updated,
            exclude_budget_id=budget_id,
        )
        with self._connection:
            if not update_budget_record(self._connection, updated):
                raise BudgetNotFoundError(f"Budget {budget_id} does not exist.")
        return updated

    def delete_savings_target(self, month: str) -> None:
        """Remove the savings target for a month if one exists."""
        validate_month_key(month)
        target = find_savings_budget_for_month(self._connection, month)
        if target is None or target.id is None:
            raise BudgetNotFoundError(
                f"No savings target is set for {month}."
            )
        with self._connection:
            if not delete_budget_record(self._connection, target.id):
                raise BudgetNotFoundError(
                    f"No savings target is set for {month}."
                )

    def calculate_monthly_income(self, month: str) -> int:
        """Return total income transactions across accounts for a month."""
        validate_month_key(month)
        date_from, date_to = month_date_bounds(month)
        return sum_income_in_period(
            self._connection,
            date_from=date_from,
            date_to=date_to,
        )

    def resolve_budget_limit_paise(
        self,
        budget: Budget,
        *,
        month_income_paise: int | None = None,
    ) -> int:
        """Return the fixed or income-derived limit in integer paise."""
        if budget.amount_paise is not None:
            return budget.amount_paise
        if budget.percentage_bps is None:
            raise ValueError("Budget has neither a fixed amount nor a percentage.")
        income = (
            self.calculate_monthly_income(budget.month)
            if month_income_paise is None
            else month_income_paise
        )
        if (
            not isinstance(income, int)
            or isinstance(income, bool)
            or income < 0
        ):
            raise ValueError("Monthly income must be a non-negative integer in paise.")
        return income * budget.percentage_bps // 10000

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
        return BudgetProgress(
            budget=budget,
            limit_paise=self.resolve_budget_limit_paise(budget),
            spent_paise=self.calculate_budget_spending(budget_id),
        )

    def list_budget_progress(self, month: str) -> list[BudgetProgress]:
        """Return spending budget progress for a month ordered by category."""
        validate_month_key(month)
        budgets = self.list_budgets(month=month, kind="spending")
        month_income = self.calculate_monthly_income(month)
        progress: list[BudgetProgress] = []
        for budget in budgets:
            if budget.id is None:
                continue
            spent = self.calculate_budget_spending(budget.id)
            progress.append(
                BudgetProgress(
                    budget=budget,
                    limit_paise=self.resolve_budget_limit_paise(
                        budget,
                        month_income_paise=month_income,
                    ),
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

    def _ensure_percentage_consistency(
        self,
        budget: Budget,
        *,
        exclude_budget_id: int | None,
    ) -> None:
        if budget.percentage_bps is None:
            return
        allocated = sum_percentage_allocations_for_month(
            self._connection,
            budget.month,
            exclude_budget_id=exclude_budget_id,
        )
        if allocated + budget.percentage_bps > 10000:
            raise ValueError(
                f"Percentage allocations for {budget.month} cannot exceed "
                "100% of monthly income."
            )

    @staticmethod
    def _validate_budget_id(budget_id: int) -> None:
        if (
            not isinstance(budget_id, int)
            or isinstance(budget_id, bool)
            or budget_id <= 0
        ):
            raise ValueError("Budget id must be a positive integer.")
