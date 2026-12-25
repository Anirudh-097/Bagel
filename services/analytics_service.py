"""Analytics service layer for Bagel's dashboard."""

import sqlite3

from database.analytics_repository import sum_income_and_expenses_in_period
from models import MonthlySummary, month_date_bounds, validate_month_key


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
