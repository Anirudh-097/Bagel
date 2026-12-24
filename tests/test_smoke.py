"""Smoke tests for the application entry point."""

import asyncio

from textual.widgets import Static

from main import BagelApp


def test_app_starts_successfully() -> None:
    async def run_app() -> None:
        app = BagelApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.title == "Bagel"
            assert app.query_one("#welcome", Static) is not None

    asyncio.run(run_app())
