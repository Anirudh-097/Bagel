"""Application entry point for Bagel."""

from textual.app import App

from screens.budgets import BudgetsScreen
from screens.categories import CategoriesScreen
from screens.dashboard import DashboardScreen
from screens.transactions import TransactionsScreen


class BagelApp(App[None]):
    """Main Textual application for Bagel."""

    TITLE = "Bagel"
    SUB_TITLE = "Local-first expense tracker"
    CSS_PATH = "bagel.tcss"

    SCREENS = {
        "dashboard": DashboardScreen,
        "transactions": TransactionsScreen,
        "budgets": BudgetsScreen,
        "categories": CategoriesScreen,
    }

    def on_mount(self) -> None:
        self.push_screen("dashboard")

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
