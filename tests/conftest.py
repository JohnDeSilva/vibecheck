# mypy: disable-error-code="no-untyped-call"
"""Test fixtures and configurations for Vibecheck."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import math
import struct
import wave
from collections.abc import Callable, Generator
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from vibecheck.database.engine import SessionFactory, create_session_factory
from vibecheck.models.base import Base
from vibecheck.models.library_metadata import LibraryMetadata


@pytest.fixture
def tmp_library_factory() -> Callable[[Path, str], SessionFactory]:
    """Return a factory function to create an isolated, fully migrated library database.

    This ensures the database runs the exact same migrations as production
    and is clean/reset for every test.
    """

    def _create_library(library_root: Path, library_type: str) -> SessionFactory:
        library_root.mkdir(parents=True, exist_ok=True)
        # Session factory automatically runs all migrations
        session_factory = create_session_factory(library_root)
        import vibecheck.session as db_session

        db_session.set_library_root(library_root)

        # Initialize the library metadata type
        with session_factory() as session:
            session.merge(LibraryMetadata(key="library_type", value=library_type))
            session.merge(LibraryMetadata(key="schema_version", value="0001"))

        return session_factory

    return _create_library


@pytest.fixture
def mock_session() -> Generator[Session, None, None]:
    """Provide a SQLAlchemy Session backed by a fresh in-memory SQLite database.

    Useful for model unit tests that do not need file operations.
    """
    engine = create_engine("sqlite:///:memory:")
    # Run migrations on the in-memory db to match production schema
    Base.metadata.create_all(engine)

    session_class = sessionmaker(bind=engine)
    session = session_class()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def test_wav_factory() -> Callable[[Path, float, float], Path]:
    """Return a factory to generate a synthetic WAV file at a known frequency."""

    def _create_wav(path: Path, duration: float, frequency: float) -> Path:
        sample_rate = 44100
        num_samples = int(duration * sample_rate)

        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(1)  # Mono
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(sample_rate)

            for sample_index in range(num_samples):
                time = float(sample_index) / sample_rate
                value = int(32767.0 * math.sin(2.0 * math.pi * frequency * time))
                data = struct.pack("<h", value)
                wav_file.writeframesraw(data)

        return path

    return _create_wav


@pytest.fixture
def test_mp3_factory() -> Callable[[Path, dict[str, str]], Path]:
    """Return a factory to generate a dummy MP3 file with tags."""

    def _create_mp3(path: Path, tags: dict[str, str]) -> Path:
        # Write a minimal mock MP3 header + silent frame bytes
        path.write_bytes(b"\xff\xfb\x90\x44" + b"\x00" * 1000)

        # Optional: tag using mutagen
        try:
            from mutagen.easyid3 import EasyID3

            audio = EasyID3()
            for key, value in tags.items():
                audio[key] = value
            audio.save(str(path))
        except Exception:
            pass

        return path

    return _create_mp3
