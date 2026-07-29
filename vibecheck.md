# Vibecheck — Full Plan

## Overview

A **Python + PySide6** desktop GUI for macOS that manages separate libraries of background music and sound effects for video editors. It extracts existing metadata, analyzes files for genre/mood/tempo (music) or category/type (SFX), tracks usage in video projects, and provides playback + waveform visualization.

Primary user workflow: open the app, search/filter to find the right audio, drag directly into Adobe Premiere Pro.

---

## Tech stack

| Component | Choice |
|---|---|
| Language | Python 3.11+ |
| Package manager | **uv** |
| GUI | **PySide6** (Qt6 for Python) |
| Database | **SQLAlchemy** ORM + **Alembic** migrations (SQLite backend) |
| Metadata | **mutagen** (ID3, RIFF, AIFF, FLAC, MP4 tags) |
| Audio features | **librosa** + **soundfile** |
| Music classification | **essentia** (pre-trained genre/mood models) |
| SFX classification | **YAMNet via onnxruntime** + librosa heuristic fallback |
| Waveform | **pyqtgraph** |
| Trash support | **Send2Trash** |
| Type checking | **mypy --strict** |
| Linting | **ruff** (Python), **yamllint**, **shellcheck** |
| Testing | **pytest** + **pytest-qt** + **pytest-mock** |
| Pre-commit | **pre-commit** hooks (lint, typecheck, format, commit-msg) |
| Logging | **loguru** (debug/info/warning/error) |

---

## Library model — unified

Music and sound effects share a single library folder structure, database catalog, and configuration file.

```
Library Root
~/Music/Vibecheck Library/
├── .config/
│   ├── sfx_categories.toml     # SFX taxonomy configuration
│   ├── catalog.db              # Unified database catalog.db
│   └── logs/
│       └── vibecheck.log       # Local library logs
├── sfx/                        # Sound Effects subfolder
│   ├── explosion.wav
│   └── footstep.aif
├── track.mp3                   # Music files (at root)
└── song.wav
```

### Switching libraries

- `File → Open Library` — pick any folder containing a vibecheck database
- `File → Recent Libraries` — last 5 opened libraries
- `prefs.toml` stores paths to recently opened libraries

---

## Format support

| Extension | Metadata (mutagen) | Analysis |
|---|---|---|
| `.mp3` | ID3 tags | librosa via audioread |
| `.wav` | RIFF chunks | soundfile |
| `.aif` / `.aiff` | AIFF tags | soundfile |
| `.flac` | FLAC tags | soundfile |
| `.aac` / `.m4a` | MP4 tags | librosa via audioread |
| `.mp4` | MP4 tags | ffmpeg extraction (experimental, skip if unavailable) |

---

## Storage rules

| Rule | Detail |
|---|---|
| **Structure** | Music files reside in the library root. Sound effects (SFX) reside inside a `sfx/` subfolder. |
| **Original names** | Filenames preserved on import. Collisions auto-suffixed at import time only. |
| **Immutable paths** | File is never renamed or moved after cataloging. |
| **In-place catalog** | Initial library setup scans existing files without moving them. |
| **Relative paths** | Stored as relative path (e.g. `"track.mp3"` or `"sfx/explosion.wav"`), resolved at runtime as `{library_root}/{path}`. |

---

## Database — SQLAlchemy ORM + Alembic

### Approach

- **SQLAlchemy 2.0** ORM with `mapped_column` and declarative models
- **Alembic** for all schema migrations (no manual DDL)
- SQLite backend via `sqlite+aiosqlite://` (async support optional) or `sqlite://` (sync)
- Models defined in `src/vibecheck/models/` as SQLAlchemy `DeclarativeBase` subclasses
- Session lifecycle managed via dependency injection (not global singletons)
- Listeners on `updated_at` / `created_at` via `@event.listens_for`

### ORM models

All models map to tables in the single unified database schema.

**Shared models** (`models/audio_file.py`, `models/usage_entry.py`):

