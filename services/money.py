"""Integer-paise money parsing and formatting helpers."""

import re

_RUPEE_AMOUNT_PATTERN = re.compile(r"^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$")


def parse_rupees_to_paise(text: str) -> int:
    """Parse a positive rupee amount entered by a user into integer paise."""
    if not isinstance(text, str):
        raise ValueError("Amount must be entered as text.")
    cleaned = text.strip().replace(",", "").replace("₹", "").strip()
    if not _RUPEE_AMOUNT_PATTERN.fullmatch(cleaned):
        raise ValueError(
            "Enter a valid positive amount in rupees, for example 150.50."
        )

    rupees_text, _, paise_text = cleaned.partition(".")
    paise = int(rupees_text or "0") * 100 + int(paise_text.ljust(2, "0") or "0")
    if paise <= 0:
        raise ValueError("Amount must be greater than zero.")
    return paise


def format_paise(amount_paise: int) -> str:
    """Format integer paise as a rupee amount for display."""
    value = _validate_paise(amount_paise)
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    return f"{sign}₹{absolute // 100:,}.{absolute % 100:02d}"


def format_paise_input(amount_paise: int) -> str:
    """Format integer paise for pre-filling an amount input field."""
    value = _validate_paise(amount_paise)
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    return f"{sign}{absolute // 100}.{absolute % 100:02d}"


def _validate_paise(amount_paise: int) -> int:
    if not isinstance(amount_paise, int) or isinstance(amount_paise, bool):
        raise ValueError("Amount must be an integer number of paise.")
    return amount_paise
