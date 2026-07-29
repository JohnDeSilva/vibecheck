# Audio Organizer — Agent Guide

## Project overview

A **Python + PySide6** desktop GUI for macOS that manages background music and sound effects inside a unified library folder structure.

It extracts existing metadata (mutagen), analyzes audio (librosa, essentia, YAMNet-onnx) to predict genre/mood for music or category/type for SFX, tracks which files have been used in which projects, and provides playback + waveform visualization.

## Key decisions (do not re-ask)

- **Language**: Python 3.11+
- **Package manager**: `uv` (not pip, not poetry, not conda)
- **GUI**: PySide6 (not tkinter, not Dear PyGui, not web-based)
- **Database**: SQLAlchemy 2.0 ORM + Alembic migrations (SQLite backend)
- **Metadata**: mutagen
- **Audio features**: librosa + soundfile
- **Music classification**: essentia (offline pre-trained models)
- **SFX classification**: YAMNet via onnxruntime + librosa heuristic fallback
- **Waveform**: pyqtgraph
- **Trash**: Send2Trash
- **Type checking**: mypy --strict (zero exceptions)
- **Linting**: ruff (Python), yamllint (YAML), shellcheck (shell)
- **Logging**: loguru
- **Pre-commit**: pre-commit hooks enforce all lints, tests, and conventional commit format
- **Testing**: pytest + pytest-qt
- **Libraries**: unified — music files reside at the library root and sound effects (SFX) reside inside a `sfx/` subfolder, sharing a single `.config/catalog.db` database, configuration files, and log outputs in the local `.config/` folder
- **File storage**: original filenames preserved, immutable paths after import
- **Paths in DB**: relative to library root, resolved at runtime
- **Library setup**: scans existing files in-place (no copy on initial setup)
- **Import**: copies new music files to library root and SFX to `sfx/` subfolder; dedup by SHA-256 checksum
- **Formats**: mp3, wav, aif, aiff, flac, aac, m4a, mp4 (experimental)
- **Usage tracking**: manual — right-click "Mark as used" with project/role/date/notes
- **Source tracking**: `source_library` field on every file (Artlist, Epidemic Sound, etc.)
- **Export to Premiere**: no export folder; user drags from app directly or uses Media Browser
- **SFX classification**: auto-predict, but user must confirm in a review step (status = 'needs_review')

## Architecture

```
src/vibecheck/
├── __main__.py         # python -m entry
├── main.py             # QApplication + library init + prefs
├── app.py              # MainWindow (layout, menus, signals)
├── session.py          # SessionFactory provider (dependency injection)
├── dialogs/            # welcome_dialog, mark_used_dialog, settings_dialog, review_sfx_dialog
├── widgets/            # UI panels (library_view, metadata_panel, analysis_panel,
│                       #   sfx_metadata_panel, sfx_analysis_panel, usage_panel,
│                       #   playback_bar, waveform_widget)
├── alembic/            # Embedded Alembic migration data
│   ├── alembic.ini
│   ├── env.py
│   └── versions/
├── database/           # DB engine + Alembic runner (auto-migrate on open)
│   ├── engine.py
│   └── migrations.py
├── models/             # SQLAlchemy ORM models, repositories
│   ├── base.py, audio_file.py, usage_entry.py,
│   ├── metadata_tag.py, analysis_result.py,
│   ├── sfx_metadata.py, sfx_analysis.py,
│   └── repositories.py
├── workers/            # QThread workers (scanner, importer, analyzer, sfx_analyzer)
├── analyzers/          # metadata.py (mutagen), features.py (librosa),
│                       #   music_classifier.py (essentia), sfx_classifier.py (YAMNet + heuristics)
└── utils/              # logger.py, paths.py, trash.py, categories.py
```

All widgets live in `widgets/`. All dialogs in `dialogs/`. Workers in `workers/`. Never put UI code in `models/` or `analyzers/`.

## Database

### Unified library schema tables: audio_files, metadata_tags, analysis_results, sfx_metadata, sfx_analysis, usage_entries, library_metadata

All tables exist in the same unified SQLite database catalog.db. Models in `models/` as SQLAlchemy `DeclarativeBase` subclasses.

SQLAlchemy 2.0 ORM with `mapped_column` and declarative models. Alembic for migrations.

Migrations auto-run on library open (`alembic upgrade head`).

Session lifecycle managed via dependency injection through `session.py`.

## Coding standards

