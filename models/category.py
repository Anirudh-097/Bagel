"""Category domain model."""

from dataclasses import dataclass

NATURES = frozenset({"must", "need", "want"})


@dataclass(frozen=True, slots=True)
class Category:
    id: int | None
    name: str
    nature: str
    parent_id: int | None = None
    is_archived: bool = False

    def __post_init__(self) -> None:
        if self.id is not None and (
            not isinstance(self.id, int) or isinstance(self.id, bool) or self.id <= 0
        ):
            raise ValueError("Category id must be a positive integer or None.")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Category name must not be empty.")
        if self.nature not in NATURES:
            raise ValueError(
                f"Category nature must be one of: {', '.join(sorted(NATURES))}."
            )
        if self.parent_id is not None and (
            not isinstance(self.parent_id, int)
            or isinstance(self.parent_id, bool)
            or self.parent_id <= 0
        ):
            raise ValueError("Parent category id must be a positive integer or None.")
        if self.parent_id is not None and self.parent_id == self.id:
            raise ValueError("A category cannot be its own parent.")
        if not isinstance(self.is_archived, bool):
            raise ValueError("is_archived must be a boolean.")