```python
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, Enum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

class AudioFile(Base):
    __tablename__ = "audio_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    original_name: Mapped[str] = mapped_column(String(512), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    checksum: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    source_library: Mapped[Optional[str]] = mapped_column(String(256))
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        nullable=False
    )
    error_message: Mapped[Optional[str]] = mapped_column(String(1024))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    usage_entries: Mapped[List["UsageEntry"]] = relationship(
        back_populates="audio_file", cascade="all, delete-orphan"
    )

class UsageEntry(Base):
    __tablename__ = "usage_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("audio_files.id"), nullable=False)
    project: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(String(128))
    used_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(1024))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    audio_file: Mapped["AudioFile"] = relationship(back_populates="usage_entries")
```

**Music library models** (`models/metadata_tag.py`, `models/analysis_result.py`):

```python
class MetadataTag(Base):
    __tablename__ = "metadata_tags"

    file_id: Mapped[int] = mapped_column(ForeignKey("audio_files.id"), primary_key=True)
    title: Mapped[Optional[str]] = mapped_column(String(512))
    artist: Mapped[Optional[str]] = mapped_column(String(256))
    album: Mapped[Optional[str]] = mapped_column(String(256))
    genre: Mapped[Optional[str]] = mapped_column(String(128))
    mood: Mapped[Optional[str]] = mapped_column(String(128))
    year: Mapped[Optional[int]] = mapped_column(Integer)
    track_number: Mapped[Optional[int]] = mapped_column(Integer)
    bitrate: Mapped[Optional[int]] = mapped_column(Integer)
    sample_rate: Mapped[Optional[int]] = mapped_column(Integer)
    channels: Mapped[Optional[int]] = mapped_column(Integer)

class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    file_id: Mapped[int] = mapped_column(ForeignKey("audio_files.id"), primary_key=True)
    tempo: Mapped[Optional[float]] = mapped_column(Float)
    key: Mapped[Optional[str]] = mapped_column(String(16))
    energy: Mapped[Optional[float]] = mapped_column(Float)
    danceability: Mapped[Optional[float]] = mapped_column(Float)
    predicted_genre: Mapped[Optional[str]] = mapped_column(String(128))
    genre_confidence: Mapped[Optional[float]] = mapped_column(Float)
    predicted_mood: Mapped[Optional[str]] = mapped_column(String(128))
    mood_confidence: Mapped[Optional[float]] = mapped_column(Float)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SfxMetadata(Base):
    __tablename__ = "sfx_metadata"

    file_id: Mapped[int] = mapped_column(ForeignKey("audio_files.id"), primary_key=True)
    description: Mapped[Optional[str]] = mapped_column(String(1024))
    source_library: Mapped[Optional[str]] = mapped_column(String(256))
    original_tags: Mapped[Optional[str]] = mapped_column(String(2048))

class SfxAnalysis(Base):
    __tablename__ = "sfx_analysis"

    file_id: Mapped[int] = mapped_column(ForeignKey("audio_files.id"), primary_key=True)
    predicted_category: Mapped[Optional[str]] = mapped_column(String(128))
    category_confidence: Mapped[Optional[float]] = mapped_column(Float)
    alt_categories: Mapped[Optional[str]] = mapped_column(String(1024))
    peak_level: Mapped[Optional[float]] = mapped_column(Float)
    loudness: Mapped[Optional[float]] = mapped_column(Float)
    duration_category: Mapped[Optional[str]] = mapped_column(String(32))
    analyzed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
```

### Migrations

- `alembic init migrations` — one migration chain per library type (or shared with versioned table sets)
- Homegenous migrations (detect schema drift via `--autogenerate`)
- Migration history stored in DB table `alembic_version`
- Schema type detected at runtime to apply music vs SFX tables
- Migrations run automatically on library open (via `alembic upgrade head`)

### Session management

- `SessionFactory` configured at app startup per library path
- Injected into repositories, workers, and UI logic
- Repositories (e.g., `AudioFileRepository`, `UsageRepository`) wrap session operations
- Tests use a fresh in-memory SQLite and session per test (via `tmp_library` fixture)

---

## Workflow

### First launch

```
App starts → check prefs.toml for recent libraries
  ├── If any exist → show library picker dialog
  └── If none → "Welcome" dialog
        ├── "New Music Library" → pick folder → init music schema
        └── "New SFX Library" → pick folder → init sfx schema
```

