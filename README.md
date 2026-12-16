# Climate Risk Screening for the Vilnius-Klaipėda Railway

[![Build and deploy](https://github.com/trainers-eciu/rail-climate-resilience/actions/workflows/deploy.yaml/badge.svg)](https://github.com/trainers-eciu/rail-climate-resilience/actions/workflows/deploy.yaml)
[![License: MIT](https://img.shields.io/badge/License-MIT-brightgreen.svg)](LICENSE)
[![Status](https://img.shields.io/badge/Status-Complete-success.svg)](#results)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B.svg?logo=streamlit&logoColor=white)](https://streamlit.io)
[![uv](https://img.shields.io/badge/uv-managed-DE5FE9.svg?logo=uv&logoColor=white)](https://github.com/astral-sh/uv)

Where can falling trees cut the overhead wires of the 376 km Vilnius-Klaipėda railway,
and when do storms and heat put the line at risk? This project screens the line in 1 km
segments with open data only: OpenStreetMap forest, a 1 m canopy-height map and a free
weather forecast. A decision-support dashboard combines both into priorities per stretch
and flags stretches the diagnostic train will not inspect in time.

![The dashboard before the July 2024 storm, in the replay of its real forecast](media/dashboard.png)

## Results

| Question | Result |
| --- | --- |
| Where can trees reach the overhead wires? | On 11.96-12.03 km of the line (about 3.2 %, in 142 of the 377 segments). They can reach the track on 17.57-17.79 km. The range comes from varying the minimum tree height and distance |
| Do forest maps find that risk? | Only about half: 77 of the 142 segments lie outside the 10 m forest buffer. The trees there are belts along the track that OpenStreetMap does not map as forest, so only the canopy data sees them |
| How close is forest to the track? | Within 6 m on 5.1 km (Zone 1) and 6-10 m on 26.1 km (Zone 2). The other 345.3 km are outside the 10 m buffer, which does not mean safe |
| Would the alerts have warned of the July 2024 storm? | Yes for most of the line: 91 % of the wind and 94 % of the rain hits were warned at least 24 h ahead (median 42 h). Wind near the coast on the first day was missed at two of the 18 points |
| Would they have warned of the June-July 2026 heatwave? | Yes, every time: each day that reached 30°C at a forecast point had an alert 30-58 h (1-2.5 days) before the heat began. No hot day was missed |
| How hot do the rails get? | An estimate of about 16°C ± 3°C above air in full sun. In the 2026 heatwave the estimate peaked at 47.8°C, close to the 50°C speed-restriction rule (a team assumption) |

Tree results come from the run on the OpenStreetMap snapshot of 2026-12-07
([tree_risk/output/](tree_risk/output/)). They are a screening: every flagged stretch
needs a field check. Weather results count each forecast point once and are checked
against the model's own short-range forecast and the independent ERA5 reanalysis
([weather/snapshots/](weather/snapshots/)). The rail model is checked against published
figures in [weather/CALIBRATION.md](weather/CALIBRATION.md).

![Tree-fall risk screening along the line](tree_risk/output/corridor_forest_risk_map.png)

## How it works

Three parts that meet only in shared files, keyed on the same 1 km segment IDs:

```mermaid
flowchart LR
    osm["OpenStreetMap<br/>canopy height"] --> tree["tree_risk/"]
    meteo["Open-Meteo<br/>forecast"] --> weather["weather/"]
    tree -- "segments, hotspots,<br/>assets" --> dash["dashboard/"]
    weather -- "alerts, forecast,<br/>points" --> dash
```

| Folder | What it does |
| --- | --- |
| [`tree_risk/`](tree_risk/README.md) | Forest zones from OpenStreetMap and "can a tree reach the wires or the track" from canopy height, per segment, with the worst stretches named by nearby stations |
| [`weather/`](weather/README.md) | 72 h alerts for heat, rail temperature, wind and rain at 18 points along the line, plus replays of past events to measure how far ahead they warn |
| [`dashboard/`](dashboard/README.md) | Streamlit map and action lists: Act now, Prepare or Watch per stretch, and an inspection list for stretches hit since the last diagnostic train run |

The dashboard ships with three scenarios: a simulated local storm and replays of the
July 2024 storm and the June-July 2026 heatwave. Each can be viewed before, during and
after the event. Its sensors (wind, rail temperature, culvert water level) and the
diagnostic train log are simulated, and the screen labels them so.

## Quick start

```bash
uv sync                                # install everything (see Setup and run)
uv run streamlit run dashboard/app.py  # dashboard on http://localhost:8501
```

Or in Docker: `docker compose up -d --build` (see
[dashboard/README.md](dashboard/README.md#run-with-docker)). Each folder's README lists
its entry script, options, data sources and outputs.

## Setup and run

You need Python 3.12 or newer. Run every command from the repo root (the folder with this
README). There are two ways to set up the same environment. Pick one.

### Option A: with uv (recommended)

[uv](https://docs.astral.sh/uv/getting-started/installation/) creates the environment
and installs the exact versions from `uv.lock` in one step.

```bash
uv sync  # everything: dashboard, analysis and dev tools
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
   python3 --version  # Windows: py --version
   ```

2. Create a virtual environment in the repo root (once):

   ```bash
   python3 -m venv .venv  # Windows: py -m venv .venv
   ```

3. Activate it (every time you open a new terminal):

   ```bash
   source .venv/bin/activate  # Linux / macOS
   .venv\Scripts\activate     # Windows (PowerShell or cmd)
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

### Continuous deployment

Every push to `main` runs a GitHub Actions workflow
([.github/workflows/deploy.yaml](.github/workflows/deploy.yaml)): it runs the tests, lint,
format and type checks, builds the dashboard's Docker image, pushes it to the GitHub
Container Registry and deploys it to a server, which runs the new image. If any check
fails, nothing is deployed.

## Changing dependencies

Add or remove packages with uv, then regenerate `requirements.txt` for people without uv:

```bash
uv add <package>  # dashboard, or: uv add --group analysis / --dev <package>
uv export --no-dev --no-hashes --format requirements-txt -o requirements.txt
```

Commit `pyproject.toml`, `uv.lock` and `requirements.txt` together.

## Data sources

| Data | Source | Licence |
| --- | --- | --- |
| Railway, forest, level crossings, substations | OpenStreetMap (Geofabrik extract) | ODbL 1.0, © OpenStreetMap contributors |
| Canopy height | Meta / WRI High Resolution Canopy Height Maps v1 | CC BY 4.0 |
| Weather forecast, past forecasts, ERA5 reanalysis | Open-Meteo (ICON model, ERA5 from Copernicus) | CC BY 4.0 |
| Alert thresholds | Lithuanian Hydrometeorological Service (LHMT) official criteria | - |

## Assumptions and limits

- Tree results are a screening. OpenStreetMap forest edges are rough, the canopy imagery is
  mostly from 2009-2020 (before recent clearing) and has metre-level errors.
- The contact wire height of 5.5 m and the 50°C rail rule are team assumptions.
- Rail temperatures are model estimates with about ± 3°C, not measurements.
- The dashboard's sensors and diagnostic train log are simulated. The train interval of
  about two weeks is a stated assumption.
- Only one of the two tracks is modelled, and OpenStreetMap tags only a few traction
  substations.
