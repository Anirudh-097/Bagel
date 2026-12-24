"""Transaction service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.account_repository import account_exists
from database.category_repository import category_exists
from database.transaction_repository import fetch_transactions, insert_transaction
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
        self._validate_references(transaction)
        with self._connection:
            transaction_id = insert_transaction(self._connection, transaction)
        return replace(transaction, id=transaction_id)

    def list_transactions(self) -> list[Transaction]:
        """Return all transactions ordered by date, newest first."""
        return fetch_transactions(self._connection)

    def _validate_references(self, transaction: Transaction) -> None:
        """Ensure the account and category references exist before writing."""
        if not account_exists(self._connection, transaction.account_id):
            raise ValueError("Account does not exist.")
        if transaction.category_id is not None and not category_exists(
            self._connection,
            transaction.category_id,
        ):
            raise ValueError("Category does not exist.")
        if transaction.transfer_account_id is not None and not account_exists(
            self._connection,
            transaction.transfer_account_id,
        ):
            raise ValueError("Destination account does not exist.")
