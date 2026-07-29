"""Tests for the AudioFileRepository and UsageRepository classes."""

from datetime import datetime

from sqlalchemy.orm import Session

from vibecheck.models.audio_file import AudioFile
from vibecheck.models.repositories import AudioFileRepository, UsageRepository
from vibecheck.models.usage_entry import UsageEntry


def test_audio_file_repository(mock_session: Session) -> None:
    """Test all AudioFileRepository operations."""
    repository = AudioFileRepository(mock_session)

    # Add & list_all
    file1 = AudioFile(
        path="music/test1.mp3",
        original_name="test1.mp3",
        format="mp3",
        checksum="checksum1",
        size_bytes=100,
    )
    file2 = AudioFile(
        path="music/test2.mp3",
        original_name="test2.mp3",
        format="mp3",
        checksum="checksum2",
        size_bytes=200,
    )
    repository.add(file1)
    repository.add(file2)
    mock_session.commit()

    all_files = repository.list_all()
    assert len(all_files) == 2

    # get_by_id
    retrieved = repository.get_by_id(file1.id)
    assert retrieved is not None
    assert retrieved.path == "music/test1.mp3"

    # get_by_path
    retrieved_path = repository.get_by_path("music/test2.mp3")
    assert retrieved_path is not None
    assert retrieved_path.checksum == "checksum2"

    # get_by_checksum
    retrieved_checksum = repository.get_by_checksum("checksum1")
    assert retrieved_checksum is not None
    assert retrieved_checksum.path == "music/test1.mp3"

    # delete
    repository.delete(file1)
    mock_session.commit()

    assert len(repository.list_all()) == 1
    assert repository.get_by_id(file1.id) is None


def test_usage_repository(mock_session: Session) -> None:
    """Test all UsageRepository operations."""
    file_repository = AudioFileRepository(mock_session)
    usage_repository = UsageRepository(mock_session)

    # Create audio file
    audio_file = AudioFile(
        path="music/test.mp3",
        original_name="test.mp3",
        format="mp3",
        checksum="checksum1",
        size_bytes=100,
    )
    file_repository.add(audio_file)
    mock_session.commit()

    # Add usage entries
    entry1 = UsageEntry(
        file_id=audio_file.id,
        project="Project A",
        role="sting",
        used_at=datetime(2026, 1, 1),
    )
    entry2 = UsageEntry(
        file_id=audio_file.id,
        project="Project B",
        role="background",
        used_at=datetime(2026, 1, 2),
    )
    usage_repository.add(entry1)
    usage_repository.add(entry2)
    mock_session.commit()

    # list_by_file
    entries = usage_repository.list_by_file(audio_file.id)
    assert len(entries) == 2
    assert entries[0].project == "Project B"  # Ordered by used_at desc
