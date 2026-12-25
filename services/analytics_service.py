"""Analytics service layer for Bagel's dashboard."""

import sqlite3
from datetime import date as calendar_date, timedelta

from database.analytics_repository import (
    sum_expenses_by_category_in_period,
    sum_expenses_by_day_in_period,
    sum_income_and_expenses_in_period,
)
from database.category_repository import list_all_categories
from models import (
    Category,
    CategorySpending,
    DailySpending,
    MonthlySummary,
    month_date_bounds,
    validate_month_key,
)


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
