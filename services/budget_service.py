"""Budget service layer for Bagel."""

import sqlite3

from database.budget_repository import (
    fetch_budget,
    fetch_budgets,
)
from models import BUDGET_KINDS, Budget, validate_month_key


class BudgetNotFoundError(LookupError):
    """Raised when a budget identifier does not match a stored record."""


class BudgetService:
    """Read and manage monthly spending budgets and savings targets."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def get_budget(self, budget_id: int) -> Budget:
        """Return one budget or raise when the identifier is missing."""
        self._validate_budget_id(budget_id)
        budget = fetch_budget(self._connection, budget_id)
        if budget is None:
            raise BudgetNotFoundError(f"Budget {budget_id} does not exist.")
        return budget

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

    @staticmethod
    def _validate_budget_id(budget_id: int) -> None:
        if (
            not isinstance(budget_id, int)
            or isinstance(budget_id, bool)
            or budget_id <= 0
        ):
            raise ValueError("Budget id must be a positive integer.")
