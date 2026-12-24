"""Transaction service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.transaction_repository import insert_transaction
from models import Transaction


class TransactionService:
    """Create and manage transaction records."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_transaction(
        self,
        *,
        account_id: int,
        type: str,
        amount_paise: int,
        occurred_on: str,
        category_id: int | None = None,
        transfer_account_id: int | None = None,
        nature_override: str | None = None,
        note: str = "",
    ) -> Transaction:
        """Validate and persist a new transaction."""
        transaction = Transaction(
            id=None,
            account_id=account_id,
            type=type,
            amount_paise=amount_paise,
            occurred_on=occurred_on,
            category_id=category_id,
            transfer_account_id=transfer_account_id,
            nature_override=nature_override,
            note=note,
        )
        with self._connection:
            transaction_id = insert_transaction(self._connection, transaction)
        return replace(transaction, id=transaction_id)
