# mypy: disable-error-code="no-untyped-call,union-attr"
"""Mutagen wrapper for reading audio file metadata."""

from pathlib import Path

import mutagen
from loguru import logger
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC
from mutagen.mp4 import MP4


class AudioMetadata:
    """Dataclass holding extracted metadata from an audio file."""

    def __init__(
        self,
        title: str | None = None,
        artist: str | None = None,
        album: str | None = None,
        genre: str | None = None,
        mood: str | None = None,
        year: int | None = None,
        track_number: int | None = None,
        bitrate: int | None = None,
        sample_rate: int | None = None,
        channels: int | None = None,
        duration_seconds: float | None = None,
    ) -> None:
        """Initialize the AudioMetadata holder."""
        self.title = title
        self.artist = artist
        self.album = album
        self.genre = genre
        self.mood = mood
        self.year = year
        self.track_number = track_number
        self.bitrate = bitrate
        self.sample_rate = sample_rate
        self.channels = channels
        self.duration_seconds = duration_seconds


def read_metadata(file_path: Path) -> AudioMetadata:
    """Read metadata tags from any supported audio format using mutagen.

    Args:
        file_path: Absolute path to the audio file.

    Returns:
        AudioMetadata object with filled properties.
    """
    logger.debug("Reading metadata for file: {}", file_path)
    if not file_path.exists():
        logger.warning("File does not exist: {}", file_path)
        return AudioMetadata()

    suffix = file_path.suffix.lower()

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    genre: str | None = None
    mood: str | None = None
    year: int | None = None
    track_number: int | None = None
    bitrate: int | None = None
    sample_rate: int | None = None
    channels: int | None = None
    duration_seconds: float | None = None

    try:
        # Load file using mutagen
        audio = None
        try:
            audio = mutagen.File(str(file_path))
        except Exception as exception:
            logger.debug(
                "mutagen.File failed, relying on format-specific tag readers: {}", exception
            )

        # Basic audio info
        if audio is not None and audio.info:
            duration_seconds = getattr(audio.info, "length", None)
            sample_rate = getattr(audio.info, "sample_rate", None)
            channels = getattr(audio.info, "channels", None)
            bitrate = getattr(audio.info, "bitrate", None)

        # Parse tags depending on suffix/class
        if suffix == ".mp3":
            try:
                # EasyID3 works best for standard tags in MP3
                easy_audio = EasyID3(str(file_path))
                title = easy_audio.get("title", [None])[0]
                artist = easy_audio.get("artist", [None])[0]
                album = easy_audio.get("album", [None])[0]
                genre = easy_audio.get("genre", [None])[0]
                mood = easy_audio.get("mood", [None])[0]

                track_str = easy_audio.get("tracknumber", [None])[0]
                if track_str:
                    try:
                        track_number = int(track_str.split("/")[0])
                    except ValueError:
                        pass

                year_str = easy_audio.get("date", [None])[0]
                if year_str:
                    try:
                        year = int(year_str[:4])
                    except ValueError:
                        pass
            except Exception as exception:
                logger.debug("Failed to read ID3 tags, falling back: {}", exception)

        elif suffix == ".flac" and isinstance(audio, FLAC):
            title = audio.get("title", [None])[0]
            artist = audio.get("artist", [None])[0]
            album = audio.get("album", [None])[0]
            genre = audio.get("genre", [None])[0]
            mood = audio.get("mood", [None])[0]

            track_str = audio.get("tracknumber", [None])[0]
            if track_str:
                try:
                    track_number = int(track_str.split("/")[0])
                except ValueError:
                    pass
            year_str = audio.get("date", [None])[0]
            if year_str:
                try:
                    year = int(year_str[:4])
                except ValueError:
                    pass

        elif suffix in (".m4a", ".mp4", ".aac") and isinstance(audio, MP4):
            tags = audio.tags
            if tags:
                title = tags.get("\xa9nam", [None])[0]
                artist = tags.get("\xa9ART", [None])[0]
                album = tags.get("\xa9alb", [None])[0]
                genre = tags.get("\xa9gen", [None])[0]
                mood = tags.get("\xa9mood", [None])[0]

                track_tuple = tags.get("trkn", [(0, 0)])[0]
                if isinstance(track_tuple, tuple) and len(track_tuple) > 0:
                    track_number = track_tuple[0] if track_tuple[0] > 0 else None

                year_str = tags.get("\xa9day", [None])[0]
                if year_str:
                    try:
                        year = int(str(year_str)[:4])
                    except ValueError:
                        pass

        elif suffix in (".wav", ".aif", ".aiff"):
            # RIFF/AIFF tags might be supported, mutagen returns them as dictionary
            title = audio.get("title", [None])[0]
            artist = audio.get("artist", [None])[0]
            album = audio.get("album", [None])[0]
            genre = audio.get("genre", [None])[0]

    except Exception as exception:
        logger.error("Error parsing tags for {}: {}", file_path, exception)

    return AudioMetadata(
        title=title,
        artist=artist,
        album=album,
        genre=genre,
        mood=mood,
        year=year,
        track_number=track_number,
        bitrate=bitrate,
        sample_rate=sample_rate,
        channels=channels,
        duration_seconds=duration_seconds,
    )
