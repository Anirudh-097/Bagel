"""Modal form for adding and editing income and expenses."""

from datetime import date
import sqlite3

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static

from models import Transaction
from services.money import format_paise_input, parse_rupees_to_paise
from services.transaction_service import TransactionService


class TransactionFormScreen(ModalScreen[Transaction | None]):
    """Collect transaction details and persist them through the service."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(
        self,
        service: TransactionService,
        transaction: Transaction | None = None,
    ) -> None:
        if transaction is not None and transaction.type not in ("income", "expense"):
            raise ValueError("Transaction form supports only income and expenses.")
        super().__init__()
        self._service = service
        self._transaction = transaction

    def compose(self) -> ComposeResult:
        accounts = self._service.list_accounts()
        categories = self._service.list_categories()
        existing = self._transaction
        title = "Edit transaction" if existing is not None else "Add transaction"

        initial_type = existing.type if existing is not None else "expense"
        initial_amount = (
            format_paise_input(existing.amount_paise) if existing is not None else ""
        )
        initial_date = (
            existing.occurred_on if existing is not None else date.today().isoformat()
        )
        initial_note = existing.note if existing is not None else ""
        initial_account = (
            str(existing.account_id)
            if existing is not None
            else (str(accounts[0].id) if accounts else Select.NULL)
        )
        initial_category = (
            str(existing.category_id)
            if existing is not None and existing.category_id is not None
            else Select.NULL
        )

        with Vertical(classes="dialog form-dialog", id="transaction-form"):
            yield Static(title, classes="dialog-title")
            with Horizontal(classes="form-row"):
                yield Static("Type", classes="field-label")
                yield Select(
                    [("Expense", "expense"), ("Income", "income")],
                    allow_blank=False,
                    value=initial_type,
                    id="tx-type",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Amount (₹)", classes="field-label")
                yield Input(
                    value=initial_amount,
                    placeholder="0.00",
                    id="tx-amount",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Date", classes="field-label")
                yield Input(
                    value=initial_date,
                    placeholder="YYYY-MM-DD",
                    id="tx-date",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Category", classes="field-label")
                yield Select(
                    [
                        (category.name, str(category.id))
                        for category in categories
                    ],
                    prompt="Select category",
                    allow_blank=True,
                    value=initial_category,
                    id="tx-category",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Account", classes="field-label")
                yield Select(
                    [(account.name, str(account.id)) for account in accounts],
                    prompt="Select account",
                    allow_blank=False,
                    value=initial_account,
                    id="tx-account",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Note", classes="field-label")
                yield Input(
                    value=initial_note,
                    placeholder="Optional note",
                    id="tx-note",
                    compact=True,
                )
            yield Static("", id="tx-error", classes="dialog-error")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancel", id="tx-cancel", compact=True)
                yield Button(
                    "Save",
                    id="tx-save",
                    variant="primary",
                    compact=True,
                )

    def on_mount(self) -> None:
        self.query_one("#tx-amount", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "tx-cancel":
            self.dismiss(None)
        elif event.button.id == "tx-save":
            self._save()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._save()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _save(self) -> None:
        error_display = self.query_one("#tx-error", Static)
        error_display.update("")
        try:
            transaction_type = self.query_one("#tx-type", Select).value
            if transaction_type not in ("expense", "income"):
                raise ValueError("Choose a transaction type.")

            amount_paise = parse_rupees_to_paise(
                self.query_one("#tx-amount", Input).value
            )
            occurred_on = self.query_one("#tx-date", Input).value.strip()
            note = self.query_one("#tx-note", Input).value.strip()

            account_id = self._selected_id("tx-account")
            if account_id is None:
                raise ValueError("Choose an account.")

            category_id = self._selected_id("tx-category")
            if transaction_type == "expense" and category_id is None:
                raise ValueError("Expenses must have a category.")

            if self._transaction is None:
                saved = self._service.create_transaction(
                    account_id=account_id,
                    type=transaction_type,
                    amount_paise=amount_paise,
                    occurred_on=occurred_on,
                    category_id=category_id,
                    note=note,
                )
            else:
                if self._transaction.id is None:
                    raise ValueError("Cannot update a transaction without an id.")
                saved = self._service.update_transaction(
                    self._transaction.id,
                    account_id=account_id,
                    type=transaction_type,
                    amount_paise=amount_paise,
                    occurred_on=occurred_on,
                    category_id=category_id,
                    note=note,
                )
        except (ValueError, LookupError, sqlite3.Error) as exc:
            error_display.update(str(exc))
            return

        self.dismiss(saved)

    def _selected_id(self, select_id: str) -> int | None:
        value = self.query_one(f"#{select_id}", Select).value
        if isinstance(value, str) and value:
            return int(value)
        return None
