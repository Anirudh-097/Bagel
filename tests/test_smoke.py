"""Smoke tests for the application entry point."""

import asyncio

from textual.widgets import Footer, Header, Static

from main import BagelApp


def test_app_starts_successfully() -> None:
    async def run_app() -> None:
        app = BagelApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.title == "Bagel"
            assert app.sub_title == "Local-first expense tracker"
            assert app.query_one(Header) is not None
            assert app.query_one(Footer) is not None
            assert app.query_one("#welcome", Static) is not None

    asyncio.run(run_app())
