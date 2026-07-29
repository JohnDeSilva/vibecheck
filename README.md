# Vibecheck

Organize your background music and sound effects library for video editing.

## What it does

Vibecheck helps you manage a centralized library of audio files for use in Adobe Premiere Pro (or any video editor). It scans your existing files, reads embedded metadata, analyzes each file to predict its genre and mood, and tracks which tracks you've used in which projects.

- **Two library types**: separate libraries for background music and sound effects
- **Import in-place** or copy files into your library
- **Auto-tagging**: reads ID3 tags for MP3s, RIFF tags for WAVs, etc.
- **Genre & mood prediction**: analyzes audio to suggest genre (Rock, Jazz, Electronic, etc.) and mood (Energetic, Calm, Sad, etc.)
- **Tempo & key detection**: knows the BPM and musical key of every track
- **SFX classification**: automatically categorizes sound effects (Footsteps, Explosions, Whooshes, Ambience, etc.)
- **Usage tracking**: mark files as used in projects, see history
- **Playback + waveform**: preview any file with waveform visualization
- **Premiere-ready**: drag files directly from the app into Premiere's timeline or project panel

---

## Getting started

### Requirements

- macOS (Intel or Apple Silicon)
- Python 3.11 or later
- [uv](https://docs.astral.sh/uv/) — fast Python package manager

### Install

```bash
# Clone or download the app
git clone <repo-url> vibecheck
cd vibecheck

# Install dependencies
uv sync

# Launch the app
uv run python -m vibecheck
```

### First launch

1. The welcome dialog will ask you to **create a library** — choose an existing folder of audio files or create a new empty folder
2. Pick a **library type** — Music (songs, background tracks) or Sound Effects
3. The app scans the folder and catalogs every `.mp3`, `.wav`, `.aif`, `.flac`, `.aac`, `.m4a`, and `.mp4` file
4. Analysis runs in the background — metadata extraction first, then genre/mood/SFX classification
5. When analysis finishes, your files appear in the library view

---

## Workflow

### Library sidebar

The left sidebar organizes your library into categories:

| Music Library | SFX Library |
|---|---|
| All files | All files |
| By Genre | By Category |
| By Mood | By Duration |
| By Artist | By Source |
| By Tempo | Used / Unused |
| By Source | Unclassified |
| Used / Unused | |

Click any category to filter the file table.

### Search

The search bar filters files in real-time across name, artist, genre, mood, and project name.

### Preview a file

Click any file in the table to:
- See its **metadata** (artist, album, genre, year, bitrate, sample rate)
- See its **analysis** (predicted genre with confidence, mood, tempo in BPM, musical key, energy level)
- View the **waveform** and use play/pause/seek controls
- See **usage history** — which projects it has been used in

### Mark a file as used

Right-click a file → **Mark as used...** → enter project name, role (background, intro, sting, etc.), date, and optional notes. The file table shows a checkmark in the Used column.

Filter by **Unused** in the sidebar to find fresh tracks for new projects.

### SFX review

Sound effect classifications are predictions that need your confirmation:
1. Import SFX files — they appear with status **Needs Review**
2. Open the **Unclassified** category in the sidebar
3. Select a file → the analysis panel shows the predicted category and alternatives
4. Right-click → **Confirm category...** → accept the prediction or pick a different one
5. The file moves to its proper category once confirmed

### Getting files into Premiere Pro

1. **Drag from the app**: select a file in the table and drag it directly into Premiere's project panel or timeline
2. **Reveal in Finder**: right-click → "Reveal in Finder" → drag from there
3. **Media Browser**: open Premiere's Media Browser and navigate to your library folder

---

## Library management

### Create a new library

`File → New Library → Music` or `File → New Library → Sound Effects`

### Open an existing library

`File → Open Library` → select the library folder. The app detects whether it's a music or SFX library automatically.

### Add files to a library

Drag folders or individual files onto the app window, or use `File → Add Files`. Files are copied into the library root. Duplicates are detected by checksum and skipped.

### Remove files from a library

Select file(s) → Delete key or right-click → **Remove from Library**. Files are moved to the macOS Trash and removed from the catalog.

### Library settings

`File → Library Settings` to view library stats, rename your library, or see which folder it's located in.

---

## Supported formats

| Format | Metadata read | Analysis |
|---|---|---|
| MP3 | ID3 tags (artist, album, genre, etc.) | ✓ |
| WAV | RIFF metadata | ✓ |
| AIF / AIFF | AIFF tags | ✓ |
| FLAC | FLAC metadata | ✓ |
| AAC / M4A | MP4 tags | ✓ |
| MP4 | MP4 tags | Experimental (requires ffmpeg) |

---

## FAQ

**Does the app modify my original files?**
No. On initial library setup, files are cataloged in-place. Files are only modified if you explicitly choose to write tags back.

**Can I have both music and SFX in the same library?**
No — each library is typed as Music or SFX. You can create separate libraries and switch between them via `File → Open Library`.

**Does the app need an internet connection?**
No. All metadata reading and audio analysis runs locally on your machine. The SFX classifier downloads a model file once (~15MB) on first use.

**Will this break my existing Premiere projects?**
No. During initial library setup, files are cataloged where they already are — nothing is moved or renamed. Old projects continue to reference the original file paths.

**How accurate is the genre/mood prediction?**
The prediction is a best guess based on audio features. It works well for clear genres (rock, jazz, classical, electronic) but may be less accurate for mixed or unusual tracks. You can always override the prediction — the app stores it as a suggestion.

---

## License

[Your chosen license]
