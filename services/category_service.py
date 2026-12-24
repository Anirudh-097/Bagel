"""Category service layer for Bagel."""

from dataclasses import replace
import sqlite3

from database.category_repository import (
    category_has_children,
    count_category_budgets,
    count_category_transactions,
    delete_category as delete_category_record,
    fetch_category,
    find_category_by_name,
    insert_category,
    list_categories as list_category_records,
    list_child_category_ids,
    update_category as update_category_record,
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
        self._ensure_unique_name(
            cleaned_name,
            parent,
            category_id=None,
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

    def update_category(
        self,
        category_id: int,
        *,
        name: str,
        nature: str,
        parent_id: int | None = None,
    ) -> Category:
        """Validate and persist changes to an existing category."""
        self._validate_category_id(category_id)
        existing = fetch_category(self._connection, category_id)
        if existing is None:
            raise CategoryNotFoundError(
                f"Category {category_id} does not exist."
            )
        cleaned_name = self._normalize_name(name)
        validated_nature = self._validate_nature(nature)
        parent = self._resolve_parent(parent_id, category_id=category_id)
        self._ensure_unique_name(cleaned_name, parent, category_id=category_id)
        updated = Category(
            id=category_id,
            name=cleaned_name,
            nature=validated_nature,
            parent_id=parent.id if parent is not None else None,
            is_archived=existing.is_archived,
        )
        with self._connection:
            if not update_category_record(self._connection, updated):
                raise CategoryNotFoundError(
                    f"Category {category_id} does not exist."
                )
        return updated

    def delete_category(self, category_id: int) -> None:
        """Delete an unused category, refusing to break hierarchy or reports."""
        self._validate_category_id(category_id)
        with self._connection:
            if fetch_category(self._connection, category_id) is None:
                raise CategoryNotFoundError(
                    f"Category {category_id} does not exist."
                )
            if category_has_children(self._connection, category_id):
                raise ValueError(
                    "Cannot delete a category while it has child categories."
                )
            if count_category_transactions(self._connection, category_id) > 0:
                raise ValueError(
                    "Cannot delete a category that is referenced by transactions."
                )
            if count_category_budgets(self._connection, category_id) > 0:
                raise ValueError(
                    "Cannot delete a category that is referenced by budgets."
                )
            if not delete_category_record(self._connection, category_id):
                raise CategoryNotFoundError(
                    f"Category {category_id} does not exist."
                )

    def list_categories(self, *, nature: str | None = None) -> list[Category]:
        """Return active categories, optionally filtered by nature."""
        if nature is not None:
            self._validate_nature(nature)
        return list_category_records(self._connection, nature=nature)

    def list_category_tree(self) -> list[tuple[Category, int]]:
        """Return active categories in depth-first tree order with depths."""
        categories = self.list_categories()
        active_ids = {
            category.id for category in categories if category.id is not None
        }
        children: dict[int | None, list[Category]] = {}
        for category in categories:
            parent_key = (
                category.parent_id
                if category.parent_id in active_ids
                else None
            )
            children.setdefault(parent_key, []).append(category)

        tree: list[tuple[Category, int]] = []
        visited: set[int] = set()

        def append_branch(parent_id: int | None, depth: int) -> None:
            for category in children.get(parent_id, []):
                if category.id is None or category.id in visited:
                    continue
                visited.add(category.id)
                tree.append((category, depth))
                append_branch(category.id, depth + 1)

        append_branch(None, 0)
        for category in categories:
            if category.id is not None and category.id not in visited:
                visited.add(category.id)
                tree.append((category, 0))
                append_branch(category.id, 1)
        return tree

    def list_parent_options(self, category_id: int | None = None) -> list[Category]:
        """Return categories that can be chosen as a parent in tree order."""
        excluded: set[int] = set()
        if category_id is not None:
            self.get_category(category_id)
            excluded = {category_id} | self._descendant_ids(category_id)
        return [
            category
            for category, _ in self.list_category_tree()
            if category.id not in excluded
        ]

    def _descendant_ids(self, category_id: int) -> set[int]:
        descendants: set[int] = set()
        pending = [category_id]
        while pending:
            parent_id = pending.pop()
            for child_id in list_child_category_ids(
                self._connection,
                parent_id,
            ):
                if child_id not in descendants:
                    descendants.add(child_id)
                    pending.append(child_id)
        return descendants

    def _ensure_unique_name(
        self,
        name: str,
        parent: Category | None,
        *,
        category_id: int | None,
    ) -> None:
        existing = find_category_by_name(
            self._connection,
            name,
            parent.id if parent is not None else None,
        )
        if existing is None or existing.id == category_id:
            return
        if parent is None:
            raise ValueError(
                f"Category '{name}' already exists at the top level."
            )
        raise ValueError(
            f"Category '{name}' already exists under '{parent.name}'."
        )

    def _resolve_parent(
        self,
        parent_id: int | None,
        *,
        category_id: int | None = None,
    ) -> Category | None:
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
        if category_id is not None:
            current: Category | None = parent
            visited: set[int] = set()
            while current is not None and current.id is not None:
                if current.id == category_id:
                    raise ValueError(
                        "A category cannot be moved under itself or one of its "
                        "descendants."
                    )
                if current.id in visited:
                    break
                visited.add(current.id)
                if current.parent_id is None:
                    break
                current = fetch_category(self._connection, current.parent_id)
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
