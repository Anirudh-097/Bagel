"""Derived analytics models for the dashboard."""

from dataclasses import dataclass

from .budget import validate_month_key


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
