"""SQLite repository helpers for category records."""

import sqlite3

from models import Category


def _row_to_category(row: sqlite3.Row) -> Category:
    return Category(
        id=row["id"],
        name=row["name"],
        nature=row["nature"],
        parent_id=row["parent_id"],
        is_archived=bool(row["is_archived"]),
    )


def category_exists(connection: sqlite3.Connection, category_id: int) -> bool:
    """Return whether a category with the given identifier exists."""
    row = connection.execute(
        "SELECT 1 FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    return row is not None


def fetch_category(
    connection: sqlite3.Connection,
    category_id: int,
) -> Category | None:
    """Return a single category by identifier, or None when missing."""
    row = connection.execute(
        """
        SELECT id, name, nature, parent_id, is_archived
        FROM categories
        WHERE id = ?
        """,
        (category_id,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_category(row)


def find_category_by_name(
    connection: sqlite3.Connection,
    name: str,
    parent_id: int | None = None,
) -> Category | None:
    """Return a category with the given name under a parent, ignoring case."""
    if parent_id is None:
        row = connection.execute(
            """
            SELECT id, name, nature, parent_id, is_archived
            FROM categories
            WHERE parent_id IS NULL
              AND name = ? COLLATE NOCASE
            """,
            (name,),
        ).fetchone()
    else:
        row = connection.execute(
            """
            SELECT id, name, nature, parent_id, is_archived
            FROM categories
            WHERE parent_id = ?
              AND name = ? COLLATE NOCASE
            """,
            (parent_id, name),
        ).fetchone()
    if row is None:
        return None
    return _row_to_category(row)


def insert_category(
    connection: sqlite3.Connection,
    category: Category,
) -> int:
    """Insert a new category and return its generated identifier."""
    cursor = connection.execute(
        """
        INSERT INTO categories (name, parent_id, nature, is_archived)
        VALUES (?, ?, ?, ?)
        """,
        (
            category.name,
            category.parent_id,
            category.nature,
            int(category.is_archived),
        ),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("Failed to insert category.")
    return int(cursor.lastrowid)


def list_categories(
    connection: sqlite3.Connection,
    *,
    nature: str | None = None,
) -> list[Category]:
    """Return active categories ordered by name, optionally filtered by nature."""
    parameters: list[object] = []
    nature_clause = ""
    if nature is not None:
        nature_clause = " AND nature = ?"
        parameters.append(nature)
    rows = connection.execute(
        f"""
        SELECT id, name, nature, parent_id, is_archived
        FROM categories
        WHERE is_archived = 0{nature_clause}
        ORDER BY name COLLATE NOCASE, id
        """,
        parameters,
    ).fetchall()
    return [_row_to_category(row) for row in rows]
