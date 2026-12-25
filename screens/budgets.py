"""Budgets screen with monthly progress and record management."""

from datetime import date
import sqlite3

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from models import Budget, BudgetProgress, shift_month_key
from screens.base import BaseScreen
from screens.budget_form import BudgetFormScreen
from screens.confirm import ConfirmScreen
from services.budget_service import BudgetNotFoundError, BudgetService
from services.money import format_paise
from widgets.budget_progress import progress_bar_label, status_label


class BudgetsScreen(BaseScreen):
    """Display monthly spending budgets and provide add, edit and delete actions."""

    SCREEN_ID = "budgets"
    SCREEN_TITLE = "Budgets"

    BINDINGS = [
        Binding("A", "add_budget", "Add"),
        Binding("E", "edit_budget", "Edit"),
        Binding("D", "delete_budget", "Delete"),
        Binding("p", "previous_month", "Prev month"),
        Binding("n", "next_month", "Next month"),
    ]

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._month = date.today().strftime("%Y-%m")
        self._progress: list[BudgetProgress] = []

    def compose_content(self) -> ComposeResult:
        with Vertical(classes="panel budgets-panel"):
            with Horizontal(id="budgets-toolbar"):
                yield Static(
                    f"Budgets — {self._month}",
                    id="budget-month-label",
                    classes="screen-heading",
                )
                yield Button("‹ Prev (P)", id="budget-prev-month", compact=True)
                yield Button("Next (N) ›", id="budget-next-month", compact=True)
                yield Button("+ Add (A)", id="budget-add", compact=True)
                yield Button("Edit (E)", id="budget-edit", compact=True)
                yield Button(
                    "Delete (D)",
                    id="budget-delete",
                    variant="error",
                    compact=True,
                )
            yield Static(
                "No budgets for this month. Press A or choose Add to create one.",
                id="budgets-empty",
                classes="empty-state",
            )
            yield DataTable(
                id="budgets-table",
                cursor_type="row",
                zebra_stripes=True,
                show_row_labels=False,
            )

    def on_mount(self) -> None:
        self._ensure_columns()
        self._update_month_label()
        self._refresh_budgets()
        self.query_one("#budgets-table", DataTable).focus()

    def on_screen_resume(self, event: events.ScreenResume) -> None:
        self._ensure_columns()
        self._update_month_label()
        self._refresh_budgets()

    def _ensure_columns(self) -> None:
        table = self.query_one("#budgets-table", DataTable)
        if not table.columns:
            table.add_columns(
                "Category",
                "Limit",
                "Spent",
                "Remaining",
                "Progress",
                "Status",
            )

    def _update_month_label(self) -> None:
        self.query_one("#budget-month-label", Static).update(
            f"Budgets — {self._month}"
        )

    def _refresh_budgets(self) -> bool:
        service = self._service
        try:
            progress_items = service.list_budget_progress(self._month)
            category_names = {
                category.id: category.name
                for category in service.list_categories()
                if category.id is not None
            }
        except (ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            return False

        self._progress = progress_items
        table = self.query_one("#budgets-table", DataTable)
        table.clear()
        for item in progress_items:
            budget = item.budget
            category_name = category_names.get(
                budget.category_id,
                "Unknown",
            )
            if budget.include_descendants:
                category_name = f"{category_name} (+ subcategories)"
            remaining = item.remaining_paise
            remaining_label = format_paise(remaining)
            table.add_row(
                category_name,
                format_paise(item.limit_paise),
                format_paise(item.spent_paise),
                remaining_label,
                progress_bar_label(item),
                status_label(item.status),
                key=str(budget.id),
            )

        empty_state = self.query_one("#budgets-empty", Static)
        empty_state.update(
            f"No budgets for {self._month}. Press A or choose Add to create one."
        )
        empty_state.set_class(bool(self._progress), "hidden")
        return True

    def _selected_progress(self) -> BudgetProgress | None:
        if not self._progress:
            return None
        table = self.query_one("#budgets-table", DataTable)
        row_index = table.cursor_row
        if 0 <= row_index < len(self._progress):
            return self._progress[row_index]
        return None

    @property
    def _service(self) -> BudgetService:
        return getattr(self.app, "budget_service")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "budget-add":
            event.stop()
            self.action_add_budget()
        elif button_id == "budget-edit":
            event.stop()
            self.action_edit_budget()
        elif button_id == "budget-delete":
            event.stop()
            self.action_delete_budget()
        elif button_id == "budget-prev-month":
            event.stop()
            self.action_previous_month()
        elif button_id == "budget-next-month":
            event.stop()
            self.action_next_month()
        else:
            super().on_button_pressed(event)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        event.stop()
        self.action_edit_budget()

    def action_previous_month(self) -> None:
        """Show the previous calendar month's budgets."""
        self._month = shift_month_key(self._month, -1)
        self._update_month_label()
        self._refresh_budgets()

    def action_next_month(self) -> None:
        """Show the next calendar month's budgets."""
        self._month = shift_month_key(self._month, 1)
        self._update_month_label()
        self._refresh_budgets()

    def action_add_budget(self) -> None:
        """Open the form for a new monthly spending budget."""
        self.app.push_screen(
            BudgetFormScreen(self._service, month=self._month),
            callback=self._after_add,
        )

    def action_edit_budget(self) -> None:
        """Edit the selected budget."""
        progress = self._selected_progress()
        if progress is None:
            self.notify("Select a budget to edit.", severity="warning")
            return
        self.app.push_screen(
            BudgetFormScreen(
                self._service,
                month=self._month,
                budget=progress.budget,
            ),
            callback=self._after_edit,
        )

    def action_delete_budget(self) -> None:
        """Ask for confirmation, then delete the selected budget."""
        progress = self._selected_progress()
        if progress is None:
            self.notify("Select a budget to delete.", severity="warning")
            return
        message = (
            f"Delete the budget for {progress.budget.month}? "
            "Recorded transactions are not changed."
        )
        self.app.push_screen(
            ConfirmScreen(
                "Delete budget",
                message,
                confirm_label="Delete",
            ),
            callback=lambda confirmed: self._after_delete(
                confirmed,
                progress.budget,
            ),
        )

    def _after_add(self, budget: Budget | None) -> None:
        if budget is None:
            return
        if budget.month != self._month:
            self._month = budget.month
            self._update_month_label()
        self._refresh_budgets()
        self.notify("Budget added.")

    def _after_edit(self, budget: Budget | None) -> None:
        if budget is None:
            return
        if budget.month != self._month:
            self._month = budget.month
            self._update_month_label()
        self._refresh_budgets()
        self.notify("Budget updated.")

    def _after_delete(
        self,
        confirmed: bool | None,
        budget: Budget,
    ) -> None:
        if not confirmed or budget.id is None:
            return
        try:
            self._service.delete_budget(budget.id)
        except (BudgetNotFoundError, ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            self._refresh_budgets()
            return
        self._refresh_budgets()
        self.notify("Budget deleted.")
