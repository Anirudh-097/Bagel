"""Category service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.category_repository import (
    fetch_category,
    find_category_by_name,
    insert_category,
    list_categories as list_category_records,
)
from models import NATURES, Category

NATURE_LABELS: dict[str, str] = {
    "must": "Must",
    "need": "Need",
    "want": "Want",
}


class CategoryNotFoundError(LookupError):
    """Raised when a category identifier does not match a stored record."""


class CategoryService:
    """Create and manage hierarchical spending categories."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_category(
        self,
        *,
        name: str,
        nature: str,
        parent_id: int | None = None,
    ) -> Category:
        """Validate and persist a new category, optionally under a parent."""
        cleaned_name = self._normalize_name(name)
        validated_nature = self._validate_nature(nature)
        parent = self._resolve_parent(parent_id)
        resolved_parent_id = parent.id if parent is not None else None
        existing = find_category_by_name(
            self._connection,
            cleaned_name,
            resolved_parent_id,
        )
        if existing is not None:
            if resolved_parent_id is None:
                raise ValueError(
                    f"Category '{cleaned_name}' already exists at the top level."
                )
            raise ValueError(
                f"Category '{cleaned_name}' already exists under "
                f"'{parent.name if parent is not None else ''}'."
            )

        category = Category(
            id=None,
            name=cleaned_name,
            nature=validated_nature,
            parent_id=resolved_parent_id,
        )
        with self._connection:
            category_id = insert_category(self._connection, category)
        return replace(category, id=category_id)

    def get_category(self, category_id: int) -> Category:
        """Return one category or raise when the identifier is missing."""
        self._validate_category_id(category_id)
        category = fetch_category(self._connection, category_id)
        if category is None:
            raise CategoryNotFoundError(
                f"Category {category_id} does not exist."
            )
        return category

    def list_categories(self, *, nature: str | None = None) -> list[Category]:
        """Return active categories, optionally filtered by nature."""
        if nature is not None:
            self._validate_nature(nature)
        return list_category_records(self._connection, nature=nature)

    def _resolve_parent(self, parent_id: int | None) -> Category | None:
        if parent_id is None:
            return None
        if (
            not isinstance(parent_id, int)
            or isinstance(parent_id, bool)
            or parent_id <= 0
        ):
            raise ValueError("Parent category id must be a positive integer.")
        parent = fetch_category(self._connection, parent_id)
        if parent is None:
            raise ValueError("Parent category does not exist.")
        if parent.is_archived:
            raise ValueError("Parent category is archived.")
        return parent

    @staticmethod
    def _validate_category_id(category_id: int) -> None:
        if (
            not isinstance(category_id, int)
            or isinstance(category_id, bool)
            or category_id <= 0
        ):
            raise ValueError("Category id must be a positive integer.")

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
