# Bagel

Bagel is a beginner-friendly, keyboard-driven personal finance manager for the
terminal. It is built with Python, Textual and SQLite, and keeps all data
local.

## Project purpose

Bagel helps one person manage their money from the terminal:

- Record income, expenses and transfers.
- Organise transactions with hierarchical categories classified as `must`,
  `need` or `want`.
- Set monthly budgets and savings targets.
- Review balances, spending trends and category breakdowns.
- Export and back up local data.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) for dependency management (recommended)

## Installation

From the project root, install the locked dependencies:

```bash
uv sync
```

`uv sync` creates a `.venv` virtual environment and installs the runtime and
development dependencies listed in `pyproject.toml`.

### Using Python's built-in venv

If you prefer to create the environment yourself:

```bash
python -m venv .venv
```

Activate it:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

Then install the dependencies into the active environment:

```bash
uv pip install --group dev -r pyproject.toml
```

## Running Bagel

```bash
uv run python main.py
```

Or, with the virtual environment activated:

```bash
python main.py
```

This launches the Bagel terminal interface.

Bagel creates and seeds its local database automatically on first launch.

## Using transactions

1. Press `2` or select **Transactions** in the navigation bar.
2. Press `A` (or choose **+ Add**) to record an expense or income. Amounts
   are entered in rupees, such as `150.50`, and stored as integer paise.
3. Select a row and press `E` to edit it, or press `D` to delete it after
   confirming the prompt.
4. Use the filter bar to narrow the history by date range, type or
   category. Press **Apply** (or Enter in a date field) to filter and
   **Clear** to show every transaction again.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `1` | Open Dashboard |
| `2` | Open Transactions |
| `3` | Open Budgets |
| `4` | Open Categories |
| `A` | Add transaction on the Transactions screen |
| `E` | Edit the selected transaction |
| `D` | Delete the selected transaction after confirmation |
| `?` | Open or close the help view |
| `Esc` | Close the help view or cancel a dialog |
| `q` | Quit Bagel |

## Running tests

```bash
uv run pytest
```

## Database

Bagel creates and seeds `data/bagel.db` automatically when the application
starts, including the starter Cash account and default categories. Database
files live in `data/` and are ignored by Git.

To create and seed the default database without launching the interface, run:

```bash
uv run python -m database.seed
```

## Project structure

```text
main.py          application entry point
database/        SQLite connection, schema and seed data
models/          domain models
services/        business logic
screens/         Textual screens
widgets/         reusable Textual widgets
tests/           automated tests
data/            local database files (not committed)
```
