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


def update_category(
    connection: sqlite3.Connection,
    category: Category,
) -> bool:
    """Update an existing category and report whether a row was changed."""
    if category.id is None:
        raise ValueError("Cannot update a category without an id.")
    cursor = connection.execute(
        """
        UPDATE categories
        SET name = ?,
            parent_id = ?,
            nature = ?,
            is_archived = ?
        WHERE id = ?
        """,
        (
            category.name,
            category.parent_id,
            category.nature,
            int(category.is_archived),
            category.id,
        ),
    )
    return cursor.rowcount > 0


def delete_category(
    connection: sqlite3.Connection,
    category_id: int,
) -> bool:
    """Delete a category by identifier and report whether a row was removed."""
    cursor = connection.execute(
        "DELETE FROM categories WHERE id = ?",
        (category_id,),
    )
    return cursor.rowcount > 0


def category_has_children(
    connection: sqlite3.Connection,
    category_id: int,
) -> bool:
    """Return whether another category uses this category as its parent."""
    row = connection.execute(
        "SELECT 1 FROM categories WHERE parent_id = ? LIMIT 1",
        (category_id,),
    ).fetchone()
    return row is not None


def count_category_transactions(
    connection: sqlite3.Connection,
    category_id: int,
) -> int:
    """Return how many transactions reference the category."""
    row = connection.execute(
        "SELECT COUNT(*) AS total FROM transactions WHERE category_id = ?",
        (category_id,),
    ).fetchone()
    return int(row["total"])


def count_category_budgets(
    connection: sqlite3.Connection,
    category_id: int,
) -> int:
    """Return how many budgets reference the category."""
    row = connection.execute(
        "SELECT COUNT(*) AS total FROM budgets WHERE category_id = ?",
        (category_id,),
    ).fetchone()
    return int(row["total"])


def list_child_category_ids(
    connection: sqlite3.Connection,
    parent_id: int,
) -> list[int]:
    """Return identifiers of categories whose parent is the given category."""
    rows = connection.execute(
        "SELECT id FROM categories WHERE parent_id = ? ORDER BY id",
        (parent_id,),
    ).fetchall()
    return [int(row["id"]) for row in rows]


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


def list_all_categories(connection: sqlite3.Connection) -> list[Category]:
    """Return active and archived categories for historical reporting."""
    rows = connection.execute(
        """
        SELECT id, name, nature, parent_id, is_archived
        FROM categories
        ORDER BY name COLLATE NOCASE, id
        """
    ).fetchall()
    return [_row_to_category(row) for row in rows]
