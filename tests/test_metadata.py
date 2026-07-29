"""Tests for the metadata analyzer mutagen wrapper."""

from collections.abc import Callable
from pathlib import Path

import mutagen.flac
import mutagen.mp4
import pytest

from vibecheck.analyzers.metadata import AudioMetadata, read_metadata
from vibecheck.models.metadata_tag import MetadataTag

# ---------------------------------------------------------------------------
# Existing integration-style tests (real MP3/WAV via factories)
# ---------------------------------------------------------------------------


def test_read_metadata_mp3(
    tmp_path: Path, test_mp3_factory: Callable[[Path, dict[str, str]], Path]
) -> None:
    """Validate reading ID3 tags from an MP3 file."""
    tags = {
        "title": "Test Song",
        "artist": "Test Artist",
        "album": "Test Album",
        "genre": "Rock",
        "date": "2026",
    }
    mp3_path = test_mp3_factory(tmp_path / "test.mp3", tags)

    metadata = read_metadata(mp3_path)
    assert metadata.title == "Test Song"
    assert metadata.artist == "Test Artist"
    assert metadata.album == "Test Album"
    assert metadata.genre == "Rock"
    assert metadata.year == 2026


def test_read_metadata_wav(
    tmp_path: Path, test_wav_factory: Callable[[Path, float, float], Path]
) -> None:
    """Validate reading header details from a WAV file."""
    wav_path = test_wav_factory(tmp_path / "test.wav", 1.5, 440.0)

    metadata = read_metadata(wav_path)
    # WAV has duration, sample_rate, channels
    assert metadata.duration_seconds is not None
    assert round(metadata.duration_seconds, 1) == 1.5
    assert metadata.sample_rate == 44100
    assert metadata.channels == 1


# ---------------------------------------------------------------------------
# New mock-based tests — MP3
# ---------------------------------------------------------------------------


