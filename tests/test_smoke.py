"""Smoke tests for the application entry point."""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_main_starts_successfully() -> None:
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "main.py")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Bagel" in result.stdout