### Open existing library

```
File → Open Library → pick folder
  ├── If catalog.db exists with music tables → open as Music Library
  ├── If catalog.db exists with sfx tables → open as SFX Library
  └── If catalog.db exists with both → error (corrupt, ask to re-init)
```

### Import files

```
Drag files/folders onto window or File → "Add Files"
  │
  ├── pathlib.rglob("*.mp3","*.wav","*.aif","*.aiff","*.flac","*.aac","*.m4a","*.mp4")
  ├── Compute SHA-256 of each source file
  ├── Skip if checksum already in DB (dedup)
  │
  ├── Handle collision: if filename exists, auto-suffix → "track (1).mp3"
  ├── Copy file into library root
  │
  └── Background QThread:
      ├── Phase 1 (mutagen): read tags → metadata_tags or sfx_metadata
      │   status → 'metadata_done'
      ├── Phase 2 (analyze):
      │   ├── Music: librosa + essentia → analysis_results
      │   └── SFX: librosa + YAMNet → sfx_analysis, status = 'needs_review'
      └── Emit progress signals → status bar
```

### Browse / search

```
Library sidebar (adapts to type):
  Music:          SFX:
  ├─ All          ├─ All
  ├─ Genre        ├─ Category
  ├─ Mood         ├─ Duration
  ├─ Artist       ├─ Source
  ├─ Tempo        ├─ Usage
  ├─ Source       │
  └─ Usage        └─ Unclassified (needs_review count)

Search bar → real-time filter across all visible columns

File table columns:
  Music: Name | Artist | Genre | Mood | Tempo | Source | ✓
  SFX:   Name | Category | Duration | Source | ✓
```

### SFX review workflow

```
After SFX analysis → status = 'needs_review'
  │
  ├── Sidebar "Unclassified" count shows pending reviews
  │
  ├── Click → filtered table shows files needing review
  │   ├── Select file → detail panel shows predicted category + alternatives
  │   └── Right-click → "Confirm category..." → dialog:
  │         ┌───────────────────────────────────────┐
  │         │ Confirm SFX Category                 │
  │         │                                       │
  │         │ File:    footstep_grass_01.wav        │
  │         │ Duration: 0.8s                        │
  │         │                                       │
  │         │ Predicted: Footstep (72%)             │
  │         │ Alt:      Impact (15%)                │
  │         │           Rustle (6%)                 │
  │         │                                       │
  │         │ Category: [Footsteps            ▼]    │
  │         │ Subcategory: [grass            ▼]     │
  │         │ Source: [Artlist               ▼]     │
  │         │                                       │
  │         │ [Skip]        [Confirm & Next]        │
  │         └───────────────────────────────────────┘
```

### File selection

```
Click file in table
  │
  ├── Music:
  │   ├── metadata_panel: title, artist, album, genre, mood, year, bitrate
  │   └── analysis_panel: predicted genre (87%), mood (73%), tempo, key, energy, source
  │
  ├── SFX:
  │   ├── sfx_metadata_panel: description, source, original tags
  │   └── sfx_analysis_panel: category + confidence, alt categories, peak, loudness, duration
  │
  ├── usage_panel: ✓ Used in N project(s) — list of project/role/date/notes entries
  │
  └── waveform_widget + playback_bar
```

### Mark as used

```
Right-click file → "Mark as used..."
  ┌──────────────────────────┐
  │ Mark as used             │
  │                          │
  │ Project: [Montage    ▼]  │  autocomplete from history
  │ Role:    [background  ▼] │  dropdown: background, intro, sting, transition, outro
  │ Date:    [2026-07-28  ]  │  defaults to today
  │ Notes:   [______________]│
  │                          │
  │     [Cancel]  [Mark Used]│
  └──────────────────────────┘

On confirm:
  → INSERT usage_entries
  → UPDATE audio_files SET used = 1
  → Refresh UI (checkmark in ✓ column)
```

The `used` column is always visible in the file table for quick scanning.

### Getting files into Premiere

Three paths:

1. **Drag from app** — select file in table, drag directly into Premiere's project panel or timeline (Qt drag support exposes absolute path)
2. **Reveal in Finder** — right-click → "Reveal in Finder" → drag from there
3. **Media Browser** — navigate to the library folder in Premiere (flat file list, search by name)