def test_read_metadata_mp3_mocked(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Read metadata from an MP3 using mocked EasyID3 with full tag coverage."""
    file_path = tmp_path / "track.mp3"
    file_path.write_bytes(b"")

    # Mock the basic audio info returned by mutagen.File
    mock_audio = mocker.MagicMock()
    mock_audio.info.length = 200.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 320000
    mocker.patch("mutagen.File", return_value=mock_audio)

    # Mock EasyID3 tag reading
    mock_easy = mocker.MagicMock()

    def easy_get(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["Test Track"],
            "artist": ["Test Artist"],
            "album": ["Test Album"],
            "genre": ["Rock"],
            "mood": ["Energetic"],
            "tracknumber": ["3/10"],
            "date": ["2026"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_easy.get.side_effect = easy_get
    mocker.patch("vibecheck.analyzers.metadata.EasyID3", return_value=mock_easy)

    metadata = read_metadata(file_path)

    assert metadata.title == "Test Track"
    assert metadata.artist == "Test Artist"
    assert metadata.album == "Test Album"
    assert metadata.genre == "Rock"
    assert metadata.mood == "Energetic"
    assert metadata.track_number == 3
    assert metadata.year == 2026
    assert metadata.bitrate == 320000
    assert metadata.sample_rate == 44100
    assert metadata.channels == 2
    assert metadata.duration_seconds == 200.0


def test_read_metadata_mp3_missing_optional_fields(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """MP3 metadata with only title — optional fields default to None."""
    file_path = tmp_path / "minimal.mp3"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock()
    mock_audio.info.length = 60.0
    mock_audio.info.sample_rate = 22050
    mock_audio.info.channels = 1
    mock_audio.info.bitrate = 128000
    mocker.patch("mutagen.File", return_value=mock_audio)

    mock_easy = mocker.MagicMock()

    def easy_get_minimal(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["Minimal Song"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_easy.get.side_effect = easy_get_minimal
    mocker.patch("vibecheck.analyzers.metadata.EasyID3", return_value=mock_easy)

    metadata = read_metadata(file_path)

    assert metadata.title == "Minimal Song"
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.mood is None
    assert metadata.track_number is None
    assert metadata.year is None
    assert metadata.bitrate == 128000
    assert metadata.duration_seconds == 60.0


# ---------------------------------------------------------------------------
# Mock-based tests — WAV / AIFF
# ---------------------------------------------------------------------------


def test_read_metadata_wav_no_tags(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """WAV files return basic stream info but no textual tags."""
    file_path = tmp_path / "recording.wav"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock()
    mock_audio.info.length = 10.0
    mock_audio.info.sample_rate = 22050
    mock_audio.info.channels = 1
    mock_audio.info.bitrate = 705600
    # WAV tags via .get() — all missing
    mock_audio.get.return_value = [None]
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.duration_seconds == 10.0
    assert metadata.sample_rate == 22050
    assert metadata.channels == 1
    assert metadata.bitrate == 705600


def test_read_metadata_wav_with_tags(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """WAV files with RIFF INFO tags return those metadata values."""
    file_path = tmp_path / "tagged.wav"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock()
    mock_audio.info.length = 30.0
    mock_audio.info.sample_rate = 48000
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 1536000

    def wav_get(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["Wav Title"],
            "artist": ["Wav Artist"],
            "album": ["Wav Album"],
            "genre": ["Electronic"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_audio.get.side_effect = wav_get
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title == "Wav Title"
    assert metadata.artist == "Wav Artist"
    assert metadata.album == "Wav Album"
    assert metadata.genre == "Electronic"
    assert metadata.duration_seconds == 30.0
    assert metadata.sample_rate == 48000
    assert metadata.channels == 2


# ---------------------------------------------------------------------------
# Mock-based tests — FLAC
# ---------------------------------------------------------------------------


def test_read_metadata_flac_mocked(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Read metadata from a FLAC file using mocked FLAC tag interface."""
    file_path = tmp_path / "song.flac"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.flac.FLAC)
    mock_audio.info.length = 300.0
    mock_audio.info.sample_rate = 48000
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 900000

    def flac_get(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["FLAC Title"],
            "artist": ["FLAC Artist"],
            "album": ["FLAC Album"],
            "genre": ["Jazz"],
            "mood": ["Calm"],
            "tracknumber": ["5"],
            "date": ["2025"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_audio.get.side_effect = flac_get
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title == "FLAC Title"
    assert metadata.artist == "FLAC Artist"
    assert metadata.album == "FLAC Album"
    assert metadata.genre == "Jazz"
    assert metadata.mood == "Calm"
    assert metadata.track_number == 5
    assert metadata.year == 2025
    assert metadata.sample_rate == 48000
    assert metadata.channels == 2
    assert metadata.duration_seconds == 300.0


def test_read_metadata_flac_track_number_with_slash(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """FLAC tracknumber '7/12' is parsed to integer 7."""
    file_path = tmp_path / "album.flac"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.flac.FLAC)
    mock_audio.info.length = 240.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 800000

    def flac_get_album(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["Track Seven"],
            "artist": ["Album Artist"],
            "tracknumber": ["7/12"],
            "date": ["2023"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_audio.get.side_effect = flac_get_album
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.track_number == 7
    assert metadata.year == 2023
    assert metadata.title == "Track Seven"


def test_read_metadata_flac_year_from_full_date(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """FLAC date '2024-06-15' is parsed to year 2024."""
    file_path = tmp_path / "dated.flac"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.flac.FLAC)
    mock_audio.info.length = 180.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 700000

    def flac_get_dated(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["Dated Track"],
            "date": ["2024-06-15"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_audio.get.side_effect = flac_get_dated
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.year == 2024


# ---------------------------------------------------------------------------
# Mock-based tests — MP4 / AAC / M4A
# ---------------------------------------------------------------------------


def test_read_metadata_m4a_mocked(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Read metadata from an M4A file using mocked MP4 tags."""
    file_path = tmp_path / "song.m4a"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.mp4.MP4)
    mock_audio.info.length = 180.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 256000
    mock_audio.tags = {
        "\xa9nam": ["M4A Title"],
        "\xa9ART": ["M4A Artist"],
        "\xa9alb": ["M4A Album"],
        "\xa9gen": ["Pop"],
        "\xa9mood": ["Happy"],
        "trkn": [(2, 12)],
        "\xa9day": ["2024"],
    }
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title == "M4A Title"
    assert metadata.artist == "M4A Artist"
    assert metadata.album == "M4A Album"
    assert metadata.genre == "Pop"
    assert metadata.mood == "Happy"
    assert metadata.track_number == 2
    assert metadata.year == 2024
    assert metadata.bitrate == 256000
    assert metadata.sample_rate == 44100
    assert metadata.channels == 2
    assert metadata.duration_seconds == 180.0


def test_read_metadata_m4a_no_tags(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """M4A file with no tags returns None for all metadata fields."""
    file_path = tmp_path / "untagged.m4a"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.mp4.MP4)
    mock_audio.info.length = 90.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 1
    mock_audio.info.bitrate = 128000
    # tags is None — the code checks `if tags:` which is False
    mock_audio.tags = None
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.mood is None
    assert metadata.track_number is None
    assert metadata.year is None
    assert metadata.duration_seconds == 90.0


def test_read_metadata_aac_mocked(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Read metadata from an AAC file — same code path as M4A."""
    file_path = tmp_path / "audio.aac"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.mp4.MP4)
    mock_audio.info.length = 240.0
    mock_audio.info.sample_rate = 48000
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 192000
    mock_audio.tags = {
        "\xa9nam": ["AAC Track"],
        "\xa9ART": ["AAC Artist"],
        "\xa9alb": ["AAC Album"],
        "\xa9gen": ["Electronic"],
        "\xa9mood": ["Upbeat"],
        "trkn": [(1, 1)],
        "\xa9day": ["2022"],
    }
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title == "AAC Track"
    assert metadata.artist == "AAC Artist"
    assert metadata.album == "AAC Album"
    assert metadata.genre == "Electronic"
    assert metadata.mood == "Upbeat"
    assert metadata.track_number == 1
    assert metadata.year == 2022
    assert metadata.bitrate == 192000


def test_read_metadata_mp4_mocked(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Read metadata from an .mp4 file — MP4 code path."""
    file_path = tmp_path / "video.mp4"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock(spec=mutagen.mp4.MP4)
    mock_audio.info.length = 360.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 2
    mock_audio.info.bitrate = 320000
    mock_audio.tags = {
        "\xa9nam": ["MP4 Audio"],
        "\xa9ART": ["MP4 Artist"],
        "\xa9gen": ["Soundtrack"],
        "trkn": [(0, 0)],  # track number of (0, 0) means no valid track
    }
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    assert metadata.title == "MP4 Audio"
    assert metadata.artist == "MP4 Artist"
    assert metadata.genre == "Soundtrack"
    # track_number (0,0) → track_tuple[0] == 0 → None
    assert metadata.track_number is None
    assert metadata.duration_seconds == 360.0


# ---------------------------------------------------------------------------
# Unsupported format / edge cases
# ---------------------------------------------------------------------------


def test_read_metadata_unsupported_format(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An unsupported format still returns basic audio info but no tags."""
    file_path = tmp_path / "audio.ogg"
    file_path.write_bytes(b"")

    mock_audio = mocker.MagicMock()
    mock_audio.info.length = 60.0
    mock_audio.info.sample_rate = 44100
    mock_audio.info.channels = 1
    mock_audio.info.bitrate = 160000
    mocker.patch("mutagen.File", return_value=mock_audio)

    metadata = read_metadata(file_path)

    # Basic info should be available
    assert metadata.duration_seconds == 60.0
    assert metadata.sample_rate == 44100
    assert metadata.channels == 1
    assert metadata.bitrate == 160000
    # Tags are not parsed for unsupported formats
    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.mood is None


def test_read_metadata_non_existent_file() -> None:
    """A non-existent file returns an AudioMetadata with all None fields."""
    metadata = read_metadata(Path("/nonexistent/ghost.mp3"))

    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.mood is None
    assert metadata.year is None
    assert metadata.track_number is None
    assert metadata.bitrate is None
    assert metadata.sample_rate is None
    assert metadata.channels is None
    assert metadata.duration_seconds is None


def test_read_metadata_mutagen_returns_none(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """When mutagen.File returns None, no basic info is available."""
    file_path = tmp_path / "corrupt.mp3"
    file_path.write_bytes(b"")

    mocker.patch("mutagen.File", return_value=None)
    # EasyID3 also fails to parse the corrupt file
    mocker.patch(
        "vibecheck.analyzers.metadata.EasyID3",
        side_effect=Exception("Can't read tags"),
    )

    metadata = read_metadata(file_path)

    # All fields should be None since no audio info and no tags were read
    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.mood is None
    assert metadata.year is None
    assert metadata.track_number is None
    assert metadata.bitrate is None
    assert metadata.sample_rate is None
    assert metadata.channels is None
    assert metadata.duration_seconds is None


def test_read_metadata_mutagen_raises_exception(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """When mutagen.File raises an exception, the function recovers gracefully."""
    file_path = tmp_path / "locked.mp3"
    file_path.write_bytes(b"")

    mocker.patch("mutagen.File", side_effect=PermissionError("Permission denied"))
    # EasyID3 also fails
    mocker.patch(
        "vibecheck.analyzers.metadata.EasyID3",
        side_effect=Exception("Can't read tags"),
    )

    metadata = read_metadata(file_path)

    # All fields should be None due to graceful error recovery
    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.duration_seconds is None


def test_read_metadata_mutagen_raises_but_easyid3_still_works(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When mutagen.File raises, EasyID3 can still be used independently."""
    file_path = tmp_path / "partial.mp3"
    file_path.write_bytes(b"")

    # mutagen.File raises, but audio variable stays None
    mocker.patch("mutagen.File", side_effect=RuntimeError("mutagen crash"))

    # EasyID3 still works
    mock_easy = mocker.MagicMock()

    def easy_get_partial(key: str, default: list[str] | None = None) -> list[str] | None:
        tag_map: dict[str, list[str]] = {
            "title": ["Partial Title"],
            "artist": ["Partial Artist"],
        }
        return tag_map.get(key, default if default is not None else [None])

    mock_easy.get.side_effect = easy_get_partial
    mocker.patch("vibecheck.analyzers.metadata.EasyID3", return_value=mock_easy)

    metadata = read_metadata(file_path)

    # Tags were read via EasyID3 (format-specific reader)
    assert metadata.title == "Partial Title"
    assert metadata.artist == "Partial Artist"
    # No basic audio info since mutagen.File raised
    assert metadata.duration_seconds is None
    assert metadata.sample_rate is None
    assert metadata.channels is None


# ---------------------------------------------------------------------------
# Model field alignment
# ---------------------------------------------------------------------------


def test_read_metadata_audio_metadata_fields_match_metadata_tag_model() -> None:
    """All MetadataTag columns (except file_id) map to AudioMetadata fields."""
    tag_column_names = {column.name for column in MetadataTag.__table__.columns}
    tag_column_names.discard("file_id")

    audio_metadata_fields = {
        "title",
        "artist",
        "album",
        "genre",
        "mood",
        "year",
        "track_number",
        "bitrate",
        "sample_rate",
        "channels",
        "duration_seconds",
    }

    for column_name in tag_column_names:
        assert column_name in audio_metadata_fields, (
            f"MetadataTag column '{column_name}' is missing from AudioMetadata "
            f"fields. AudioMetadata fields: {audio_metadata_fields}"
        )


def test_read_metadata_audio_metadata_defaults() -> None:
    """AudioMetadata() with no arguments creates an all-None instance."""
    metadata = AudioMetadata()

    assert metadata.title is None
    assert metadata.artist is None
    assert metadata.album is None
    assert metadata.genre is None
    assert metadata.mood is None
    assert metadata.year is None
    assert metadata.track_number is None
    assert metadata.bitrate is None
    assert metadata.sample_rate is None
    assert metadata.channels is None
    assert metadata.duration_seconds is None
