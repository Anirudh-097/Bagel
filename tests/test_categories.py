"""Tests for category services and hierarchy behaviour."""

import sqlite3

import pytest

from services.category_service import (
    NATURE_LABELS,
    CategoryNotFoundError,
    CategoryService,
)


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