### Remove from library

```
Select file(s) → Delete key or right-click → "Remove from Library"
  → Confirm dialog: "Move to Trash?"
  → Send2Trash: move file to macOS Trash
  → DELETE FROM audio_files WHERE id = ? (CASCADE removes all related data)
  → Refresh UI
```

---

## UI layout

```
┌──────────────────────────────────────────────────────────────────┐
│ File  Edit  Library  Help                        Music Library  │
├────────────┬─────────────────────────────────────────────────────┤
│ Library    │  Search: [_______________________________]          │
│            │  ┌───────┬────────┬───────┬───────┬──────┬────┐     │
│ 📁 All 45  │  │ Name  │ Artist │ Genre │ Mood  │ Tempo│ ✓  │     │
│ 🎵 Genre   │  ├───────┼────────┼───────┼───────┼──────┼────┤     │
│ 💭 Mood    │  │ ...   │  ...   │  ...  │  ...  │ ...  │ ✓  │     │
│ 👤 Artist  │  │ ...   │  ...   │  ...  │  ...  │ ...  │    │     │
│ 🏷️ Tempo    │  └───────┴────────┴───────┴───────┴──────┴────┘     │
│ 🏷️ Source   │                                                     │
│ 📋 Usage   │  ┌─────────────────┬──────────────────────┐         │
│  ├ Used    │  │    Metadata     │     Analysis          │         │
│  └ Unused  │  │  Artist:  ...   │  Genre: Rock (87%)    │         │
│            │  │  Album:   ...   │  Mood: Energetic      │         │
│            │  │  Genre:   ...   │  Tempo: 128 BPM       │         │
│            │  │  Year:    ...   │  Key: C maj           │         │
│            │  │  Source:  ...   │  Energy: 0.74         │         │
│            │  ├─────────────────┴──────────────────────┤         │
│            │  │  Usage                                 │         │
│            │  │  ✓ Used in 2 project(s)               │         │
│            │  │  ┌─────────────────────────────────┐   │         │
│            │  │  │ Project: Montage                │   │         │
│            │  │  │ Role:    background             │   │         │
│            │  │  │ Date:    2026-07-20             │   │         │
│            │  │  │ Notes:   Ambient intro           │   │         │
│            │  │  └─────────────────────────────────┘   │         │
│            │  └────────────────────────────────────────┤         │
│            │  ╱‾‾‾╲╱‾‾╲╱‾‾‾‾╲╱‾‾╲ [waveform]          │         │
│            │  ▶ ⏸ ⏹ ────────●─────── 00:32 / 03:15    │         │
├────────────┴─────────────────────────────────────────────┤         │
│  Status: 45 files | 0 pending | Library: ~/Music/...     │         │
└──────────────────────────────────────────────────────────┘         │
```

For SFX library, the sidebar and table columns adapt:
- Sidebar: All | Category | Duration | Source | Usage | Unclassified
- Table: Name | Category | Duration | Source | ✓
- Analysis panel: Category (72%) | Alt: Impact (15%) | Peak | Loudness

---

## SFX classification

### Two-tier approach

**Tier 1 — Heuristic (librosa, always available):**
- Duration buckets: very_short (<0.5s), short (0.5-3s), medium (3-15s), long (>15s)
- Attack profile: impulsive (sharp onset) / continuous / rhythmic
- Spectral centroid: bright / mid / dark
- Provides a rough category suggestion

**Tier 2 — YAMNet (ONNX runtime, ~15MB):**
- Downloaded once on first SFX analysis, cached at `~/.vibecheck/models/yamnet.onnx`
- Predicts top 3 AudioSet categories
- Maps to app's category taxonomy via config file
- If download fails, falls back to heuristic only

### Taxonomy

Predefined categories in `~/.vibecheck/sfx_categories.toml`, editable by user:

```toml
[Ambience]
subcategories = ["Indoor", "Outdoor", "Nature", "City", "Room Tone"]

[Footsteps]
subcategories = ["Concrete", "Grass", "Wood", "Carpet", "Gravel", "Snow"]

[Impact]
subcategories = ["Explosion", "Punch", "Hit", "Crash", "Break", "Metal"]

[Whoosh]
subcategories = ["Swoosh", "Riser", "Downer", "Glide", "Pass-by"]

[UI]
subcategories = ["Click", "Beep", "Alert", "Alarm", "Notification"]

[Foley]
subcategories = ["Cloth", "Door", "Kitchen", "Paper", "Keys"]

[Weapons]
subcategories = ["Gunshot", "Sword", "Laser", "Bow"]

[Vehicle]
subcategories = ["Car", "Plane", "Train", "Engine", "Horn"]

[Human]
subcategories = ["Crowd", "Breathing", "Heartbeat", "Applause", "Whisper"]

[Machine]
subcategories = ["Engine", "Drone", "Motor", "Fan", "Generator"]
```

---

## Project structure

```
vibecheck/
├── pyproject.toml
├── .pre-commit-config.yaml
├── .yamllint.yaml
├── .github/
│   ├── dependabot.yml
│   ├── workflows/
│   │   ├── ci.yml                # lint + test on push/PR
│   │   └── release.yml           # build + bump + release on beta/rc/main
│   └── scripts/
│       ├── build-macos.sh        # PyInstaller .app → .dmg
│       └── build-linux.sh        # PyInstaller → .AppImage
├── alembic/
│   ├── alembic.ini
│   ├── env.py
│   └── versions/
├── src/
│   └── vibecheck/
│       ├── __init__.py
│       ├── __main__.py              # Entry: python -m vibecheck
│       ├── main.py                  # QApplication + library init + prefs
│       ├── app.py                   # MainWindow: layout, menus, signals
│       ├── alembic/                  # Embedded Alembic migration data
│       │   ├── alembic.ini           #   config (path set at runtime)
│       │   ├── env.py                #   migration environment
│       │   └── versions/
│       │       └── 0001_initial_schema.py
│       ├── database/
│       │   ├── __init__.py
│       │   ├── engine.py             # SessionFactory with Alembic auto-migrate
│       │   └── migrations.py         # Alembic runner (importlib.resources)
│       ├── dialogs/
│       │   ├── welcome_dialog.py    # First-launch library setup
│       │   ├── mark_used_dialog.py  # Project/role/date/notes form
│       │   ├── settings_dialog.py   # Library info, move library
│       │   └── review_sfx_dialog.py # SFX category confirmation
│       ├── widgets/
│       │   ├── library_view.py      # QTreeWidget (sidebar) + QTableView
│       │   ├── metadata_panel.py    # Music existing tags display
│       │   ├── analysis_panel.py    # Music predicted genre/mood display
│       │   ├── sfx_metadata_panel.py
│       │   ├── sfx_analysis_panel.py
│       │   ├── usage_panel.py       # Usage history list
│       │   ├── playback_bar.py      # Play/pause/seek controls
│       │   └── waveform_widget.py   # pyqtgraph waveform
│       ├── models/
│       │   ├── __init__.py
│       │   ├── base.py              # DeclarativeBase
│       │   ├── audio_file.py        # AudioFile ORM model
│       │   ├── usage_entry.py       # UsageEntry ORM model
│       │   ├── metadata_tag.py      # MetadataTag ORM model (music)
│       │   ├── analysis_result.py   # AnalysisResult ORM model (music)
│       │   ├── sfx_metadata.py      # SfxMetadata ORM model (SFX)
│       │   ├── sfx_analysis.py      # SfxAnalysis ORM model (SFX)
│       │   └── repositories.py      # Typed repository classes wrapping sessions
│       ├── workers/
│       │   ├── scanner.py           # QThread: scan + checksum + insert
│       │   ├── importer.py          # QThread: copy + dedup + collision
│       │   ├── analyzer.py          # QThread: music analysis pipeline
│       │   └── sfx_analyzer.py      # QThread: SFX analysis pipeline
│       ├── analyzers/
│       │   ├── metadata.py          # mutagen wrapper (all formats)
│       │   ├── features.py          # librosa wrapper (shared)
│       │   ├── music_classifier.py  # essentia wrapper
│       │   └── sfx_classifier.py    # YAMNet-onnx + heuristic fallback
│       └── utils/
│           ├── logger.py            # loguru configuration
│           ├── paths.py             # resolve relative ↔ absolute paths
│           ├── trash.py             # Send2Trash wrapper
│           ├── categories.py        # load/edit SFX taxonomy
│           └── updater.py           # check, download, and install updates
├── tests/
│   ├── conftest.py                  # tmp_library, test fixtures, qtbot, mock sessions
│   ├── test_smoke.py                # OS smoke tests (app startup, DB integrity)
│   ├── test_audio_file_model.py
│   ├── test_usage_entry_model.py
│   ├── test_repositories.py
│   ├── test_metadata.py
│   ├── test_features.py
│   ├── test_music_classifier.py
│   ├── test_sfx_classifier.py
│   └── test_widgets.py
└── README.md
```

