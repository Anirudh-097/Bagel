"""Transactions screen with history and record management."""

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from models import Transaction
from screens.base import BaseScreen
from screens.confirm import ConfirmScreen
from screens.transaction_form import TransactionFormScreen
from services.money import format_paise
from services.transaction_service import TransactionNotFoundError, TransactionService

TYPE_LABELS = {
    "income": "Income",
    "expense": "Expense",
    "transfer": "Transfer",
}


class TransactionsScreen(BaseScreen):
    """Display transaction history and provide add, edit and delete actions."""

    SCREEN_ID = "transactions"
    SCREEN_TITLE = "Transactions"

    BINDINGS = [
        Binding("A", "add_transaction", "Add"),
        Binding("E", "edit_transaction", "Edit"),
        Binding("D", "delete_transaction", "Delete"),
    ]

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._transactions: list[Transaction] = []
        self._category_names: dict[int, str] = {}

    def compose_content(self) -> ComposeResult:
        with Vertical(classes="panel transactions-panel"):
            with Horizontal(id="transactions-toolbar"):
                yield Static("Transactions", classes="screen-heading")
                yield Button("+ Add (A)", id="tx-add", compact=True)
                yield Button("Edit (E)", id="tx-edit", compact=True)
                yield Button(
                    "Delete (D)",
                    id="tx-delete",
                    variant="error",
                    compact=True,
                )
            yield Static(
                "No transactions yet. Press A or choose Add to record one.",
                id="transactions-empty",
                classes="empty-state",
            )
            table = DataTable(
                id="transactions-table",
                cursor_type="row",
                zebra_stripes=True,
                show_row_labels=False,
            )
            yield table

    def on_mount(self) -> None:
        self._ensure_columns()
        self._refresh_transactions()
        self.query_one("#transactions-table", DataTable).focus()

    def on_screen_resume(self, event: events.ScreenResume) -> None:
        self._ensure_columns()
        self._refresh_transactions()

    def _ensure_columns(self) -> None:
        table = self.query_one("#transactions-table", DataTable)
        if not table.columns:
            table.add_columns("Date", "Type", "Category", "Amount", "Note")

    def _refresh_transactions(self) -> None:
        service = self._service
        self._transactions = service.list_transactions()
        self._category_names = {
            category.id: category.name
            for category in service.list_categories()
            if category.id is not None
        }

        table = self.query_one("#transactions-table", DataTable)
        table.clear()
        for transaction in self._transactions:
            table.add_row(
                transaction.occurred_on,
                TYPE_LABELS.get(transaction.type, transaction.type.title()),
                self._category_label(transaction),
                self._amount_label(transaction),
                transaction.note,
                key=str(transaction.id),
            )

        empty_state = self.query_one("#transactions-empty", Static)
        empty_state.set_class(bool(self._transactions), "hidden")

    def _category_label(self, transaction: Transaction) -> str:
        if transaction.type == "transfer":
            return "Transfer"
        if transaction.category_id is None:
            return "—"
        return self._category_names.get(transaction.category_id, "Unknown")

    @staticmethod
    def _amount_label(transaction: Transaction) -> str:
        amount = format_paise(transaction.amount_paise)
        if transaction.type == "income":
            return f"+{amount}"
        if transaction.type == "expense":
            return f"-{amount}"
        return amount

    def _selected_transaction(self) -> Transaction | None:
        if not self._transactions:
            return None
        table = self.query_one("#transactions-table", DataTable)
        row_index = table.cursor_row
        if 0 <= row_index < len(self._transactions):
            return self._transactions[row_index]
        return None

    @property
    def _service(self) -> TransactionService:
        return getattr(self.app, "transaction_service")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "tx-add":
            event.stop()
            self.action_add_transaction()
        elif button_id == "tx-edit":
            event.stop()
            self.action_edit_transaction()
        elif button_id == "tx-delete":
            event.stop()
            self.action_delete_transaction()
        else:
            super().on_button_pressed(event)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        event.stop()
        self.action_edit_transaction()

    def action_add_transaction(self) -> None:
        """Open the entry form for a new income or expense."""
        self.app.push_screen(
            TransactionFormScreen(self._service),
            callback=self._after_add,
        )

    def action_edit_transaction(self) -> None:
        """Edit the selected income or expense."""
        transaction = self._selected_transaction()
        if transaction is None:
            self.notify("Select a transaction to edit.", severity="warning")
            return
        if transaction.type not in ("income", "expense"):
            self.notify(
                "Transfers cannot be edited in this form yet.",
                severity="warning",
            )
            return
        self.app.push_screen(
            TransactionFormScreen(self._service, transaction),
            callback=self._after_edit,
        )

    def action_delete_transaction(self) -> None:
        """Ask for confirmation, then delete the selected transaction."""
        transaction = self._selected_transaction()
        if transaction is None:
            self.notify("Select a transaction to delete.", severity="warning")
            return
        message = (
            f"Delete this {transaction.type} of "
            f"{self._amount_label(transaction)} on {transaction.occurred_on}? "
            "This cannot be undone."
        )
        self.app.push_screen(
            ConfirmScreen(
                "Delete transaction",
                message,
                confirm_label="Delete",
            ),
            callback=lambda confirmed: self._after_delete(confirmed, transaction),
        )

    def _after_add(self, transaction: Transaction | None) -> None:
        if transaction is None:
            return
        self._refresh_transactions()
        self.notify("Transaction added.")

    def _after_edit(self, transaction: Transaction | None) -> None:
        if transaction is None:
            return
        self._refresh_transactions()
        self.notify("Transaction updated.")

    def _after_delete(
        self,
        confirmed: bool | None,
        transaction: Transaction,
    ) -> None:
        if not confirmed or transaction.id is None:
            return
        try:
            self._service.delete_transaction(transaction.id)
        except (TransactionNotFoundError, ValueError) as exc:
            self.notify(str(exc), severity="error")
            self._refresh_transactions()
            return
        self._refresh_transactions()
        self.notify("Transaction deleted.")
