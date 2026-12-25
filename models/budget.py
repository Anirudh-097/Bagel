"""Monthly budget domain model."""

from dataclasses import dataclass
from datetime import date
import re

BUDGET_KINDS = frozenset({"spending", "savings"})
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
WARNING_THRESHOLD_PERCENT = 80


def validate_month_key(month: object) -> str:
    """Validate and return a calendar month key in YYYY-MM format."""
    if not isinstance(month, str) or not MONTH_PATTERN.fullmatch(month):
        raise ValueError("Budget month must use YYYY-MM format.")
    return month


def month_date_bounds(month: str) -> tuple[str, str]:
    """Return ISO start and exclusive end dates for a calendar month."""
    validated = validate_month_key(month)
    year_text, month_text = validated.split("-")
    year = int(year_text)
    month_number = int(month_text)
    start = date(year, month_number, 1)
    if month_number == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month_number + 1, 1)
    return start.isoformat(), end.isoformat()


def shift_month_key(month: str, offset: int) -> str:
    """Return the month key shifted by a number of calendar months."""
    validated = validate_month_key(month)
    if not isinstance(offset, int) or isinstance(offset, bool):
        raise ValueError("Month offset must be an integer.")
    year_text, month_text = validated.split("-")
    month_index = int(year_text) * 12 + (int(month_text) - 1) + offset
    year, zero_based_month = divmod(month_index, 12)
    if year < 1 or year > 9999:
        raise ValueError("Month shift is out of range.")
    return f"{year:04d}-{zero_based_month + 1:02d}"


@dataclass(frozen=True, slots=True)
class Budget:
    id: int | None
    month: str
    amount_paise: int | None
    category_id: int | None = None
    kind: str = "spending"
    include_descendants: bool = False
    percentage_bps: int | None = None

    def __post_init__(self) -> None:
        if self.id is not None and (
            not isinstance(self.id, int) or isinstance(self.id, bool) or self.id <= 0
        ):
            raise ValueError("Budget id must be a positive integer or None.")
        validate_month_key(self.month)
        has_amount = self.amount_paise is not None
        has_percentage = self.percentage_bps is not None
        if has_amount and has_percentage:
            raise ValueError(
                "Provide either a fixed amount or a percentage allocation, "
                "not both."
            )
        if not has_amount and not has_percentage:
            raise ValueError(
                "Budget must have either a fixed amount or a percentage allocation."
            )
        if has_amount and (
            not isinstance(self.amount_paise, int)
            or isinstance(self.amount_paise, bool)
            or self.amount_paise <= 0
        ):
            raise ValueError("Budget amount must be a positive integer in paise.")
        if has_percentage and (
            not isinstance(self.percentage_bps, int)
            or isinstance(self.percentage_bps, bool)
            or self.percentage_bps <= 0
            or self.percentage_bps > 10000
        ):
            raise ValueError(
                "Budget percentage must be between 0 and 100 percent "
                "expressed in integer basis points."
            )
        if self.kind not in BUDGET_KINDS:
            raise ValueError(
                f"Budget kind must be one of: {', '.join(sorted(BUDGET_KINDS))}."
            )
        if self.category_id is not None and (
            not isinstance(self.category_id, int)
            or isinstance(self.category_id, bool)
            or self.category_id <= 0
        ):
            raise ValueError("Category id must be a positive integer or None.")
        if not isinstance(self.include_descendants, bool):
            raise ValueError("include_descendants must be a boolean.")

        if self.kind == "spending":
            if self.category_id is None:
                raise ValueError("Spending budgets must have a category.")
        else:
            if self.category_id is not None:
                raise ValueError("Savings targets cannot have a category.")
            if self.include_descendants:
                raise ValueError("Savings targets cannot include descendants.")

    @property
    def is_percentage(self) -> bool:
        """Return whether this budget is allocated as a share of income."""
        return self.percentage_bps is not None


@dataclass(frozen=True, slots=True)
class BudgetProgress:
    """Derived spending progress for one monthly spending budget."""

    budget: Budget
    limit_paise: int
    spent_paise: int

    def __post_init__(self) -> None:
        if self.budget.kind != "spending":
            raise ValueError("Budget progress applies only to spending budgets.")
        for field_name, value in (
            ("limit_paise", self.limit_paise),
            ("spent_paise", self.spent_paise),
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
    def remaining_paise(self) -> int:
        """Return limit minus actual spending; negative means exceeded."""
        return self.limit_paise - self.spent_paise

    @property
    def is_exceeded(self) -> bool:
        """Return whether actual spending is over the budget limit."""
        return self.remaining_paise < 0

    @property
    def used_percent(self) -> int:
        """Return the integer percentage of the limit spent."""
        if self.limit_paise == 0:
            return 100 if self.spent_paise > 0 else 0
        return self.spent_paise * 100 // self.limit_paise

    @property
    def status(self) -> str:
        """Return the overspend status for display and warnings."""
        remaining = self.remaining_paise
        if remaining < 0:
            return "exceeded"
        if remaining == 0:
            return "reached"
        if self.used_percent >= WARNING_THRESHOLD_PERCENT:
            return "warning"
        return "under"
