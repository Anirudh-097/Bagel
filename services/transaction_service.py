"""Transaction service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.account_repository import account_exists, list_accounts
from database.category_repository import category_exists, list_categories
from database.transaction_repository import (
    delete_transaction as delete_transaction_record,
    fetch_transaction,
    fetch_transactions,
    insert_transaction,
    update_transaction as update_transaction_record,
)
from models import Account, Category, Transaction


class TransactionNotFoundError(LookupError):
    """Raised when a transaction identifier does not match a stored record."""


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

    def list_accounts(self) -> list[Account]:
        """Return active accounts available for transaction entry."""
        return list_accounts(self._connection)

    def list_categories(self) -> list[Category]:
        """Return active categories available for transaction entry."""
        return list_categories(self._connection)

    def get_transaction(self, transaction_id: int) -> Transaction:
        """Return one transaction or raise when the identifier is missing."""
        self._validate_transaction_id(transaction_id)
        transaction = fetch_transaction(self._connection, transaction_id)
        if transaction is None:
            raise TransactionNotFoundError(
                f"Transaction {transaction_id} does not exist."
            )
        return transaction

    def update_transaction(
        self,
        transaction_id: int,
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
        """Validate and persist changes to an existing transaction."""
        self._validate_transaction_id(transaction_id)
        if fetch_transaction(self._connection, transaction_id) is None:
            raise TransactionNotFoundError(
                f"Transaction {transaction_id} does not exist."
            )
        transaction = Transaction(
            id=transaction_id,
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
            if not update_transaction_record(self._connection, transaction):
                raise TransactionNotFoundError(
                    f"Transaction {transaction_id} does not exist."
                )
        return transaction

    def delete_transaction(self, transaction_id: int) -> None:
        """Delete an existing transaction or raise when the identifier is missing."""
        self._validate_transaction_id(transaction_id)
        with self._connection:
            if not delete_transaction_record(self._connection, transaction_id):
                raise TransactionNotFoundError(
                    f"Transaction {transaction_id} does not exist."
                )

    @staticmethod
    def _validate_transaction_id(transaction_id: int) -> None:
        if (
            not isinstance(transaction_id, int)
            or isinstance(transaction_id, bool)
            or transaction_id <= 0
        ):
            raise ValueError("Transaction id must be a positive integer.")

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
