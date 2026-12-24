# Bagel

A local-first terminal expense tracker.

## Virtual environment setup

Bagel targets Python 3.12 or newer. The repository pins the interpreter in
`.python-version`.

### Using uv (recommended)

[uv](https://docs.astral.sh/uv/) manages the virtual environment and locked
dependencies:

```bash
uv sync
```

This creates `.venv` and installs the dependencies from `uv.lock`. Run tools
without activating the environment using `uv run <command>`, or activate it as
shown below.

### Using Python's built-in venv

```bash
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

Dependencies can then be installed into the active environment with `uv pip
install -r requirements.txt` once a requirements file is available.
