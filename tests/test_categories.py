"""Tests for category services and hierarchy behaviour."""

import asyncio
from pathlib import Path
import sqlite3

import pytest
from textual.widgets import DataTable, Input, Select, Static

from main import BagelApp
from screens.categories import CategoriesScreen
from screens.category_form import CategoryFormScreen
from screens.confirm import ConfirmScreen
from services.category_service import (
    NATURE_LABELS,
    CategoryNotFoundError,
    CategoryService,
)
from services.transaction_service import TransactionService


def test_create_category_persists_top_level_category(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)

    created = service.create_category(name="  Groceries  ", nature="need")

    assert created.id is not None
    assert created.name == "Groceries"
    assert created.nature == "need"
    assert created.parent_id is None
    row = connection.execute(
        "SELECT * FROM categories WHERE id = ?",
        (created.id,),
    ).fetchone()
    assert row["name"] == "Groceries"
    assert row["nature"] == "need"
    assert row["parent_id"] is None
    assert row["is_archived"] == 0
    assert service.list_categories() == [created]


@pytest.mark.parametrize("name", ["", "   ", "\t\n", None, 42])
def test_create_category_rejects_invalid_names(
    connection: sqlite3.Connection,
    name: object,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(ValueError, match="name"):
        service.create_category(name=name, nature="need")  # type: ignore[arg-type]

    count = connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    assert count == 0


@pytest.mark.parametrize("nature", ["optional", "", "MUST", "Need", None, 1])
def test_create_category_rejects_invalid_nature(
    connection: sqlite3.Connection,
    nature: object,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(ValueError, match="nature"):
        service.create_category(name="Health", nature=nature)  # type: ignore[arg-type]

    count = connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    assert count == 0


def test_create_category_rejects_duplicate_top_level_name_case_insensitively(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    service.create_category(name="Food", nature="need")

    with pytest.raises(ValueError, match="already exists"):
        service.create_category(name="  food ", nature="want")

    count = connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    assert count == 1


def test_create_child_and_grandchild_categories(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    market = service.create_category(
        name="Farmers Market",
        nature="need",
        parent_id=groceries.id,
    )

    assert food.id is not None
    assert groceries.parent_id == food.id
    assert market.parent_id == groceries.id
    assert service.get_category(market.id or 0) == market
    assert {category.id for category in service.list_categories()} == {
        food.id,
        groceries.id,
        market.id,
    }


def test_sibling_names_are_unique_but_other_branches_can_reuse_names(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    travel = service.create_category(name="Travel", nature="want")
    service.create_category(name="Food", nature="want", parent_id=travel.id)
    service.create_category(name="Snacks", nature="want", parent_id=food.id)
    service.create_category(name="Snacks", nature="want", parent_id=travel.id)

    with pytest.raises(ValueError, match="already exists"):
        service.create_category(name="snacks", nature="need", parent_id=food.id)


@pytest.mark.parametrize("parent_id", [0, -1, True, "1"])
def test_create_category_rejects_invalid_parent_ids(
    connection: sqlite3.Connection,
    parent_id: object,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(ValueError, match="positive integer"):
        service.create_category(
            name="Groceries",
            nature="need",
            parent_id=parent_id,  # type: ignore[arg-type]
        )

    count = connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    assert count == 0


def test_create_category_rejects_missing_or_archived_parent(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(ValueError, match="does not exist"):
        service.create_category(name="Groceries", nature="need", parent_id=999)

    food = service.create_category(name="Food", nature="need")
    connection.execute(
        "UPDATE categories SET is_archived = 1 WHERE id = ?",
        (food.id,),
    )
    connection.commit()

    with pytest.raises(ValueError, match="archived"):
        service.create_category(name="Groceries", nature="need", parent_id=food.id)


@pytest.mark.parametrize("category_id", [0, -1, True, "1"])
def test_get_category_rejects_invalid_ids(
    connection: sqlite3.Connection,
    category_id: object,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(ValueError, match="positive integer"):
        service.get_category(category_id)  # type: ignore[arg-type]


def test_get_category_rejects_missing_record(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(CategoryNotFoundError, match="does not exist"):
        service.get_category(999)


def test_categories_can_be_classified_and_filtered_by_nature(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    rent = service.create_category(name="Rent", nature="must")
    groceries = service.create_category(name="Groceries", nature="need")
    cinema = service.create_category(name="Cinema", nature="want")
    snacks = service.create_category(
        name="Snacks",
        nature="want",
        parent_id=groceries.id,
    )

    assert {category.id for category in service.list_categories(nature="must")} == {
        rent.id
    }
    assert {category.id for category in service.list_categories(nature="need")} == {
        groceries.id
    }
    assert {category.id for category in service.list_categories(nature="want")} == {
        cinema.id,
        snacks.id,
    }
    assert service.get_category(snacks.id or 0).nature == "want"
    assert NATURE_LABELS == {"must": "Must", "need": "Need", "want": "Want"}


@pytest.mark.parametrize("nature", ["optional", "", "WANT"])
def test_list_categories_rejects_invalid_nature_filter(
    connection: sqlite3.Connection,
    nature: str,
) -> None:
    service = CategoryService(connection)
    service.create_category(name="Groceries", nature="need")

    with pytest.raises(ValueError, match="nature"):
        service.list_categories(nature=nature)


def test_update_category_persists_name_nature_and_parent(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    assert groceries.id is not None

    updated = service.update_category(
        groceries.id,
        name="  Weekly Shop  ",
        nature="want",
        parent_id=None,
    )

    assert updated == service.get_category(groceries.id)
    assert updated.name == "Weekly Shop"
    assert updated.nature == "want"
    assert updated.parent_id is None
    row = connection.execute(
        "SELECT * FROM categories WHERE id = ?",
        (groceries.id,),
    ).fetchone()
    assert row["name"] == "Weekly Shop"
    assert row["nature"] == "want"
    assert row["parent_id"] is None

    moved = service.update_category(
        groceries.id,
        name="Weekly Shop",
        nature="need",
        parent_id=food.id,
    )
    assert moved.parent_id == food.id

    unchanged = service.update_category(
        groceries.id,
        name="Weekly Shop",
        nature="need",
        parent_id=food.id,
    )
    assert unchanged == moved


def test_update_category_rejects_self_and_descendant_parents(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    market = service.create_category(
        name="Farmers Market",
        nature="need",
        parent_id=groceries.id,
    )
    assert food.id is not None and groceries.id is not None

    with pytest.raises(ValueError, match="under itself or one of its descendants"):
        service.update_category(
            food.id,
            name="Food",
            nature="need",
            parent_id=food.id,
        )

    with pytest.raises(ValueError, match="descendants"):
        service.update_category(
            food.id,
            name="Food",
            nature="need",
            parent_id=market.id,
        )

    assert service.get_category(food.id).parent_id is None
    assert service.get_category(groceries.id).parent_id == food.id


def test_update_category_rejects_duplicate_and_invalid_changes(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    travel = service.create_category(name="Travel", nature="want")
    snacks = service.create_category(
        name="Snacks",
        nature="want",
        parent_id=travel.id,
    )
    service.create_category(name="Snacks", nature="want", parent_id=food.id)
    assert food.id is not None and snacks.id is not None

    with pytest.raises(ValueError, match="already exists"):
        service.update_category(snacks.id, name="food", nature="want")

    with pytest.raises(ValueError, match="already exists"):
        service.update_category(
            snacks.id,
            name="Snacks",
            nature="want",
            parent_id=food.id,
        )

    with pytest.raises(CategoryNotFoundError):
        service.update_category(999, name="Missing", nature="need")

    with pytest.raises(ValueError, match="positive integer"):
        service.update_category(
            snacks.id,
            name="Snacks",
            nature="want",
            parent_id=True,
        )

    with pytest.raises(ValueError, match="nature"):
        service.update_category(snacks.id, name="Snacks", nature="optional")

    original = service.get_category(snacks.id)
    assert original.name == "Snacks"
    assert original.parent_id == travel.id
    assert original.nature == "want"


def test_delete_category_removes_unused_category(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    category = service.create_category(name="Hobbies", nature="want")
    assert category.id is not None

    service.delete_category(category.id)

    with pytest.raises(CategoryNotFoundError):
        service.get_category(category.id)


def test_delete_category_rejects_missing_category(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)

    with pytest.raises(CategoryNotFoundError):
        service.delete_category(999)

    with pytest.raises(ValueError, match="positive integer"):
        service.delete_category(0)


def test_delete_category_refuses_parent_with_children(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    assert food.id is not None

    with pytest.raises(ValueError, match="child categories"):
        service.delete_category(food.id)

    assert service.get_category(food.id) == food
    assert service.get_category(groceries.id or 0) == groceries


def test_delete_category_refuses_category_used_by_transaction(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    category = service.create_category(name="Groceries", nature="need")
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    connection.execute(
        """
        INSERT INTO transactions (
            account_id, category_id, type, amount_paise, occurred_on
        )
        VALUES (?, ?, 'expense', 5000, '2026-12-24')
        """,
        (account_id, category.id),
    )
    connection.commit()

    with pytest.raises(ValueError, match="transactions"):
        service.delete_category(category.id or 0)

    assert service.get_category(category.id or 0) == category


def test_delete_category_refuses_category_used_by_budget(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    category = service.create_category(name="Groceries", nature="need")
    connection.execute(
        """
        INSERT INTO budgets (month, category_id, amount_paise)
        VALUES ('2026-12', ?, 50000)
        """,
        (category.id,),
    )
    connection.commit()

    with pytest.raises(ValueError, match="budgets"):
        service.delete_category(category.id or 0)

    assert service.get_category(category.id or 0) == category


def test_category_tree_orders_roots_and_descendants_depth_first(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    travel = service.create_category(name="Travel", nature="want")
    food = service.create_category(name="Food", nature="need")
    flights = service.create_category(
        name="Flights",
        nature="want",
        parent_id=travel.id,
    )
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    snacks = service.create_category(
        name="Snacks",
        nature="want",
        parent_id=groceries.id,
    )

    assert [
        (category.name, depth)
        for category, depth in service.list_category_tree()
    ] == [
        ("Food", 0),
        ("Groceries", 1),
        ("Snacks", 2),
        ("Travel", 0),
        ("Flights", 1),
    ]
    assert {category.id for category, _ in service.list_category_tree()} == {
        food.id,
        groceries.id,
        snacks.id,
        travel.id,
        flights.id,
    }


def test_parent_options_exclude_self_and_descendants(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    snacks = service.create_category(
        name="Snacks",
        nature="want",
        parent_id=groceries.id,
    )
    travel = service.create_category(name="Travel", nature="want")
    assert food.id is not None and groceries.id is not None

    assert [category.name for category in service.list_parent_options()] == [
        "Food",
        "Groceries",
        "Snacks",
        "Travel",
    ]
    assert [category.name for category in service.list_parent_options(food.id)] == [
        "Travel",
    ]
    assert [
        category.name for category in service.list_parent_options(groceries.id)
    ] == ["Food", "Travel"]
    assert snacks.parent_id == groceries.id and travel.id is not None

    with pytest.raises(CategoryNotFoundError):
        service.list_parent_options(999)


def test_categories_screen_displays_hierarchy_and_nature() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.category_service
            travel = service.create_category(name="Travel", nature="want")
            flights = service.create_category(
                name="Flights",
                nature="want",
                parent_id=travel.id,
            )
            service.create_category(
                name="Visa Fees",
                nature="must",
                parent_id=flights.id,
            )

            await pilot.press("4")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, CategoriesScreen)
            table = screen.query_one("#categories-table", DataTable)
            rows = [
                table.get_row_at(index)
                for index in range(table.row_count)
            ]
            row_by_name = {str(row[0]).lstrip(" └─"): row for row in rows}
            assert row_by_name["Travel"][0] == "Travel"
            assert row_by_name["Travel"][1] == "Want"
            assert row_by_name["Flights"][0] == "└─ Flights"
            assert row_by_name["Flights"][1] == "Want"
            assert row_by_name["Flights"][2] == "Travel"
            assert row_by_name["Visa Fees"][0] == "  └─ Visa Fees"
            assert row_by_name["Visa Fees"][1] == "Must"
            assert row_by_name["Visa Fees"][2] == "Flights"

    asyncio.run(run_app())


def test_categories_screen_adds_edits_and_deletes_category() -> None:
    async def run_app() -> None:
        app = BagelApp(":memory:")
        async with app.run_test() as pilot:
            await pilot.pause()
            service = app.category_service
            initial_count = len(service.list_categories())
            shopping = next(
                category
                for category in service.list_categories()
                if category.name == "Shopping"
            )

            await pilot.press("4")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, CategoriesScreen)
            table = screen.query_one("#categories-table", DataTable)
            assert table.row_count == initial_count

            await pilot.press("A")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, CategoryFormScreen)
            await pilot.click("#cat-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoryFormScreen)
            error = form.query_one("#cat-error", Static)
            assert "name" in str(error.render())

            form.query_one("#cat-name", Input).value = "Hobbies"
            form.query_one("#cat-nature", Select).value = "want"
            form.query_one("#cat-parent", Select).value = str(shopping.id)
            await pilot.pause()
            await pilot.click("#cat-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            assert table.row_count == initial_count + 1
            hobbies = next(
                category
                for category in service.list_categories()
                if category.name == "Hobbies"
            )
            assert hobbies.nature == "want"
            assert hobbies.parent_id == shopping.id

            hobbies_row = next(
                index
                for index in range(table.row_count)
                if str(table.get_row_at(index)[0]).endswith("Hobbies")
            )
            table.focus()
            table.move_cursor(row=hobbies_row)
            await pilot.pause()
            await pilot.press("E")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, CategoryFormScreen)
            assert form.query_one("#cat-name", Input).value == "Hobbies"
            assert form.query_one("#cat-nature", Select).value == "want"
            assert form.query_one("#cat-parent", Select).value == str(shopping.id)
            form.query_one("#cat-name", Input).value = "Books"
            form.query_one("#cat-nature", Select).value = "must"
            form.query_one("#cat-parent", Select).value = Select.NULL
            await pilot.pause()
            await pilot.click("#cat-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            updated = service.get_category(hobbies.id or 0)
            assert updated.name == "Books"
            assert updated.nature == "must"
            assert updated.parent_id is None

            books_row = next(
                index
                for index in range(table.row_count)
                if str(table.get_row_at(index)[0]) == "Books"
            )
            table.focus()
            table.move_cursor(row=books_row)
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            assert table.row_count == initial_count
            assert all(
                category.name != "Books"
                for category in service.list_categories()
            )

    asyncio.run(run_app())


def test_update_category_rejects_archived_parent(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    connection.execute(
        "UPDATE categories SET is_archived = 1 WHERE id = ?",
        (food.id,),
    )
    connection.commit()

    with pytest.raises(ValueError, match="archived"):
        service.update_category(
            groceries.id or 0,
            name="Groceries",
            nature="need",
            parent_id=food.id,
        )

    assert service.get_category(groceries.id or 0).parent_id == food.id


def test_category_tree_shows_children_of_archived_parent_as_roots(
    connection: sqlite3.Connection,
) -> None:
    service = CategoryService(connection)
    food = service.create_category(name="Food", nature="need")
    groceries = service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    connection.execute(
        "UPDATE categories SET is_archived = 1 WHERE id = ?",
        (food.id,),
    )
    connection.commit()

    assert service.list_category_tree() == [(groceries, 0)]


def test_category_changes_preserve_transaction_references(
    connection: sqlite3.Connection,
) -> None:
    account_id = connection.execute(
        "INSERT INTO accounts (name) VALUES ('Cash')"
    ).lastrowid
    connection.commit()
    category_service = CategoryService(connection)
    transaction_service = TransactionService(connection)
    food = category_service.create_category(name="Food", nature="need")
    travel = category_service.create_category(name="Travel", nature="want")
    groceries = category_service.create_category(
        name="Groceries",
        nature="need",
        parent_id=food.id,
    )
    transaction = transaction_service.create_transaction(
        account_id=int(account_id),
        type="expense",
        amount_paise=2500,
        occurred_on="2026-12-24",
        category_id=groceries.id,
        note="Weekly shop",
    )

    updated = category_service.update_category(
        groceries.id or 0,
        name="Weekly Shop",
        nature="want",
        parent_id=travel.id,
    )

    assert updated.parent_id == travel.id
    stored = transaction_service.get_transaction(transaction.id or 0)
    assert stored.category_id == groceries.id
    assert [
        item.id
        for item in transaction_service.list_transactions(
            category_id=groceries.id
        )
    ] == [transaction.id]
    assert any(
        category.name == "Weekly Shop"
        for category in transaction_service.list_categories()
    )
    with pytest.raises(ValueError, match="transactions"):
        category_service.delete_category(groceries.id or 0)


def test_category_changes_persist_across_app_restarts(tmp_path: Path) -> None:
    db_path = tmp_path / "bagel-categories.db"

    def find_row(table: DataTable, label: str) -> int:
        for index in range(table.row_count):
            if str(table.get_row_at(index)[0]) == label:
                return index
        raise AssertionError(f"Row not found: {label}")

    async def first_session() -> None:
        app = BagelApp(db_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("4")
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            table = app.screen.query_one("#categories-table", DataTable)

            await pilot.press("A")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, CategoryFormScreen)
            form.query_one("#cat-name", Input).value = "Trips"
            form.query_one("#cat-nature", Select).value = "want"
            await pilot.pause()
            await pilot.click("#cat-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            trips = next(
                category
                for category in app.category_service.list_categories()
                if category.name == "Trips"
            )
            assert trips.id is not None

            await pilot.press("A")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, CategoryFormScreen)
            form.query_one("#cat-name", Input).value = "Flights"
            form.query_one("#cat-nature", Select).value = "need"
            form.query_one("#cat-parent", Select).value = str(trips.id)
            await pilot.pause()
            await pilot.click("#cat-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            assert "└─ Flights" in [
                str(table.get_row_at(index)[0])
                for index in range(table.row_count)
            ]

            table.focus()
            table.move_cursor(row=find_row(table, "Trips"))
            await pilot.pause()
            await pilot.press("E")
            await pilot.pause()
            form = app.screen
            assert isinstance(form, CategoryFormScreen)
            form.query_one("#cat-name", Input).value = "Trips & Travel"
            form.query_one("#cat-nature", Select).value = "must"
            await pilot.pause()
            await pilot.click("#cat-save")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            assert find_row(table, "Trips & Travel") >= 0

    async def second_session() -> None:
        app = BagelApp(db_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("4")
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            table = app.screen.query_one("#categories-table", DataTable)
            names = [
                str(table.get_row_at(index)[0])
                for index in range(table.row_count)
            ]
            assert "Trips & Travel" in names
            assert "└─ Flights" in names
            parent_row = find_row(table, "Trips & Travel")
            assert table.get_row_at(parent_row)[1] == "Must"
            assert table.get_row_at(parent_row + 1)[0] == "└─ Flights"
            assert table.get_row_at(parent_row + 1)[1] == "Need"

            table.focus()
            table.move_cursor(row=parent_row)
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert isinstance(app.screen, CategoriesScreen)
            assert "Trips & Travel" in [
                str(table.get_row_at(index)[0])
                for index in range(table.row_count)
            ]

            table.focus()
            table.move_cursor(row=find_row(table, "└─ Flights"))
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert all(
                str(table.get_row_at(index)[0]) != "└─ Flights"
                for index in range(table.row_count)
            )

            table.focus()
            table.move_cursor(row=find_row(table, "Trips & Travel"))
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.click("#confirm-accept")
            await pilot.pause(0.3)
            await pilot.pause()
            assert all(
                str(table.get_row_at(index)[0]) != "Trips & Travel"
                for index in range(table.row_count)
            )

    asyncio.run(first_session())
    asyncio.run(second_session())
