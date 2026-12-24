"""Tests for integer-paise money parsing and formatting."""

import pytest

from services.money import format_paise, format_paise_input, parse_rupees_to_paise


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("150.50", 15050),
        ("150", 15000),
        ("0.05", 5),
        ("0.5", 50),
        (" .99 ", 99),
        ("1,234.56", 123456),
        ("₹99.99", 9999),
    ],
)
def test_parse_rupees_to_paise(text: str, expected: int) -> None:
    assert parse_rupees_to_paise(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", "   ", "0", "0.00", "-10", "12.345", "abc", "1.2.3", "NaN", "1e3"],
)
def test_parse_rupees_to_paise_rejects_invalid_amounts(text: str) -> None:
    with pytest.raises(ValueError):
        parse_rupees_to_paise(text)


@pytest.mark.parametrize(
    ("paise", "expected"),
    [
        (15050, "₹150.50"),
        (5, "₹0.05"),
        (0, "₹0.00"),
        (123456789, "₹1,234,567.89"),
    ],
)
def test_format_paise(paise: int, expected: str) -> None:
    assert format_paise(paise) == expected


def test_format_paise_rejects_non_integer_values() -> None:
    with pytest.raises(ValueError):
        format_paise(12.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        format_paise(True)


@pytest.mark.parametrize(
    ("paise", "expected"),
    [(15050, "150.50"), (5, "0.05"), (123456789, "1234567.89")],
)
def test_format_paise_input(paise: int, expected: str) -> None:
    assert format_paise_input(paise) == expected
