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
from services.percentage import format_percentage_bps
from widgets.budget_progress import progress_bar_label, status_label


class BudgetsScreen(BaseScreen):
    """Display monthly spending budgets and provide add, edit and delete actions."""

    SCREEN_ID = "budgets"
    SCREEN_TITLE = "Budgets"

    BINDINGS = [
        Binding("A", "add_budget", "Add"),
        Binding("E", "edit_budget", "Edit"),
        Binding("D", "delete_budget", "Delete"),
        Binding("S", "savings_target", "Savings"),
        Binding("X", "clear_savings_target", "Clear savings"),
        Binding("p", "previous_month", "Prev month"),
        Binding("n", "next_month", "Next month"),
    ]

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._month = date.today().strftime("%Y-%m")
        self._progress: list[BudgetProgress] = []
        self._savings_target: Budget | None = None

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
                yield Button("Savings (S)", id="budget-savings", compact=True)
                yield Button(
                    "Delete (D)",
                    id="budget-delete",
                    variant="error",
                    compact=True,
                )
            yield Static(
                "",
                id="budget-income-basis",
                classes="panel-hint",
            )
            with Horizontal(id="savings-bar"):
                yield Static(
                    "",
                    id="savings-summary",
                    classes="savings-summary",
                )
                yield Button(
                    "Clear target (X)",
                    id="budget-savings-clear",
                    classes="hidden",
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
            savings_target = service.get_savings_target(self._month)
            month_income = service.calculate_monthly_income(self._month)
            category_names = {
                category.id: category.name
                for category in service.list_categories()
                if category.id is not None
            }
        except (ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            return False

        self._progress = progress_items
        self._savings_target = savings_target
        self.query_one("#budget-income-basis", Static).update(
            f"Income basis for {self._month}: {format_paise(month_income)} "
            "(income transactions only; transfers excluded)."
        )
        savings_summary = self.query_one("#savings-summary", Static)
        savings_clear = self.query_one("#budget-savings-clear", Button)
        if savings_target is not None:
            if savings_target.amount_paise is not None:
                target_label = format_paise(savings_target.amount_paise)
            else:
                resolved = service.resolve_budget_limit_paise(
                    savings_target,
                    month_income_paise=month_income,
                )
                target_label = (
                    f"{format_paise(resolved)} "
                    f"({format_percentage_bps(savings_target.percentage_bps or 0)} "
                    "of income)"
                )
            savings_summary.update(
                f"Savings target: {target_label} — "
                "tracked separately and not counted as spending."
            )
            savings_clear.set_class(False, "hidden")
        else:
            savings_summary.update(
                f"No savings target set for {self._month}. "
                "Press S or choose Savings to set one."
            )
            savings_clear.set_class(True, "hidden")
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
            limit_label = format_paise(item.limit_paise)
            if budget.percentage_bps is not None:
                limit_label = (
                    f"{limit_label} "
                    f"({format_percentage_bps(budget.percentage_bps)})"
                )
            remaining = item.remaining_paise
            remaining_label = format_paise(remaining)
            table.add_row(
                category_name,
                limit_label,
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
        elif button_id == "budget-savings":
            event.stop()
            self.action_savings_target()
        elif button_id == "budget-savings-clear":
            event.stop()
            self.action_clear_savings_target()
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

    def action_savings_target(self) -> None:
        """Open the form to set or edit this month's savings target."""
        self.app.push_screen(
            BudgetFormScreen(
                self._service,
                month=self._month,
                budget=self._savings_target,
                initial_kind="savings",
            ),
            callback=self._after_savings_save,
        )

    def action_clear_savings_target(self) -> None:
        """Ask for confirmation, then remove this month's savings target."""
        if self._savings_target is None:
            self.notify(
                "No savings target is set for this month.",
                severity="warning",
            )
            return
        message = (
            f"Delete the savings target for {self._month}? "
            "Transactions and spending budgets are not changed."
        )
        self.app.push_screen(
            ConfirmScreen(
                "Delete savings target",
                message,
                confirm_label="Delete",
            ),
            callback=self._after_clear_savings,
        )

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
        if budget.kind == "savings":
            self.notify("Savings target saved.")
        else:
            self.notify("Budget added.")

    def _after_edit(self, budget: Budget | None) -> None:
        if budget is None:
            return
        if budget.month != self._month:
            self._month = budget.month
            self._update_month_label()
        self._refresh_budgets()
        if budget.kind == "savings":
            self.notify("Savings target updated.")
        else:
            self.notify("Budget updated.")

    def _after_savings_save(self, budget: Budget | None) -> None:
        if budget is None:
            return
        if budget.month != self._month:
            self._month = budget.month
            self._update_month_label()
        self._refresh_budgets()
        self.notify("Savings target saved.")

    def _after_clear_savings(self, confirmed: bool | None) -> None:
        if not confirmed:
            return
        try:
            self._service.delete_savings_target(self._month)
        except (BudgetNotFoundError, ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            self._refresh_budgets()
            return
        self._refresh_budgets()
        self.notify("Savings target removed.")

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
