"""Categories screen with hierarchy and record management."""

import sqlite3

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from models import Category
from screens.base import BaseScreen
from screens.category_form import CategoryFormScreen
from screens.confirm import ConfirmScreen
from services.category_service import (
    NATURE_LABELS,
    CategoryNotFoundError,
    CategoryService,
)


class CategoriesScreen(BaseScreen):
    """Display the category hierarchy and provide add, edit and delete actions."""

    SCREEN_ID = "categories"
    SCREEN_TITLE = "Categories"

    BINDINGS = [
        Binding("A", "add_category", "Add"),
        Binding("E", "edit_category", "Edit"),
        Binding("D", "delete_category", "Delete"),
    ]

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._categories: list[Category] = []

    def compose_content(self) -> ComposeResult:
        with Vertical(classes="panel categories-panel"):
            with Horizontal(id="categories-toolbar"):
                yield Static("Categories", classes="screen-heading")
                yield Button("+ Add (A)", id="cat-add", compact=True)
                yield Button("Edit (E)", id="cat-edit", compact=True)
                yield Button(
                    "Delete (D)",
                    id="cat-delete",
                    variant="error",
                    compact=True,
                )
            yield Static(
                "No categories yet. Press A or choose Add to create one.",
                id="categories-empty",
                classes="empty-state",
            )
            yield DataTable(
                id="categories-table",
                cursor_type="row",
                zebra_stripes=True,
                show_row_labels=False,
            )

    def on_mount(self) -> None:
        self._ensure_columns()
        self._refresh_categories()
        self.query_one("#categories-table", DataTable).focus()

    def on_screen_resume(self, event: events.ScreenResume) -> None:
        self._ensure_columns()
        self._refresh_categories()

    def _ensure_columns(self) -> None:
        table = self.query_one("#categories-table", DataTable)
        if not table.columns:
            table.add_columns("Category", "Nature", "Parent")

    def _refresh_categories(self) -> bool:
        service = self._service
        try:
            tree = service.list_category_tree()
            names = {
                category.id: category.name
                for category in service.list_categories()
                if category.id is not None
            }
        except (ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            return False

        self._categories = [category for category, _ in tree]
        table = self.query_one("#categories-table", DataTable)
        table.clear()
        for category, depth in tree:
            prefix = f"{'  ' * (depth - 1)}└─ " if depth > 0 else ""
            parent_label = (
                names.get(category.parent_id, "Unknown")
                if category.parent_id is not None
                else "—"
            )
            table.add_row(
                f"{prefix}{category.name}",
                NATURE_LABELS.get(category.nature, category.nature.title()),
                parent_label,
                key=str(category.id),
            )

        empty_state = self.query_one("#categories-empty", Static)
        empty_state.set_class(bool(self._categories), "hidden")
        return True

    def _selected_category(self) -> Category | None:
        if not self._categories:
            return None
        table = self.query_one("#categories-table", DataTable)
        row_index = table.cursor_row
        if 0 <= row_index < len(self._categories):
            return self._categories[row_index]
        return None

    @property
    def _service(self) -> CategoryService:
        return getattr(self.app, "category_service")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "cat-add":
            event.stop()
            self.action_add_category()
        elif button_id == "cat-edit":
            event.stop()
            self.action_edit_category()
        elif button_id == "cat-delete":
            event.stop()
            self.action_delete_category()
        else:
            super().on_button_pressed(event)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        event.stop()
        self.action_edit_category()

    def action_add_category(self) -> None:
        """Open the form for a new category."""
        self.app.push_screen(
            CategoryFormScreen(self._service),
            callback=self._after_add,
        )

    def action_edit_category(self) -> None:
        """Edit the selected category."""
        category = self._selected_category()
        if category is None:
            self.notify("Select a category to edit.", severity="warning")
            return
        self.app.push_screen(
            CategoryFormScreen(self._service, category),
            callback=self._after_edit,
        )

    def action_delete_category(self) -> None:
        """Ask for confirmation, then delete the selected category."""
        category = self._selected_category()
        if category is None:
            self.notify("Select a category to delete.", severity="warning")
            return
        message = (
            f"Delete category '{category.name}'? Categories with child "
            "categories, transactions or budgets cannot be deleted."
        )
        self.app.push_screen(
            ConfirmScreen(
                "Delete category",
                message,
                confirm_label="Delete",
            ),
            callback=lambda confirmed: self._after_delete(confirmed, category),
        )

    def _after_add(self, category: Category | None) -> None:
        if category is None:
            return
        self._refresh_categories()
        self.notify("Category added.")

    def _after_edit(self, category: Category | None) -> None:
        if category is None:
            return
        self._refresh_categories()
        self.notify("Category updated.")

    def _after_delete(
        self,
        confirmed: bool | None,
        category: Category,
    ) -> None:
        if not confirmed or category.id is None:
            return
        try:
            self._service.delete_category(category.id)
        except (CategoryNotFoundError, ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            self._refresh_categories()
            return
        self._refresh_categories()
        self.notify("Category deleted.")
