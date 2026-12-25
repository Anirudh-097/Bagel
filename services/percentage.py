"""Integer basis-point percentage parsing and formatting helpers."""

import re

_PERCENTAGE_PATTERN = re.compile(r"^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$")


def parse_percentage_to_bps(text: str) -> int:
    """Parse a positive percentage (0-100) into integer basis points."""
    if not isinstance(text, str):
        raise ValueError("Percentage must be entered as text.")
    cleaned = text.strip().replace("%", "").strip()
    if not _PERCENTAGE_PATTERN.fullmatch(cleaned):
        raise ValueError(
            "Enter a valid percentage between 0 and 100, for example 12.5."
        )
    whole_text, _, fraction_text = cleaned.partition(".")
    bps = int(whole_text or "0") * 100 + int(fraction_text.ljust(2, "0") or "0")
    if bps <= 0 or bps > 10000:
        raise ValueError("Percentage must be greater than 0 and at most 100.")
    return bps


def format_percentage_bps(percentage_bps: int) -> str:
    """Format integer basis points as a percentage display string."""
    if (
        not isinstance(percentage_bps, int)
        or isinstance(percentage_bps, bool)
        or percentage_bps < 0
    ):
        raise ValueError("Percentage must be a non-negative integer in basis points.")
    whole, fraction = divmod(percentage_bps, 100)
    if fraction == 0:
        return f"{whole}%"
    if fraction % 10 == 0:
        return f"{whole}.{fraction // 10}%"
    return f"{whole}.{fraction:02d}%"


def format_percentage_bps_input(percentage_bps: int) -> str:
    """Format integer basis points for pre-filling a percentage input field."""
    return format_percentage_bps(percentage_bps).removesuffix("%")
