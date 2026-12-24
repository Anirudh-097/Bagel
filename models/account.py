"""Account domain model."""

from dataclasses import dataclass

ACCOUNT_KINDS = frozenset({"cash", "bank", "credit", "wallet", "other"})


@dataclass(frozen=True, slots=True)
class Account:
    id: int | None
    name: str
    kind: str = "cash"
    opening_balance_paise: int = 0
    is_archived: bool = False

    def __post_init__(self) -> None:
        if self.id is not None and (
            not isinstance(self.id, int) or isinstance(self.id, bool) or self.id <= 0
        ):
            raise ValueError("Account id must be a positive integer or None.")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Account name must not be empty.")
        if self.kind not in ACCOUNT_KINDS:
            raise ValueError(
                f"Account kind must be one of: {', '.join(sorted(ACCOUNT_KINDS))}."
            )
        if not isinstance(self.opening_balance_paise, int) or isinstance(
            self.opening_balance_paise, bool
        ):
            raise ValueError("Opening balance must be an integer number of paise.")
        if not isinstance(self.is_archived, bool):
            raise ValueError("is_archived must be a boolean.")
