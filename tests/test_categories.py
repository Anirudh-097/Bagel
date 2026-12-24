"""Tests for category services and hierarchy behaviour."""

import sqlite3

import pytest

from services.category_service import CategoryService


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
