"""Transaction domain model."""

from dataclasses import dataclass
from datetime import date

from .category import NATURES

TRANSACTION_TYPES = frozenset({"income", "expense", "transfer"})


@dataclass(frozen=True, slots=True)
class Transaction:
    id: int | None
    account_id: int
    type: str
    amount_paise: int
    occurred_on: str
    category_id: int | None = None
    transfer_account_id: int | None = None
    nature_override: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        if self.id is not None and (
            not isinstance(self.id, int) or isinstance(self.id, bool) or self.id <= 0
        ):
            raise ValueError("Transaction id must be a positive integer or None.")
        if (
            not isinstance(self.account_id, int)
            or isinstance(self.account_id, bool)
            or self.account_id <= 0
        ):
            raise ValueError("Account id must be a positive integer.")
        if self.type not in TRANSACTION_TYPES:
            raise ValueError(
                "Transaction type must be one of: "
                f"{', '.join(sorted(TRANSACTION_TYPES))}."
            )
        if (
            not isinstance(self.amount_paise, int)
            or isinstance(self.amount_paise, bool)
            or self.amount_paise <= 0
        ):
            raise ValueError("Transaction amount must be a positive integer in paise.")
        self._validate_occurred_on()
        self._validate_optional_ids()
        if self.nature_override is not None and self.nature_override not in NATURES:
            raise ValueError(
                "Nature override must be None or one of: "
                f"{', '.join(sorted(NATURES))}."
            )
        if not isinstance(self.note, str):
            raise ValueError("Transaction note must be a string.")
        self._validate_type_specific_rules()

    def _validate_occurred_on(self) -> None:
        try:
            parsed = date.fromisoformat(self.occurred_on)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Transaction date must be a valid ISO date in YYYY-MM-DD format."
            ) from exc
        if parsed.isoformat() != self.occurred_on:
            raise ValueError(
                "Transaction date must be a valid ISO date in YYYY-MM-DD format."
            )

    def _validate_optional_ids(self) -> None:
        for field_name, value in (
            ("category_id", self.category_id),
            ("transfer_account_id", self.transfer_account_id),
        ):
            if value is not None and (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value <= 0
            ):
                raise ValueError(f"{field_name} must be a positive integer or None.")

    def _validate_type_specific_rules(self) -> None:
        if self.type == "expense":
            if self.category_id is None:
                raise ValueError("Expenses must have a category.")
            if self.transfer_account_id is not None:
                raise ValueError("Expenses cannot have a transfer account.")
            return

        if self.type == "income":
            if self.transfer_account_id is not None:
                raise ValueError("Income cannot have a transfer account.")
            return

        if self.transfer_account_id is None:
            raise ValueError("Transfers must have a destination account.")
        if self.transfer_account_id == self.account_id:
            raise ValueError("Transfer source and destination accounts must differ.")
        if self.category_id is not None:
            raise ValueError("Transfers cannot have a category.")
        if self.nature_override is not None:
            raise ValueError("Transfers cannot have a nature override.")