### Must do
- **Every function/method fully type-annotated** — no bare `def foo()` without return type and parameter types
- **`mypy --strict` must pass** with no `# type: ignore` unless absolutely unavoidable (document why)
- **No `Any`** — use `Protocol`, `TypeVar`, `overload`, or explicit unions
- **`pathlib.Path`** for all filesystem operations — never `os.path` or bare strings
- **`Final`** for module-level constants
- **Properties** over getter/setter methods
- **Signals** for thread-to-UI communication; workers never touch widgets directly
- **Context managers** for database connections
- **Dependency injection** for all services — no globals, no singletons

### Variable naming — full descriptive names only
- **No single-letter variables** — not even in loops
- Variables must be self-documenting

```python
# Good
for file_index in range(file_count):
    current_file_path = file_list[file_index]

# Bad
for i in range(n):
    f = files[i]
```

### Function design
- Single responsibility per function
- Name describes **what** it does, not how

```python
# Good
def compute_sha256_checksum(file_path: Path) -> str: ...

# Bad
def process(file_path: Path) -> str: ...
```

### File size limits
- Keep files under **500 lines** when possible
- Extract into new modules when exceeded

### Logging (loguru)
- Every module gets a logger
- `debug` — detailed diagnostics
- `info` — normal operational messages
- `warning` — recoverable issues
- `error` — operation failures

### Imports — absolute only, no `__all__`
1. Standard library
2. Third-party
3. Local

Groups separated by a blank line. **No relative imports**. **No `__all__`** in `__init__.py`.

```python
from pathlib import Path
from typing import Final, Protocol

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from vibecheck.models.audio_file import AudioFile
```

### Naming conventions

| Element | Convention | Example |
|---|---|---|
| Modules | `snake_case` | `library_view.py` |
| Classes | `PascalCase` | `LibraryView`, `AudioFile` |
| Functions/methods | `snake_case` | `get_file_by_path()` |
| Variables | `snake_case` (full words) | `file_path`, `analysis_results` |
| Constants | `SCREAMING_SNAKE` | `VALID_FORMATS` |
| Private | `_prefix` | `_connect_signals()` |
| Qt signals | `camelCase` | `analysisComplete`, `progressUpdated` |

### Qt conventions
- Widgets inherit from `QWidget` (or Qt base class)
- `setup_ui()` in `__init__` for layout
- `_connect_signals()` for signal/slot wiring
- Workers: use `QObject.moveToThread()` pattern or `QRunnable`
- Never block the GUI thread — use workers for file I/O, analysis, scanning

## Tests

### Required per file
- `test_smoke.py` — app imports, DB init + migration, schema integrity, Alembic accessibility
- `test_audio_file_model.py` — AudioFile ORM CRUD, constraints, cascade, status transitions
- `test_usage_entry_model.py` — UsageEntry CRUD, relationship cascade, queries by file/project
- `test_repositories.py` — repository methods with mocked sessions
- `test_metadata.py` — mutagen reads tags correctly for all supported formats
- `test_features.py` — librosa on known-frequency sine wave, verify expected output
- `test_music_classifier.py` — essentia model loads and predicts (skip if model unavailable)
- `test_sfx_classifier.py` — heuristic fallback yields correct categories; YAMNet returns expected struct
- `test_widgets.py` — pytest-qt: sidebar click emits correct filter, panels populate, dialogs submit

### TDD workflow
1. Write/update tests first (they fail — red)
2. Write minimal application code to pass (green)
3. Refactor while keeping tests green
4. Commit with conventional commit message

Pre-emptively update tests before modifying application code.

### Test standards
- **Isolated**: No shared state, no network, no real filesystem/DB. Use mocks for external deps.
- **Repeatable**: Deterministic — fixed seeds, no wall-clock dependency.
- **Behavior-driven**: Test what code does, not how. Should not break on refactoring internals.
- **Fast**: Unit tests execute in milliseconds. Full suite under 30 seconds.
- **Descriptive names**: Test name must convey scenario and failure meaning.

```python
def test_importing_file_with_existing_checksum_skips_duplicate() -> None: ...
```

### Fixtures in conftest.py
- `tmp_library(tmp_path, library_type)` — temp dir with in-memory SQLAlchemy session
- `test_wav(tmp_path, duration, frequency)` — synthetic WAV file at known frequency
- `test_mp3(tmp_path, tags_dict)` — synthetic MP3 with ID3 tags
- `mock_session` — SQLAlchemy session backed by `sqlite:///:memory:`
- `qtbot` — from pytest-qt

### Running

```bash
uv run pytest                          # all tests
uv run pytest --cov src/               # with coverage
uv run pytest tests/test_widgets.py    # specific file
```

