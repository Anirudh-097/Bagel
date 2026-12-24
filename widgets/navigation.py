"""Primary navigation bar widget."""

from dataclasses import dataclass

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button


@dataclass(frozen=True, slots=True)
class NavItem:
    """Description of a primary navigation destination."""

    screen_id: str
    label: str
    shortcut: str


NAV_ITEMS: tuple[NavItem, ...] = (
    NavItem("dashboard", "Dashboard", "1"),
    NavItem("transactions", "Transactions", "2"),
    NavItem("budgets", "Budgets", "3"),
    NavItem("categories", "Categories", "4"),
)


class NavigationBar(Horizontal):
    """Horizontal bar with a button for each primary screen."""

    def __init__(self, active: str, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="nav-bar")
        self._active = active

    def compose(self) -> ComposeResult:
        for item in NAV_ITEMS:
            classes = (
                "nav-button nav-button-active"
                if item.screen_id == self._active
                else "nav-button"
            )
            yield Button(
                f"{item.shortcut} {item.label}",
                id=f"nav-{item.screen_id}",
                classes=classes,
            )
