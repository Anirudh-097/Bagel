"""SQLite repository helpers for category records."""

import sqlite3

from models import Category


def category_exists(connection: sqlite3.Connection, category_id: int) -> bool:
    """Return whether a category with the given identifier exists."""
    row = connection.execute(
        "SELECT 1 FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    return row is not None


def list_categories(connection: sqlite3.Connection) -> list[Category]:
    """Return active categories ordered by name."""
    rows = connection.execute(
        """
        SELECT id, name, nature, parent_id, is_archived
        FROM categories
        WHERE is_archived = 0
        ORDER BY name COLLATE NOCASE, id
        """
    ).fetchall()
    return [
        Category(
            id=row["id"],
            name=row["name"],
            nature=row["nature"],
            parent_id=row["parent_id"],
            is_archived=bool(row["is_archived"]),
        )
        for row in rows
    ]
