# rail-climate-resilience

Climate-risk screening for a railway line, built on open data. The line is split into
1 km segments, and each part of the project writes files keyed on the same segment IDs.

| Folder | What it does |
| --- | --- |
| `tree_risk/` | Where trees can fall onto the line (forest data and canopy height) |
| `weather/` | Weather forecast and alerts per segment |
| `dashboard/` | Map and alerts in one screen |

Each folder has its own `README.md` with its entry script, options, data sources and
outputs. To deploy the dashboard with Docker, see
[dashboard/README.md](dashboard/README.md#run-with-docker).

## Setup and run

You need Python 3.12 or newer. Run every command from the repo root (the folder with this
README). There are two ways to set up the same environment. Pick one.

### Option A: with uv (recommended)

[uv](https://docs.astral.sh/uv/getting-started/installation/) creates the environment
and installs the exact versions from `uv.lock` in one step.

```bash
uv sync   # everything: dashboard, analysis and dev tools
```

The packages come in three sets: the dashboard's own (the main list in
`pyproject.toml`), the `analysis` group (tree-fall layer, weather engine and report
figures) and the `dev` group (pytest, ruff, ty, type stubs). `uv sync` and `uv run`
install all three. The Docker image installs only the dashboard's set.

Run a script with `uv run`, which uses the project environment automatically, no
activation needed:

```bash
uv run python <folder>/<script>.py
```

### Option B: without uv (plain Python and pip)

`requirements.txt` lists the same pinned versions as `uv.lock`, so you get the same
environment with only the tools that come with Python.

1. Check your Python version (must be 3.12 or newer):

   ```bash
   python3 --version        # Windows: py --version
   ```

2. Create a virtual environment in the repo root (once):

   ```bash
   python3 -m venv .venv    # Windows: py -m venv .venv
   ```

3. Activate it (every time you open a new terminal):

   ```bash
   source .venv/bin/activate        # Linux / macOS
   .venv\Scripts\activate           # Windows (PowerShell or cmd)
   ```

   Your prompt now starts with `(.venv)`.

4. Install the packages (once, and again whenever `requirements.txt` changes):

   ```bash
   pip install -r requirements.txt
   ```

5. Run a script:

   ```bash
   python <folder>/<script>.py
   ```

6. When you are done, leave the environment with `deactivate`.

If you need a new package, don't `pip install` it on your own: ask someone with uv to add
it (see [Changing dependencies](#changing-dependencies)), then pull and rerun step 4.
Otherwise the package is missing for everyone else.

## Development

With uv (`uv sync` first):

```bash
uv run pytest            # all tests (dashboard, tree_risk, weather)
uv run pytest dashboard  # one part only
uv run ruff check .      # lint
uv run ruff format .     # format
uv run ty check          # type check
```

Every part has its own `config.py` and uses flat imports. Each part's
`tests/conftest.py` makes its own modules win before its test files are imported, so
one pytest run can test all parts.

Without uv, the dev tools are not in `requirements.txt`. Install them into the activated
environment with `pip install pytest ruff ty`, then run the same commands without `uv run`.

## Changing dependencies

Add or remove packages with uv, then regenerate `requirements.txt` for people without uv:

```bash
uv add <package>          # dashboard, or: uv add --group analysis / --dev <package>
uv export --no-dev --no-hashes --format requirements-txt -o requirements.txt
```

Commit `pyproject.toml`, `uv.lock` and `requirements.txt` together.
