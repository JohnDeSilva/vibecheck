"""Tests for the scanner, importer, and analyzer background workers."""

from collections.abc import Callable
from pathlib import Path

from pytestqt.qtbot import QtBot

import vibecheck.session as db_session
from vibecheck.database.engine import SessionFactory
from vibecheck.models.analysis_result import AnalysisResult
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.sfx_analysis import SfxAnalysis
from vibecheck.workers.analyzer import MusicAnalyzer
from vibecheck.workers.importer import ImporterWorker
from vibecheck.workers.scanner import ScannerWorker
from vibecheck.workers.sfx_analyzer import SfxAnalyzer


def test_scanner_worker(
    qtbot: QtBot, tmp_path: Path, test_wav_factory: Callable[[Path, float, float], Path]
) -> None:
    """Validate ScannerWorker discovers files and computes checksums."""
    scan_dir = tmp_path / "scan_src"
    scan_dir.mkdir()

    file1 = test_wav_factory(scan_dir / "test1.wav", 0.5, 440.0)
    file2 = test_wav_factory(scan_dir / "test2.wav", 1.0, 880.0)
    # Non-supported format
    (scan_dir / "text.txt").write_text("hello")

    worker = ScannerWorker(scan_dir)

    discovered_files: list[str] = []
    worker.fileDiscovered.connect(lambda path, chk, sz: discovered_files.append(path))

    with qtbot.wait_signal(worker.scanComplete, timeout=5000):
        worker.run()

    assert len(discovered_files) == 2
    assert str(file1) in discovered_files
    assert str(file2) in discovered_files


def test_importer_worker(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
    test_wav_factory: Callable[[Path, float, float], Path],
) -> None:
    """Validate ImporterWorker copies files and inserts database records."""
    lib_dir = tmp_path / "lib_root"
    session_factory = tmp_library_factory(lib_dir, "music")
    db_session.set_session_factory(session_factory)

    src_dir = tmp_path / "src_files"
    src_dir.mkdir()
    file_to_import = test_wav_factory(src_dir / "import_me.wav", 0.5, 440.0)

    worker = ImporterWorker([file_to_import], lib_dir)

    with qtbot.wait_signal(worker.importComplete, timeout=5000):
        worker.run()

    # Verify file copied flat to library root
    copied_file = lib_dir / "import_me.wav"
    assert copied_file.exists()

    # Verify DB entry
    with session_factory() as session:
        db_files = session.query(AudioFile).all()
        assert len(db_files) == 1
        assert db_files[0].original_name == "import_me.wav"
        assert db_files[0].path == "import_me.wav"
        assert db_files[0].status == "pending"


def test_music_analyzer(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
    test_wav_factory: Callable[[Path, float, float], Path],
) -> None:
    """Validate MusicAnalyzer runs features extraction and updates database records."""
    lib_dir = tmp_path / "music_lib"
    session_factory = tmp_library_factory(lib_dir, "music")
    db_session.set_session_factory(session_factory)

    test_wav_factory(lib_dir / "track.wav", 0.5, 440.0)

    # Insert AudioFile
    with session_factory() as session:
        audio_file = AudioFile(
            path="track.wav",
            original_name="track.wav",
            format="wav",
            checksum="dummy_checksum_1",
            size_bytes=1024,
            status="pending",
        )
        session.add(audio_file)
        session.commit()
        file_id = audio_file.id

    analyzer = MusicAnalyzer(lib_dir, tmp_path)

    with qtbot.wait_signal(analyzer.batchFinished, timeout=5000):
        analyzer.analyze_files([file_id])

    # Check DB
    with session_factory() as session:
        updated_file = session.get(AudioFile, file_id)
        assert updated_file is not None
        assert updated_file.status == "analysis_done"
        assert updated_file.duration_seconds is not None

        # Check AnalysisResult
        result = session.get(AnalysisResult, file_id)
        assert result is not None
        assert result.tempo is not None
        assert result.tempo > 0.0
        assert result.key is not None
        assert result.predicted_genre is not None


def test_sfx_analyzer(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
    test_wav_factory: Callable[[Path, float, float], Path],
) -> None:
    """Validate SfxAnalyzer runs sound classification and updates status to needs_review."""
    lib_dir = tmp_path / "sfx_lib"
    session_factory = tmp_library_factory(lib_dir, "sfx")
    db_session.set_session_factory(session_factory)

    test_wav_factory(lib_dir / "sfx.wav", 0.3, 440.0)

    with session_factory() as session:
        audio_file = AudioFile(
            path="sfx.wav",
            original_name="sfx.wav",
            format="wav",
            checksum="dummy_checksum_2",
            size_bytes=512,
            status="pending",
        )
        session.add(audio_file)
        session.commit()
        file_id = audio_file.id

    analyzer = SfxAnalyzer(lib_dir, tmp_path / "yamnet.onnx")

    with qtbot.wait_signal(analyzer.batchFinished, timeout=5000):
        analyzer.analyze_files([file_id])

    # Check DB
    with session_factory() as session:
        updated_file = session.get(AudioFile, file_id)
        assert updated_file is not None
        # critical: SFX analyzer ends at 'needs_review'
        assert updated_file.status == "needs_review"

        # Check SfxAnalysis
        result = session.get(SfxAnalysis, file_id)
        assert result is not None
        assert result.predicted_category in ("Impact", "Foley")
        assert result.duration_category == "very_short"
