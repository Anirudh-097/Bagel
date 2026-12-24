"""Category service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.category_repository import (
    find_category_by_name,
    insert_category,
    list_categories as list_category_records,
)
from models import NATURES, Category


class CategoryNotFoundError(LookupError):
    """Raised when a category identifier does not match a stored record."""


class CategoryService:
    """Create and manage hierarchical spending categories."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_category(self, *, name: str, nature: str) -> Category:
        """Validate and persist a new top-level category."""
        cleaned_name = self._normalize_name(name)
        validated_nature = self._validate_nature(nature)
        existing = find_category_by_name(self._connection, cleaned_name)
        if existing is not None:
            raise ValueError(
                f"Category '{cleaned_name}' already exists at the top level."
            )

        category = Category(
            id=None,
            name=cleaned_name,
            nature=validated_nature,
        )
        with self._connection:
            category_id = insert_category(self._connection, category)
        return replace(category, id=category_id)

    def list_categories(self) -> list[Category]:
        """Return active categories ordered by name."""
        return list_category_records(self._connection)

    @staticmethod
    def _normalize_name(name: object) -> str:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Category name must not be empty.")
        return name.strip()

    @staticmethod
    def _validate_nature(nature: object) -> str:
        if not isinstance(nature, str) or nature not in NATURES:
            raise ValueError(
                "Category nature must be one of: "
                f"{', '.join(sorted(NATURES))}."
            )
        return nature