---

## Dependencies

```toml
[project]
name = "vibecheck"
version = "0.1.0"
description = "Organize and analyze your background music and sound effects library"
requires-python = ">=3.11"
dependencies = [
    "PySide6>=6.7",
    "mutagen>=1.47",
    "librosa>=0.10",
    "essentia>=2.1",
    "soundfile>=0.12",
    "pyqtgraph>=0.13",
    "Send2Trash>=1.8",
    "onnxruntime>=1.17",
    "numpy>=1.26",
    "SQLAlchemy>=2.0",
    "alembic>=1.13",
    "loguru>=0.7",
]

[project.optional-dependencies]
dev = [
    "pytest>=8",
    "pytest-qt>=4",
    "pytest-cov>=5",
    "pytest-mock>=3.14",
    "mypy>=1.10",
    "ruff>=0.5",
    "pre-commit>=3.8",
    "yamllint>=1.35",
]
```

---

## Coding standards and practices

### Python conventions

- **Python 3.11+** — use `pathlib.Path` everywhere for filesystem operations, `tomllib` for TOML parsing
- **Type hints** — every function, method, and attribute must be fully annotated
- **Strict typing** — `mypy --strict` must pass with zero exceptions and no `# type: ignore` unless documented with explanation
- **No `Any`** — use `Protocol`, `TypeVar`, `overload`, or explicit unions instead
- **`Final`** for module-level constants
- **Immutable paths** — never use bare strings for filesystem paths; always `Path`

### Variable naming — full descriptive names only

- **No single-letter variables** anywhere (not even `i`, `j`, `k` in loops)
- Variables must be self-documenting

```python
# Good
for file_index in range(file_count):
    current_file_path = file_list[file_index]

# Bad
for i in range(n):
    f = files[i]
```

### Imports — absolute only, no `__all__`

- **No relative imports** — use full absolute paths within the package
- **No `__all__`** in `__init__.py` — explicit imports at call sites make dependencies clear
- Standard library first, third-party second, local third
- Groups separated by a blank line

```python
# Good
from pathlib import Path
from typing import Final, Protocol

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from vibecheck.models.audio_file import AudioFile

# Bad
from ..models import AudioFile
from .audio_file import AudioFile
```

### Function design

- Every function must have a **single, clear responsibility**
- Names must describe **what** the function does, not how

```python
# Good
def compute_sha256_checksum(file_path: Path) -> str: ...

# Bad
def process(file_path: Path) -> str: ...
```

### File size limits

- Keep files **under 500 lines** when possible
- If a file exceeds 500 lines, extract related functionality into a new module
- Use descriptive filenames that make the module's purpose obvious

### Logging

- **Every module** gets a logger via `loguru`
- Log levels:
  - `debug` — detailed diagnostic info (function entry/exit, intermediate values)
  - `info` — normal operational messages (import started, file analyzed, etc.)
  - `warning` — recoverable issues (model unavailable falling back, non-critical errors)
  - `error` — failures that prevent an operation (file copy failed, analysis crashed)
- Log context: include file paths, library names, and operation IDs for traceability

```python
from loguru import logger

logger.debug("Computing checksum for file: {}", file_path)
logger.info("Successfully imported {} files", file_count)
logger.warning("Model unavailable, falling back to heuristic classification")
logger.error("Failed to copy file from {} to {}", source_path, destination_path)
```

### Dependency injection

