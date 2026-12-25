"""Analytics service layer for Bagel's dashboard."""

import sqlite3
from datetime import date as calendar_date, timedelta

from database.analytics_repository import (
    sum_expenses_by_category_in_period,
    sum_expenses_by_day_in_period,
    sum_expenses_by_effective_nature_in_period,
    sum_income_and_expenses_in_period,
)
from database.category_repository import list_all_categories
from models import (
    Category,
    CategorySpending,
    DailySpending,
    MonthlySummary,
    SavingsProgress,
    WantsProgress,
    month_date_bounds,
    validate_month_key,
)
from services.budget_service import BudgetService


class AnalyticsService:
    """Calculate dashboard summaries and spending series from transactions."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def calculate_monthly_summary(self, month: str) -> MonthlySummary:
        """Return income, expense and net balance totals for a month.

        Transfers are never counted as income or expenses. Expenses include
        every expense category, and income includes every account.
        """
        validated = validate_month_key(month)
        date_from, date_to = month_date_bounds(validated)
        income_paise, expense_paise = sum_income_and_expenses_in_period(
            self._connection,
            date_from=date_from,
            date_to=date_to,
        )
        return MonthlySummary(
            month=validated,
            income_paise=income_paise,
            expense_paise=expense_paise,
        )

    def aggregate_spending_by_category(
        self,
        month: str,
    ) -> list[CategorySpending]:
        """Return positive category expense totals for a month, largest first."""
        validated = validate_month_key(month)
        date_from, date_to = month_date_bounds(validated)
        totals = sum_expenses_by_category_in_period(
            self._connection,
            date_from=date_from,
            date_to=date_to,
        )
        categories = list_all_categories(self._connection)
        categories_by_id = {
            category.id: category
            for category in categories
            if category.id is not None
        }
        paths = _build_category_paths(categories, categories_by_id)
        results: list[CategorySpending] = []
        for category_id, spent_paise in totals:
            category = categories_by_id.get(category_id)
            if category is None:
                continue
            results.append(
                CategorySpending(
                    category=category,
                    spent_paise=spent_paise,
                    path=paths.get(category_id, category.name),
                )
            )
        return sorted(
            results,
            key=lambda item: (
                -item.spent_paise,
                item.path.casefold(),
                item.category_id,
            ),
        )

    def build_daily_spending_series(
        self,
        month: str,
    ) -> list[DailySpending]:
        """Return one spending entry for every day of the calendar month."""
        validated = validate_month_key(month)
        date_from, date_to = month_date_bounds(validated)
        totals = sum_expenses_by_day_in_period(
            self._connection,
            date_from=date_from,
            date_to=date_to,
        )
        current = calendar_date.fromisoformat(date_from)
        end_exclusive = calendar_date.fromisoformat(date_to)
        series: list[DailySpending] = []
        while current < end_exclusive:
            day = current.isoformat()
            series.append(
                DailySpending(
                    date=day,
                    spent_paise=totals.get(day, 0),
                )
            )
            current += timedelta(days=1)
        return series

    def category_paths(self) -> dict[int, str]:
        """Return parent/child display paths for all stored categories."""
        categories = list_all_categories(self._connection)
        categories_by_id = {
            category.id: category
            for category in categories
            if category.id is not None
        }
        return _build_category_paths(categories, categories_by_id)

    def calculate_savings_progress(self, month: str) -> SavingsProgress:
        """Return savings target progress based on monthly net cash flow.

        Savings targets are never subtracted as expenses. Transfers are
        excluded, and a negative net balance reports zero saved for progress.
        """
        validated = validate_month_key(month)
        summary = self.calculate_monthly_summary(validated)
        budget_service = BudgetService(self._connection)
        target = budget_service.get_savings_target(validated)
        target_paise = (
            None
            if target is None
            else budget_service.resolve_budget_limit_paise(
                target,
                month_income_paise=summary.income_paise,
            )
        )
        net_balance = summary.balance_paise
        return SavingsProgress(
            month=validated,
            target_paise=target_paise,
            saved_paise=max(0, net_balance),
            net_balance_paise=net_balance,
        )

    def calculate_wants_progress(self, month: str) -> WantsProgress:
        """Return wants spending progress against wants-category budgets.

        Wants spending uses each transaction's nature override when present,
        otherwise its category's nature. Wants budget limits include spending
        budgets on ``want`` categories, skipping a descendant budget when an
        ancestor wants budget already includes descendants so spending is not
        double-counted.
        """
        validated = validate_month_key(month)
        date_from, date_to = month_date_bounds(validated)
        spent_paise = sum_expenses_by_effective_nature_in_period(
            self._connection,
            date_from=date_from,
            date_to=date_to,
            nature="want",
        )
        categories = list_all_categories(self._connection)
        categories_by_id = {
            category.id: category
            for category in categories
            if category.id is not None
        }
        budget_service = BudgetService(self._connection)
        month_income = budget_service.calculate_monthly_income(validated)
        want_budgets: dict[int, int] = {}
        include_descendants: dict[int, bool] = {}
        for budget in budget_service.list_budgets(
            month=validated,
            kind="spending",
        ):
            if budget.category_id is None or budget.category_id not in categories_by_id:
                continue
            category = categories_by_id[budget.category_id]
            if category.nature != "want":
                continue
            want_budgets[budget.category_id] = (
                budget_service.resolve_budget_limit_paise(
                    budget,
                    month_income_paise=month_income,
                )
            )
            include_descendants[budget.category_id] = budget.include_descendants

        want_limit_paise = 0
        has_want_budget = False
        for category_id, limit_paise in want_budgets.items():
            if _is_covered_by_ancestor_budget(
                category_id,
                categories_by_id,
                want_budgets,
                include_descendants,
            ):
                continue
            has_want_budget = True
            want_limit_paise += limit_paise
        return WantsProgress(
            month=validated,
            target_paise=want_limit_paise if has_want_budget else None,
            spent_paise=spent_paise,
        )


def _is_covered_by_ancestor_budget(
    category_id: int,
    categories_by_id: dict[int, Category],
    want_budgets: dict[int, int],
    include_descendants: dict[int, bool],
) -> bool:
    """Return whether an ancestor wants budget already includes this category."""
    category = categories_by_id.get(category_id)
    parent_id = category.parent_id if category is not None else None
    seen: set[int] = set()
    while parent_id is not None and parent_id not in seen:
        seen.add(parent_id)
        if parent_id in want_budgets and include_descendants.get(parent_id, False):
            return True
        parent = categories_by_id.get(parent_id)
        parent_id = parent.parent_id if parent is not None else None
    return False


def _build_category_paths(
    categories: list[Category],
    categories_by_id: dict[int, Category],
) -> dict[int, str]:
    """Build human-readable parent/child paths for all stored categories."""
    paths: dict[int, str] = {}
    for category in categories:
        if category.id is None:
            continue
        names: list[str] = []
        seen: set[int] = set()
        current: Category | None = category
        while current is not None and current.id is not None:
            if current.id in seen:
                break
            seen.add(current.id)
            names.append(current.name)
            current = (
                categories_by_id.get(current.parent_id)
                if current.parent_id is not None
                else None
            )
        paths[category.id] = " / ".join(reversed(names))
    return paths