## Commands

```bash
uv sync                          # install deps + create venv
uv run pre-commit install        # install git hooks
uv run pre-commit run --all      # run all hooks against all files
uv run mypy src/                 # type check
uv run ruff check src/           # lint
uv run ruff format src/ --check  # formatting check
uv run yamllint .                # lint YAML files
uv run pytest --cov src/         # test + coverage
uv run python -m vibecheck # launch the app
uv add <package>                 # add a dependency
```

## What NOT to do

- Do not add a web framework (Flask, FastAPI, etc.)
- Do not use `tkinter`, `Dear PyGui`, `PyQt5` — only `PySide6`
- Do not use `os.path` — use `pathlib.Path`
- Do not use bare `subprocess` for audio analysis — use librosa/essentia
- Do not add cloud APIs for classification — everything is offline
- Do not create circular dependencies between widgets and models
- Do not modify `pyproject.toml` without adding the corresponding `uv add` command
- Keep README.md user-focused — do not add developer/implementation details there; put those in AGENTS.md
- Do not skip tests for new code
- Do not use `# type: ignore` to silence mypy without a comment explaining why
- Do not use relative imports
- Do not use `__all__` in `__init__.py`

## Key data flows

### Import pipeline
```
User drags files → scanner (QThread) discovers + checksums
  → importer (QThread) copies + inserts
    → analyzer (QThread) metadata + classify
      → signal: analysisComplete(file_id)
        → UI refreshes table row
```

### SFX review pipeline
```
SFX analyzer sets status = 'needs_review'
  → Sidebar shows unclassified count
    → User opens review dialog
      → User confirms category
        → UPDATE status = 'analysis_done'
          → Table row updates
```

### Usage flow
```
Right-click → mark_used_dialog
  → INSERT usage_entries
    → UPDATE audio_files SET used = 1
      → Refresh table ✓ column + usage_panel
```

## CI/CD and releases

### Branching strategy
- `beta` → beta pre-releases (e.g. `0.1.0b1`)
- `rc` → release candidate pre-releases (e.g. `0.1.0rc1`)
- `main` → stable releases (e.g. `0.1.0`)

### Release workflow (`.github/workflows/release.yml`)
1. Push to `beta`/`rc`/`main` triggers the release action
2. **Lint + test** run first
3. **Commitizen** bumps version (`cz bump --prerelease {beta,rc,}`) and commits + tags
4. **macOS build**: PyInstaller → `.app` → `.dmg` (macos-latest runner)
5. **Linux build**: PyInstaller → `.AppImage` (ubuntu-latest runner)
6. **GitHub Release** created with artifacts, auto-generated changelog, and prerelease flag

### CI workflow (`.github/workflows/ci.yml`)
- Runs on push to non-release branches and PRs
- Lint (ruff format, ruff check, mypy) on ubuntu
- pytest tests on ubuntu-latest only (with coverage)

### Release workflow (`.github/workflows/release.yml`)
- Lint + pytest on ubuntu-latest
- macOS job builds the .app with PyInstaller, then validates:
  - .app bundle structure (Info.plist, executable, Alembic data)
  - Launches the bundled executable in offscreen mode
  - Creates .dmg package
- Linux job builds .AppImage
- GitHub Release created with both artifacts and auto-generated changelog

### Dependabot (`.github/dependabot.yml`)
- Weekly checks for pip and GitHub Actions dependency updates
- Labels PRs with `dependencies` and `automated`

## In-app update strategy

### `src/vibecheck/utils/updater.py`

- Fetches releases from `https://api.github.com/repos/vibecheck/vibecheck/releases`
- Filters by current channel (beta/rc/stable derived from version string)
- On macOS: downloads `.dmg`, mounts it, replaces `.app` in `/Applications`
- On Linux: downloads `.AppImage`, replaces file in `~/.local/bin/`
- Preserves `~/.vibecheck/` (settings, models) and user library folders + DBs
- Opt-in: user clicks "Download & Install" confirmation dialog
- App relaunches after successful update

## Dependencies

Current (from pyproject.toml):
- PySide6, mutagen, librosa, essentia, soundfile, pyqtgraph, Send2Trash, onnxruntime, numpy, SQLAlchemy, alembic, loguru

Dev: pytest, pytest-qt, pytest-cov, pytest-mock, mypy, ruff, pre-commit, yamllint, commitizen
Build: pyinstaller

Do not add dependencies without discussion. Prefer stdlib solutions when feasible.
