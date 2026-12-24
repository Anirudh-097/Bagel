"""Modal form for adding and editing categories."""

import sqlite3

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static

from models import Category
from services.category_service import NATURE_LABELS, CategoryService


class CategoryFormScreen(ModalScreen[Category | None]):
    """Collect category details and persist them through the service."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(
        self,
        service: CategoryService,
        category: Category | None = None,
    ) -> None:
        super().__init__()
        self._service = service
        self._category = category

    def compose(self) -> ComposeResult:
        existing = self._category
        title = "Edit category" if existing is not None else "Add category"
        initial_name = existing.name if existing is not None else ""
        initial_nature = existing.nature if existing is not None else "need"
        parent_options = self._parent_options()
        valid_parent_values = {value for _, value in parent_options}
        initial_parent = (
            str(existing.parent_id)
            if existing is not None
            and existing.parent_id is not None
            and str(existing.parent_id) in valid_parent_values
            else Select.NULL
        )

        with Vertical(classes="dialog form-dialog", id="category-form"):
            yield Static(title, classes="dialog-title")
            with Horizontal(classes="form-row"):
                yield Static("Name", classes="field-label")
                yield Input(
                    value=initial_name,
                    placeholder="Category name",
                    id="cat-name",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Nature", classes="field-label")
                yield Select(
                    [
                        (NATURE_LABELS[nature], nature)
                        for nature in ("must", "need", "want")
                    ],
                    allow_blank=False,
                    value=initial_nature,
                    id="cat-nature",
                    compact=True,
                )
            with Horizontal(classes="form-row"):
                yield Static("Parent", classes="field-label")
                yield Select(
                    parent_options,
                    prompt="No parent",
                    allow_blank=True,
                    value=initial_parent,
                    id="cat-parent",
                    compact=True,
                )
            yield Static("", id="cat-error", classes="dialog-error")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancel", id="cat-cancel", compact=True)
                yield Button(
                    "Save",
                    id="cat-save",
                    variant="primary",
                    compact=True,
                )

    def _parent_options(self) -> list[tuple[str, str]]:
        existing_id = (
            self._category.id if self._category is not None else None
        )
        options = self._service.list_parent_options(existing_id)
        categories = self._service.list_categories()
        by_id = {
            category.id: category
            for category in categories
            if category.id is not None
        }
        labelled: list[tuple[str, str]] = []
        for category in options:
            if category.id is None:
                continue
            parts = [category.name]
            parent_id = category.parent_id
            seen: set[int] = set()
            while (
                parent_id is not None
                and parent_id in by_id
                and parent_id not in seen
            ):
                seen.add(parent_id)
                parent = by_id[parent_id]
                parts.append(parent.name)
                parent_id = parent.parent_id
            labelled.append((" > ".join(reversed(parts)), str(category.id)))
        return labelled

    def on_mount(self) -> None:
        self.query_one("#cat-name", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "cat-cancel":
            self.dismiss(None)
        elif event.button.id == "cat-save":
            self._save()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._save()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _save(self) -> None:
        error_display = self.query_one("#cat-error", Static)
        error_display.update("")
        try:
            name = self.query_one("#cat-name", Input).value
            nature = self.query_one("#cat-nature", Select).value
            if not isinstance(nature, str) or not nature:
                raise ValueError("Choose a category nature.")
            parent_id = self._selected_parent_id()
            if self._category is None:
                saved = self._service.create_category(
                    name=name,
                    nature=nature,
                    parent_id=parent_id,
                )
            else:
                if self._category.id is None:
                    raise ValueError("Cannot update a category without an id.")
                saved = self._service.update_category(
                    self._category.id,
                    name=name,
                    nature=nature,
                    parent_id=parent_id,
                )
        except (ValueError, LookupError, sqlite3.Error) as exc:
            error_display.update(str(exc))
            return

        self.dismiss(saved)

    def _selected_parent_id(self) -> int | None:
        value = self.query_one("#cat-parent", Select).value
        if isinstance(value, str) and value:
            return int(value)
        return None
