"""Monthly budget domain model."""

from dataclasses import dataclass
from datetime import date
import re

BUDGET_KINDS = frozenset({"spending", "savings"})
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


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


@dataclass(frozen=True, slots=True)
class Budget:
    id: int | None
    month: str
    amount_paise: int
    category_id: int | None = None
    kind: str = "spending"
    include_descendants: bool = False

    def __post_init__(self) -> None:
        if self.id is not None and (
            not isinstance(self.id, int) or isinstance(self.id, bool) or self.id <= 0
        ):
            raise ValueError("Budget id must be a positive integer or None.")
        validate_month_key(self.month)
        if (
            not isinstance(self.amount_paise, int)
            or isinstance(self.amount_paise, bool)
            or self.amount_paise <= 0
        ):
            raise ValueError("Budget amount must be a positive integer in paise.")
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
