"""Tests for the UsageEntry ORM model."""

from datetime import datetime

from sqlalchemy.orm import Session

from vibecheck.models.audio_file import AudioFile
from vibecheck.models.usage_entry import UsageEntry


def test_usage_entry_crud(mock_session: Session) -> None:
    """Validate CRUD operations on UsageEntry."""
    # Create parent audio file
    audio_file = AudioFile(
        path="music/test.mp3",
        original_name="test.mp3",
        format="mp3",
        checksum="1234",
        size_bytes=100,
    )
    mock_session.add(audio_file)
    mock_session.commit()

    # Create usage entry
    entry = UsageEntry(
        file_id=audio_file.id,
        project="Promo Video 2026",
        role="background",
        used_at=datetime.utcnow(),
        notes="Intro track",
    )
    mock_session.add(entry)
    mock_session.commit()

    # Read
    retrieved = mock_session.query(UsageEntry).filter_by(project="Promo Video 2026").first()
    assert retrieved is not None
    assert retrieved.role == "background"
    assert retrieved.audio_file.original_name == "test.mp3"  # Relationship works

    # Update
    retrieved.notes = "Updated notes"
    mock_session.commit()

    retrieved_updated = mock_session.query(UsageEntry).filter_by(project="Promo Video 2026").first()
    assert retrieved_updated is not None
    assert retrieved_updated.notes == "Updated notes"

    # Delete
    mock_session.delete(retrieved_updated)
    mock_session.commit()

    deleted = mock_session.query(UsageEntry).filter_by(project="Promo Video 2026").first()
    assert deleted is None


def test_audio_file_cascade_deletes_usage_entries(mock_session: Session) -> None:
    """Validate deleting an AudioFile cascades and deletes related UsageEntries."""
    audio_file = AudioFile(
        path="music/test.mp3",
        original_name="test.mp3",
        format="mp3",
        checksum="1234",
        size_bytes=100,
    )
    mock_session.add(audio_file)
    mock_session.commit()

    entry = UsageEntry(
        file_id=audio_file.id,
        project="Vlog #1",
        role="sting",
        used_at=datetime.utcnow(),
    )
    mock_session.add(entry)
    mock_session.commit()

    # Assert entry is created
    assert mock_session.query(UsageEntry).filter_by(project="Vlog #1").count() == 1

    # Delete parent file
    mock_session.delete(audio_file)
    mock_session.commit()

    # Assert entry is automatically deleted due to cascade
    assert mock_session.query(UsageEntry).filter_by(project="Vlog #1").count() == 0
