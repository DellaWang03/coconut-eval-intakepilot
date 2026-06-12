# IntakePilot

IntakePilot is a Tkinter desktop tool that helps operations teams plan and execute client file archival. It scans an inbox directory, matches files to a client roster, and assigns an actionable status to each file so operators can filter and act directly.

## Statuses

Each scanned file receives exactly one status (priority order):

| Status | Meaning |
|--------|---------|
| `bad_name` | Filename doesn't match `CODE_YYYYMMDD_type.ext` |
| `unknown_client` | Client code not found in roster |
| `conflict` | Target archive path already has a file (takes priority over expired) |
| `expired` | Received date is more than 30 days ago |
| `ready` | Eligible for archival — no issues |

## Features

- **Filterable status** — sidebar lets you filter by client, document type, or status (including `conflict` and `expired`)
- **Empty filter = empty table** — no filter criteria means no rows shown
- **Dry-run** — preview moves without writing to disk
- **Execute** — move only `ready` files; never overwrites existing archive entries
- **Manifest CSV** — export scan results with status column for audit

## Local Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Running the GUI

```bash
intakepilot
# or
python -m intakepilot
```

Use the left panel to select inbox folder, clients CSV, and archive directory, then click **Refresh**. Select filters and click **Apply Filter** to show matching files. Use **Dry Run** or **Execute Archive** to process.

The GUI requires a Python build with Tk support. The CLI and tests do not open a Tk window.

## Legacy CLI Mode

```bash
intakepilot --cli sample_data/inbox sample_data/clients.csv
```

## Running Tests

```bash
pytest
```

Tests cover: status priority (conflict > expired), empty filter returning empty, filtering by status, build_archive_plan only including `ready`, dry-run safety, execute with no-overwrite, manifest CSV column order and status values.
