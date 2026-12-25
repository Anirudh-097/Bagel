"""Derived analytics models for the dashboard."""

from dataclasses import dataclass
from datetime import date as calendar_date

from .budget import WARNING_THRESHOLD_PERCENT, validate_month_key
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


@dataclass(frozen=True, slots=True)
class SavingsProgress:
    """Progress toward a month's savings target from net cash flow.

    Saved amount is monthly income minus expenses, never reduced by the target
    itself and never negative for progress display. Transfers are excluded.
    """

    month: str
    target_paise: int | None
    saved_paise: int
    net_balance_paise: int

    def __post_init__(self) -> None:
        validate_month_key(self.month)
        if self.target_paise is not None and (
            not isinstance(self.target_paise, int)
            or isinstance(self.target_paise, bool)
            or self.target_paise < 0
        ):
            raise ValueError("target_paise must be a non-negative integer or None.")
        if (
            not isinstance(self.saved_paise, int)
            or isinstance(self.saved_paise, bool)
            or self.saved_paise < 0
        ):
            raise ValueError("saved_paise must be a non-negative integer in paise.")
        if (
            not isinstance(self.net_balance_paise, int)
            or isinstance(self.net_balance_paise, bool)
        ):
            raise ValueError("net_balance_paise must be an integer in paise.")
        if self.saved_paise != max(0, self.net_balance_paise):
            raise ValueError(
                "saved_paise must equal the positive part of net_balance_paise."
            )

    @property
    def has_target(self) -> bool:
        """Return whether a savings target is configured for the month."""
        return self.target_paise is not None

    @property
    def remaining_paise(self) -> int | None:
        """Return target minus saved, or None when no target is set."""
        if self.target_paise is None:
            return None
        return self.target_paise - self.saved_paise

    @property
    def percent(self) -> int:
        """Return the integer percentage of the savings target reached."""
        if self.target_paise is None:
            return 0
        if self.target_paise == 0:
            return 100
        return self.saved_paise * 100 // self.target_paise

    @property
    def is_reached(self) -> bool:
        """Return whether the saved amount meets or exceeds the target."""
        if self.target_paise is None:
            return False
        return self.saved_paise >= self.target_paise

    @property
    def status(self) -> str:
        """Return whether a target is missing, in progress or reached."""
        if self.target_paise is None:
            return "no_target"
        if self.is_reached:
            return "reached"
        return "under"


@dataclass(frozen=True, slots=True)
class WantsProgress:
    """Progress of effective-nature ``want`` spending against wants budgets."""

    month: str
    target_paise: int | None
    spent_paise: int

    def __post_init__(self) -> None:
        validate_month_key(self.month)
        if self.target_paise is not None and (
            not isinstance(self.target_paise, int)
            or isinstance(self.target_paise, bool)
            or self.target_paise < 0
        ):
            raise ValueError("target_paise must be a non-negative integer or None.")
        if (
            not isinstance(self.spent_paise, int)
            or isinstance(self.spent_paise, bool)
            or self.spent_paise < 0
        ):
            raise ValueError("spent_paise must be a non-negative integer in paise.")

    @property
    def has_target(self) -> bool:
        """Return whether at least one wants budget exists for the month."""
        return self.target_paise is not None

    @property
    def remaining_paise(self) -> int | None:
        """Return wants budget minus wants spending, or None without a target."""
        if self.target_paise is None:
            return None
        return self.target_paise - self.spent_paise

    @property
    def is_exceeded(self) -> bool:
        """Return whether wants spending exceeds the wants budget."""
        if self.target_paise is None:
            return False
        return self.spent_paise > self.target_paise

    @property
    def percent(self) -> int:
        """Return the integer percentage of the wants budget spent."""
        if self.target_paise is None:
            return 0
        if self.target_paise == 0:
            return 100 if self.spent_paise > 0 else 0
        return self.spent_paise * 100 // self.target_paise

    @property
    def status(self) -> str:
        """Return the under, warning, reached or exceeded budget status."""
        if self.target_paise is None:
            return "no_target"
        remaining = self.remaining_paise
        if remaining is not None and remaining < 0:
            return "exceeded"
        if remaining == 0:
            return "reached"
        if self.percent >= WARNING_THRESHOLD_PERCENT:
            return "warning"
        return "under"
