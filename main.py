"""Application entry point for Bagel."""

from pathlib import Path

from textual.app import App
from textual.binding import Binding
from textual.theme import Theme

from database.db import DEFAULT_DB_PATH, get_connection, initialize_database
from database.seed import seed_defaults
from screens.budgets import BudgetsScreen
from screens.categories import CategoriesScreen
from screens.dashboard import DashboardScreen
from screens.help import HelpScreen
from screens.transactions import TransactionsScreen
from services.analytics_service import AnalyticsService
from services.budget_service import BudgetService
from services.category_service import CategoryService
from services.transaction_service import TransactionService

BAGEL_DARK_THEME = Theme(
    name="bagel-dark",
    primary="#3b82f6",
    secondary="#60a5fa",
    warning="#f59e0b",
    error="#ef4444",
    success="#22c55e",
    accent="#38bdf8",
    foreground="#e2e8f0",
    background="#0f172a",
    surface="#1e293b",
    panel="#172033",
    dark=True,
)


class BagelApp(App[None]):
    """Main Textual application for Bagel."""

    TITLE = "Bagel"
    SUB_TITLE = "Local-first expense tracker"
    CSS_PATH = "bagel.tcss"

    BINDINGS = [
        Binding("1", "show_screen('dashboard')", "Dashboard", show=False),
        Binding("2", "show_screen('transactions')", "Transactions", show=False),
        Binding("3", "show_screen('budgets')", "Budgets", show=False),
        Binding("4", "show_screen('categories')", "Categories", show=False),
        Binding(
            "question_mark",
            "show_help",
            "Help",
            key_display="?",
        ),
        Binding("q", "quit", "Quit"),
    ]

    SCREENS = {
        "dashboard": DashboardScreen,
        "transactions": TransactionsScreen,
        "budgets": BudgetsScreen,
        "categories": CategoriesScreen,
        "help": HelpScreen,
    }

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        super().__init__()
        self.register_theme(BAGEL_DARK_THEME)
        self.theme = BAGEL_DARK_THEME.name
        self._previous_screen_id = "dashboard"
        self._connection = get_connection(db_path)
        initialize_database(self._connection)
        seed_defaults(self._connection)
        self.transaction_service = TransactionService(self._connection)
        self.category_service = CategoryService(self._connection)
        self.budget_service = BudgetService(self._connection)
        self.analytics_service = AnalyticsService(self._connection)

    def on_mount(self) -> None:
        self.push_screen("dashboard")

    def on_unmount(self) -> None:
        self._connection.close()

    def action_show_screen(self, screen_id: str) -> None:
        """Activate a primary screen from a keyboard binding."""
        self.show_screen(screen_id)

    def action_show_help(self) -> None:
        """Open the keyboard shortcut help view."""
        if isinstance(self.screen, HelpScreen):
            return
        current_id = getattr(self.screen, "SCREEN_ID", None)
        if current_id in self.SCREENS and current_id != "help":
            self._previous_screen_id = current_id
        self.switch_screen("help")

    def action_dismiss_help(self) -> None:
        """Return from the help view to the previous primary screen."""
        if isinstance(self.screen, HelpScreen):
            self.switch_screen(self._previous_screen_id)

    def show_screen(self, screen_id: str) -> None:
        """Switch to a primary screen by identifier."""
        if getattr(self.screen, "SCREEN_ID", None) == screen_id:
            return
        self.switch_screen(screen_id)


def main() -> None:
    """Start the Bagel application."""
    BagelApp().run()


if __name__ == "__main__":
    main()
