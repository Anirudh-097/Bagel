"""Modal form for adding and editing monthly budgets."""

import sqlite3

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static

from models import Budget
from services.budget_service import BudgetService
from services.money import format_paise_input, parse_rupees_to_paise


class BudgetFormScreen(ModalScreen[Budget | None]):
    """Collect budget details and persist them through the service."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(
        self,
        service: BudgetService,
        *,
        month: str,
        budget: Budget | None = None,
    ) -> None:
        super().__init__()
        self._service = service
        self._month = month
        self._budget = budget

    def compose(self) -> ComposeResult:
        categories = self._service.list_categories()
        existing = self._budget
        title = "Edit budget" if existing is not None else "Add budget"
        initial_month = existing.month if existing is not None else self._month
        initial_amount = (
            format_paise_input(existing.amount_paise)
            if existing is not None and existing.amount_paise is not None
            else ""
        )
        valid_category_values = {
            str(category.id)
            for category in categories
            if category.id is not None
        }
        initial_category = (
            str(existing.category_id)
            if existing is not None
            and existing.category_id is not None
            and str(existing.category_id) in valid_category_values
            else Select.NULL
        )
        initial_scope = (
            "descendants"
            if existing is not None and existing.include_descendants
            else "exact"
        )

        with Vertical(classes="dialog form-dialog", id="budget-form"):
            yield Static(title, classes="dialog-title")
            with Horizontal(classes="form-row"):
                yield Static("Month", classes="field-label")
                yield Input(
                    value=initial_month,
                    placeholder="YYYY-MM",
                    id="budget-month",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Amount (₹)", classes="field-label")
                yield Input(
                    value=initial_amount,
                    placeholder="0.00",
                    id="budget-amount",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Category", classes="field-label")
                yield Select(
                    [
                        (category.name, str(category.id))
                        for category in categories
                        if category.id is not None
                    ],
                    prompt="Select category",
                    allow_blank=True,
                    value=initial_category,
                    id="budget-category",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Scope", classes="field-label")
                yield Select(
                    [
                        ("Only this category", "exact"),
                        ("Include subcategories", "descendants"),
                    ],
                    allow_blank=False,
                    value=initial_scope,
                    id="budget-scope",
                    compact=True,
                )
            yield Static("", id="budget-error", classes="dialog-error")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancel", id="budget-cancel", compact=True)
                yield Button(
                    "Save",
                    id="budget-save",
                    variant="primary",
                    compact=True,
                )

    def on_mount(self) -> None:
        self.query_one("#budget-amount", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "budget-cancel":
            self.dismiss(None)
        elif event.button.id == "budget-save":
            self._save()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._save()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _save(self) -> None:
        error_display = self.query_one("#budget-error", Static)
        error_display.update("")
        try:
            month = self.query_one("#budget-month", Input).value.strip()
            amount_paise = parse_rupees_to_paise(
                self.query_one("#budget-amount", Input).value
            )
            category_id = self._selected_id("budget-category")
            if category_id is None:
                raise ValueError("Choose a category.")
            scope = self.query_one("#budget-scope", Select).value
            include_descendants = scope == "descendants"
            if scope not in ("exact", "descendants"):
                raise ValueError("Choose a budget scope.")

            if self._budget is None:
                saved = self._service.create_budget(
                    month=month,
                    category_id=category_id,
                    amount_paise=amount_paise,
                    include_descendants=include_descendants,
                )
            else:
                if self._budget.id is None:
                    raise ValueError("Cannot update a budget without an id.")
                saved = self._service.update_budget(
                    self._budget.id,
                    month=month,
                    category_id=category_id,
                    amount_paise=amount_paise,
                    include_descendants=include_descendants,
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
