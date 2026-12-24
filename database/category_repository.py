"""SQLite repository helpers for category records."""

import sqlite3


def category_exists(connection: sqlite3.Connection, category_id: int) -> bool:
    """Return whether a category with the given identifier exists."""
    row = connection.execute(
        "SELECT 1 FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    return row is not None