- All dependencies (database sessions, repositories, analyzers, logger) are injected via constructor parameters
- No global singletons, module-level state, or service locators
- Makes every unit testable in isolation with mocks

```python
class LibraryScanner:
    def __init__(
        self,
        session_factory: SessionFactory,
        checksum_calculator: ChecksumCalculator,
        logger: Logger,
    ) -> None:
        self._session_factory = session_factory
        self._checksum_calculator = checksum_calculator
        self._logger = logger
```

### Qt conventions

- Widget classes inherit from `QWidget` (or specific Qt base class)
- `setup_ui()` method called in `__init__` for layout construction
- Signals/slots wired in `_connect_signals()` method
- `QThread` for background work — use `QObject.moveToThread()` pattern or `QRunnable`
- Never block the GUI thread — use workers for file I/O, analysis, scanning
- Thread-to-UI communication exclusively via Qt signals
- Worker classes receive dependencies via constructor injection

### Naming

| Element | Convention | Example |
|---|---|---|
| Modules | `snake_case` | `library_view.py` |
| Classes | `PascalCase` | `LibraryView`, `AudioFile` |
| Functions/methods | `snake_case` | `get_file_by_path()` |
| Variables | `snake_case` (full words) | `file_path`, `analysis_results` |
| Constants | `SCREAMING_SNAKE` | `VALID_FORMATS` |
| Private methods | `_prefix` | `_connect_signals()` |
| Qt signals | `camelCase` (Qt convention) | `analysisComplete`, `progressUpdated` |

### Git and commits

- **Small, self-contained commits** — one logical change per commit
- **Conventional commit format:**
  ```
  <type>(<scope>): <short description>

  <detailed body explaining motivation and approach>
  ```
- Types: `feat`, `fix`, `refactor`, `test`, `docs`, `style`, `chore`, `perf`
- Scope examples: `db`, `import`, `sfx-classifier`, `ui`, `cli`
- Body must explain **why** the change was made, not just what changed

### Pre-commit hooks

- `.pre-commit-config.yaml` enforces before every commit:
  - `ruff check` — lint all Python files
  - `ruff format` — check formatting
  - `mypy` — strict type checking
  - `pytest` — run test suite
  - `yamllint` — lint YAML files
  - `shellcheck` — lint shell scripts
  - `commit-msg` — validate conventional commit format
- All lints and tests must pass before commit is allowed

---

## Test-driven development (TDD)

All development follows **TDD** — tests are written **before** the application code they validate.

### Process

1. Write or update the test (it fails — red)
2. Write the minimal application code to make it pass (green)
3. Refactor for clarity and performance while keeping tests green
4. Commit

When changing existing code, first update the tests, then update the implementation.

## Test standards

Every test must adhere to these four properties:

### 1. Isolated

- Tests run independently of each other — no shared state
- No external network calls, real databases, or filesystem access
- External dependencies (database, filesystem, audio models, GUI) are mocked or stubbed
- Each test gets a fresh test double

### 2. Repeatable (deterministic)

- Same result every run, on any machine
- No reliance on wall-clock timing, random values, or system state
- Fixed seeds for any randomized components

### 3. Behavior-driven

- Test **what** the code does, not **how**
- A test should not break because you renamed an internal variable or refactored a loop
- Focus on observable outputs and side effects (return values, raised exceptions, calls to dependencies)

### 4. Fast and automated

- Unit tests execute in milliseconds
- Binary pass/fail — no manual log inspection
- Full test suite runs in under 30 seconds

### Test naming

Test names must clearly convey intent and scenario:

```python
def test_importing_file_with_existing_checksum_skips_duplicate() -> None: ...
def test_marking_file_as_used_sets_used_flag_to_true() -> None: ...
def test_sfx_heuristic_classifier_returns_short_duration_for_brief_sound() -> None: ...
```

If a test fails, the name alone should tell you what broke.

### Fixtures in conftest.py

- `tmp_library(tmp_path: Path, library_type: LibraryType)` — temp dir with in-memory SQLite via SQLAlchemy, migrated to the given schema
- `test_wav(tmp_path: Path, duration: float, frequency: float)` — synthetic WAV at known frequency
- `test_mp3(tmp_path: Path, tags: dict)` — synthetic MP3 with deterministic ID3 tags
- `mock_session` — SQLAlchemy session backed by `sqlite:///:memory:`
- `qtbot` — from pytest-qt

