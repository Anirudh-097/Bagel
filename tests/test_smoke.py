"""Smoke tests for the application entry point."""

import asyncio

from textual.widgets import DataTable, Footer, Header

from main import BagelApp
from screens.budgets import BudgetsScreen
from screens.budget_form import BudgetFormScreen
from screens.categories import CategoriesScreen
from screens.dashboard import DashboardScreen
from screens.help import HelpScreen
from screens.transactions import TransactionsScreen


def test_app_starts_on_dashboard() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.title == "Bagel"
            assert app.sub_title == "Local-first expense tracker"
            assert app.theme == "bagel-dark"
            assert app.screen.query_one(Header) is not None
            clock = app.screen.query_one("#bagel-clock")
            assert len(str(clock.render())) == 8
            assert str(clock.render()).count(":") == 2
            assert app.screen.query_one(Footer) is not None
            assert isinstance(app.screen, DashboardScreen)
            assert app.screen.query_one("#primary-navigation") is not None
            assert app.screen.query_one("#dashboard-toolbar") is not None
            assert app.screen.query_one("#dashboard-month-label") is not None

    asyncio.run(run_app())


def test_navigation_buttons_switch_primary_screens() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            for screen_id, screen_type in (
                ("transactions", TransactionsScreen),
                ("budgets", BudgetsScreen),
                ("categories", CategoriesScreen),
                ("dashboard", DashboardScreen),
            ):
                await pilot.click(f"#nav-{screen_id}")
                await pilot.pause()
                assert isinstance(app.screen, screen_type)
                if screen_id in ("transactions", "budgets", "categories"):
                    assert app.screen.query_one(DataTable) is not None
                else:
                    assert app.screen.query_one("#dashboard-toolbar") is not None

    asyncio.run(run_app())


def test_keyboard_navigation_switches_primary_screens() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            for key, screen_type in (
                ("2", TransactionsScreen),
                ("3", BudgetsScreen),
                ("4", CategoriesScreen),
                ("1", DashboardScreen),
            ):
                await pilot.press(key)
                await pilot.pause()
                assert isinstance(app.screen, screen_type)
                if screen_type in (
                    TransactionsScreen,
                    BudgetsScreen,
                    CategoriesScreen,
                ):
                    assert app.screen.query_one(DataTable) is not None
                else:
                    assert app.screen.query_one("#dashboard-toolbar") is not None

    asyncio.run(run_app())


def test_help_view_lists_shortcuts_and_closes() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("?")
            await pilot.pause()
            assert isinstance(app.screen, HelpScreen)

            shortcut_text = str(app.screen.query_one(".shortcut-list").render())
            for expected in (
                "Dashboard",
                "Transactions",
                "Budgets",
                "Categories",
                "Add transaction",
                "Edit selected transaction",
                "Delete selected transaction",
                "category",
                "budget",
                "savings target",
                "Open or close this help view",
                "Quit Bagel",
            ):
                assert expected in shortcut_text

            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(app.screen, DashboardScreen)

            await pilot.press("?")
            await pilot.pause()
            assert isinstance(app.screen, HelpScreen)
            await pilot.press("?")
            await pilot.pause()
            assert isinstance(app.screen, DashboardScreen)

    asyncio.run(run_app())
