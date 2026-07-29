"""Tests for the AudioFile ORM model."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from vibecheck.models.audio_file import AudioFile


def test_audio_file_crud(mock_session: Session) -> None:
    """Validate CRUD operations on the AudioFile model."""
    # Create
    audio_file = AudioFile(
        path="music/test.mp3",
        original_name="test.mp3",
        format="mp3",
        checksum="abcd1234",
        size_bytes=1024,
        duration_seconds=120.0,
    )
    mock_session.add(audio_file)
    mock_session.commit()

    # Read
    retrieved = mock_session.query(AudioFile).filter_by(path="music/test.mp3").first()
    assert retrieved is not None
    assert retrieved.original_name == "test.mp3"
    assert retrieved.checksum == "abcd1234"
    assert retrieved.status == "pending"  # Default status

    # Update
    retrieved.status = "metadata_done"
    mock_session.commit()

    retrieved_updated = mock_session.query(AudioFile).filter_by(path="music/test.mp3").first()
    assert retrieved_updated is not None
    assert retrieved_updated.status == "metadata_done"

    # Delete
    mock_session.delete(retrieved_updated)
    mock_session.commit()

    deleted = mock_session.query(AudioFile).filter_by(path="music/test.mp3").first()
    assert deleted is None


def test_audio_file_unique_path_constraint(mock_session: Session) -> None:
    """Validate that duplicate paths raise IntegrityError."""
    file1 = AudioFile(
        path="music/test.mp3",
        original_name="test1.mp3",
        format="mp3",
        checksum="1111",
        size_bytes=100,
    )
    file2 = AudioFile(
        path="music/test.mp3",
        original_name="test2.mp3",
        format="mp3",
        checksum="2222",
        size_bytes=200,
    )
    mock_session.add(file1)
    mock_session.commit()

    mock_session.add(file2)
    with pytest.raises(IntegrityError):
        mock_session.commit()


def test_audio_file_unique_checksum_constraint(mock_session: Session) -> None:
    """Validate that duplicate checksums raise IntegrityError."""
    file1 = AudioFile(
        path="music/test1.mp3",
        original_name="test1.mp3",
        format="mp3",
        checksum="duplicate_checksum",
        size_bytes=100,
    )
    file2 = AudioFile(
        path="music/test2.mp3",
        original_name="test2.mp3",
        format="mp3",
        checksum="duplicate_checksum",
        size_bytes=200,
    )
    mock_session.add(file1)
    mock_session.commit()

    mock_session.add(file2)
    with pytest.raises(IntegrityError):
        mock_session.commit()