### Mocking strategy

- Database: SQLAlchemy sessions with in-memory SQLite (no filesystem dependency)
- File system: `tmp_path` fixtures + `mock` on path operations for edge cases
- Audio models (essentia, YAMNet): mocked at the interface boundary — test that the classifier wrapper returns expected structure without loading real models
- Qt: `pytest-qt` handles the event loop; mock worker signals to test UI reactions

## Code review considerations

When reviewing every code change, evaluate:

1. **How dangerous is this change?** Could it cause crashes, deadlocks, excessive CPU/memory/disk I/O?
2. **How likely are the risks identified in (1)?** Is this a realistic scenario or a theoretical edge case?
3. **What should be updated in AGENTS.md or skills files** to make future changes more efficient?

---

## CI/CD and release pipeline

### Branching strategy

| Branch | Release type | Version pattern |
|---|---|---|
| `beta` | Beta (pre-release) | `0.1.0b1`, `0.1.0b2` ... |
| `rc` | Release candidate (pre-release) | `0.1.0rc1`, `0.1.0rc2` ... |
| `main` | Stable | `0.1.0`, `0.1.1`, `0.2.0` ... |

### Release flow

1. Feature branches merge to `beta` → beta release with auto-generated version and changelog
2. Beta merges to `rc` → RC release for final testing
3. RC merges to `main` → stable release with .app and .AppImage artifacts

### Commitizen

- All commits must follow conventional commit format:
  `feat(scope): message`, `fix(scope): message`, etc.
- GitHub Actions runs `cz bump --prerelease {beta,rc,}` on push to each branch
- Bumped version is committed and tagged automatically
- Changelog is generated from commit messages since the last tag

### Artifacts per release

| Platform | Format | Builder |
|---|---|---|
| macOS | `.dmg` containing `.app` | PyInstaller + create-dmg (macos-latest runner) |
| Linux | `.AppImage` | PyInstaller + appimagetool (ubuntu-latest runner) |

- Only stable and RC releases produce artifacts (beta runs CI only)
- Each release gets a GitHub Release with download links and auto-generated release notes

### Dependabot

- Weekly checks for pip dependency updates
- Weekly checks for GitHub Actions updates
- Labels: `dependencies`, `automated`

## In-app update strategy

### How it works

1. **On launch**, the app calls `updater.check_for_update()`
2. This fetches `https://api.github.com/repos/vibecheck/vibecheck/releases`
3. Filters releases by the current channel (beta/rc/stable based on version string)
4. If a newer version is found, a dialog shows:
   - New version number
   - Release notes (from GitHub)
   - "Download & Install" button
5. On confirmation, the .dmg (macOS) or .AppImage (Linux) is downloaded to `/tmp/`
6. **macOS**: DMG is mounted, new `.app` replaces the one in `/Applications`
7. **Linux**: AppImage replaces the one in `~/.local/bin/`
8. App relaunches automatically

### What is preserved

- `~/.vibecheck/` — settings, prefs, cached YAMNet model, SFX taxonomy
- Library databases in user-chosen library folders — never touched
- User library root folder and all audio files

### What is replaced

- The `.app` bundle in `/Applications/` (macOS)
- The `.AppImage` in `~/.local/bin/` (Linux)

### Safety

- Updates are opt-in (user clicks "Download & Install")
- If download fails or installation errors, the old version continues to run
- No auto-restart without user confirmation

---

## Verification commands

```bash
uv sync                          # install deps + create venv
uv run pre-commit install        # install git hooks
uv run pre-commit run --all      # run all hooks against all files
uv run mypy src/                 # strict type checking
uv run ruff check src/           # linting
uv run ruff format src/ --check  # formatting
uv run yamllint .                # lint YAML files
uv run pytest --cov              # tests with coverage
uv run python -m vibecheck # launch app

# Migration management
uv run alembic upgrade head      # apply pending migrations
uv run alembic revision --autogenerate -m "description"  # create migration
```
