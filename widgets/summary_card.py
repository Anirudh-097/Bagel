"""Summary card widget for dashboard metrics."""

from textual.widgets import Static

CARD_TONES = frozenset({"neutral", "positive", "warning", "negative"})
_TONE_CLASSES = tuple(f"summary-card-{tone}" for tone in CARD_TONES)


class SummaryCard(Static):
    """A compact card showing one dashboard metric, label and value."""

    def __init__(
        self,
        label: str,
        *,
        value: str = "₹0.00",
        tone: str = "neutral",
        id: str | None = None,
    ) -> None:
        if not isinstance(label, str) or not label.strip():
            raise ValueError("Summary card label must not be empty.")
        self._validate_value(value)
        self._validate_tone(tone)
        self._label = label
        self._value = value
        self._tone = tone
        classes = f"summary-card summary-card-{tone}"
        super().__init__(
            self._content_text(),
            id=id,
            classes=classes,
        )

    @property
    def label(self) -> str:
        """Return the card's label."""
        return self._label

    @property
    def value(self) -> str:
        """Return the formatted metric value."""
        return self._value

    @property
    def tone(self) -> str:
        """Return the semantic tone used for styling."""
        return self._tone

    def set_summary(
        self,
        value: str,
        *,
        tone: str = "neutral",
        label: str | None = None,
    ) -> None:
        """Update the displayed metric and its semantic tone."""
        self._validate_value(value)
        self._validate_tone(tone)
        if label is not None:
            if not isinstance(label, str) or not label.strip():
                raise ValueError("Summary card label must not be empty.")
            self._label = label
        self._value = value
        self._tone = tone
        for class_name in _TONE_CLASSES:
            self.remove_class(class_name)
        self.add_class(f"summary-card-{tone}")
        self.update(self._content_text())

    def _content_text(self) -> str:
        return f"{self._label}\n{self._value}"

    @staticmethod
    def _validate_value(value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Summary card value must not be empty.")

    @staticmethod
    def _validate_tone(tone: str) -> None:
        if tone not in CARD_TONES:
            raise ValueError(
                "Summary card tone must be one of: "
                f"{', '.join(sorted(CARD_TONES))}."
            )
