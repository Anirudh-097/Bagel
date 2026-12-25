"""Derived analytics models for the dashboard."""

from dataclasses import dataclass
from datetime import date as calendar_date

from .budget import validate_month_key
from .category import Category


@dataclass(frozen=True, slots=True)
class MonthlySummary:
    """Income, expense and net balance totals for a calendar month.

    Transfers are excluded from both income and expenses. The balance is the
    month's net cash flow (income minus expenses), not an account balance.
    """

    month: str
    income_paise: int
    expense_paise: int

    def __post_init__(self) -> None:
        validate_month_key(self.month)
        for field_name, value in (
            ("income_paise", self.income_paise),
            ("expense_paise", self.expense_paise),
        ):
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value < 0
            ):
                raise ValueError(
                    f"{field_name} must be a non-negative integer in paise."
                )

    @property
    def balance_paise(self) -> int:
        """Return monthly income minus monthly expenses."""
        return self.income_paise - self.expense_paise


@dataclass(frozen=True, slots=True)
class CategorySpending:
    """Total expense spending recorded against one category in a month."""

    category: Category
    spent_paise: int
    path: str

    def __post_init__(self) -> None:
        if self.category.id is None:
            raise ValueError("Category spending requires a stored category.")
        if (
            not isinstance(self.spent_paise, int)
            or isinstance(self.spent_paise, bool)
            or self.spent_paise < 0
        ):
            raise ValueError("spent_paise must be a non-negative integer in paise.")
        if not isinstance(self.path, str) or not self.path.strip():
            raise ValueError("Category spending path must not be empty.")

    @property
    def category_id(self) -> int:
        """Return the stored category identifier."""
        if self.category.id is None:
            raise ValueError("Category spending requires a stored category.")
        return self.category.id

    @property
    def category_name(self) -> str:
        """Return the category's own name."""
        return self.category.name

    @property
    def nature(self) -> str:
        """Return the category's default nature."""
        return self.category.nature

    def share_percent_of(self, total_paise: int) -> int:
        """Return this category's integer share of total monthly expenses."""
        if (
            not isinstance(total_paise, int)
            or isinstance(total_paise, bool)
            or total_paise < 0
        ):
            raise ValueError("Total must be a non-negative integer in paise.")
        if total_paise == 0:
            return 0
        return self.spent_paise * 100 // total_paise


@dataclass(frozen=True, slots=True)
class DailySpending:
    """Expense spending for one calendar day, including zero-spend days."""

    date: str
    spent_paise: int

    def __post_init__(self) -> None:
        try:
            parsed = calendar_date.fromisoformat(self.date)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Daily spending date must be a valid ISO date in YYYY-MM-DD format."
            ) from exc
        if parsed.isoformat() != self.date:
            raise ValueError(
                "Daily spending date must be a valid ISO date in YYYY-MM-DD format."
            )
        if (
            not isinstance(self.spent_paise, int)
            or isinstance(self.spent_paise, bool)
            or self.spent_paise < 0
        ):
            raise ValueError("spent_paise must be a non-negative integer in paise.")
