"""Shared pytest fixtures."""

from collections.abc import Iterator
import sqlite3

import pytest

from database.db import get_connection, initialize_database


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    """Provide an in-memory database initialised with the Bagel schema."""
    conn = get_connection(":memory:")
    initialize_database(conn)
    try:
        yield conn
    finally:
        conn.close()
