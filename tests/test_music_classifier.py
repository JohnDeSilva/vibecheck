"""Tests for the music classifier."""

import math
import struct
import wave
from pathlib import Path

import numpy as np
import pytest

from vibecheck.analyzers.music_classifier import (
    MusicClassifier,
    _compute_mel_spectrogram,
    _predict_genre_heuristic,
    _predict_mood_heuristic,
)

# ---------------------------------------------------------------------------
# Helper: create a sine wave WAV file
# ---------------------------------------------------------------------------


def _create_sine_wav(path: Path, duration: float = 2.0, frequency: float = 440.0) -> Path:
    """Helper to create a synthetic WAV file at a known frequency."""
    sample_rate = 44100
    num_samples = int(duration * sample_rate)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        for sample_index in range(num_samples):
            t = float(sample_index) / sample_rate
            value = int(32767.0 * math.sin(2.0 * math.pi * frequency * t))
            wav_file.writeframesraw(struct.pack("<h", value))
    return path


# ---------------------------------------------------------------------------
# _compute_mel_spectrogram
# ---------------------------------------------------------------------------


def test_compute_mel_spectrogram_returns_correct_shape(mocker: pytest.MonkeyPatch) -> None:
    """_compute_mel_spectrogram returns shape (1, 128, 96) for exactly-sized input."""
    y = np.zeros(16000, dtype=np.float64)
    # Mock melspectrogram to return exactly (96, 128)
    mel_input = np.random.rand(96, 128).astype(np.float64)
    mocker.patch("librosa.feature.melspectrogram", return_value=mel_input)
    mocker.patch("librosa.power_to_db", side_effect=lambda S, **kwargs: S.copy())

    mel = _compute_mel_spectrogram(y)

    assert mel.shape == (1, 128, 96)
    assert mel.dtype == np.float32


def test_compute_mel_spectrogram_pads_short_audio(mocker: pytest.MonkeyPatch) -> None:
    """_compute_mel_spectrogram pads audio shorter than 128 frames with zeros."""
    y = np.zeros(16000, dtype=np.float64)
    # Mock melspectrogram to return (96, 50) - shorter than 128 frames
    mel_input = np.ones((96, 50), dtype=np.float64)
    mocker.patch("librosa.feature.melspectrogram", return_value=mel_input)
    mocker.patch("librosa.power_to_db", side_effect=lambda S, **kwargs: S.copy())

    mel = _compute_mel_spectrogram(y)

    assert mel.shape == (1, 128, 96)
    # The padded region (frames 50..127) contains zeros inserted *after* the
    # normalization step, so they remain 0.0 in the final output.
    padded_portion = mel[0, 50:, :]
    assert np.allclose(padded_portion, 0.0)


def test_compute_mel_spectrogram_truncates_long_audio(mocker: pytest.MonkeyPatch) -> None:
    """_compute_mel_spectrogram truncates audio longer than 128 frames."""
    y = np.zeros(16000, dtype=np.float64)
    # Mock melspectrogram to return (96, 200) - longer than 128 frames
    mel_input = np.arange(96 * 200, dtype=np.float64).reshape(96, 200)
    mocker.patch("librosa.feature.melspectrogram", return_value=mel_input)
    mocker.patch("librosa.power_to_db", side_effect=lambda S, **kwargs: S.copy())

    mel = _compute_mel_spectrogram(y)

    assert mel.shape == (1, 128, 96)
    # Only first 128 frames are kept
    expected = mel_input[:, :128].T[np.newaxis, ...].astype(np.float32)
    expected = (expected + 80.0) / 80.0
    assert np.allclose(mel, expected)


# ---------------------------------------------------------------------------
# _predict_genre_heuristic  --  each branch
# ---------------------------------------------------------------------------


def _setup_genre_mocks(
    mocker: pytest.MonkeyPatch,
    *,
    spectral_centroid: float,
    bandwidth: float,
    zcr: float,
    mfcc_var: float,
    mfcc_row0_mean: float,
    tempo: float,
    harmonic_ratio: float,
) -> tuple[np.ndarray, int]:
    """Helper: set up all librosa mocks for _predict_genre_heuristic.

    Returns (y, sr) that are consistent with the provided heuristics.

    The mfccs mock returns an array with shape (13, 5) where each row has
    variance ``mfcc_var`` and the first row has mean ``mfcc_row0_mean``.
    This ensures ``np.mean(np.var(mfccs, axis=1)) == mfcc_var``.
    """
    sr = 22050
    mocker.patch(
        "librosa.feature.spectral_centroid",
        return_value=np.array([[spectral_centroid]]),
    )
    mocker.patch(
        "librosa.feature.spectral_bandwidth",
        return_value=np.array([[bandwidth]]),
    )
    mocker.patch(
        "librosa.feature.zero_crossing_rate",
        return_value=np.array([[zcr]]),
    )
    # Build mfccs with shape (13, 5) where each row has the requested variance
    # For variance v with n=5, use values: [-2s, -s, 0, s, 2s] where s = sqrt(v/2)
    # mean = 0, sum((x-m)^2) = (4+1+0+1+4)*s^2 = 10*s^2 = 10*v/2 = 5v, var = 5v/5 = v ✓
    num_mfcc_coeffs = 13
    s = np.sqrt(mfcc_var / 2.0) if mfcc_var > 0 else 0.0
    row_template = np.array([-2.0, -1.0, 0.0, 1.0, 2.0], dtype=np.float64) * s
    mfccs = np.tile(row_template, (num_mfcc_coeffs, 1))
    mfccs[0, :] = mfccs[0, :] - np.mean(mfccs[0, :]) + mfcc_row0_mean
    mocker.patch("librosa.feature.mfcc", return_value=mfccs)
    mocker.patch(
        "librosa.feature.rhythm.tempo",
        return_value=np.array([tempo]),
    )
    # Build y and harmonic components to yield the requested harmonic_ratio
    # harmonic_ratio = sum(|h|) / sum(|y|)
    # Let y = [1, 1, 1, 1], h_sum = harmonic_ratio * y_sum
    y_sum = 4.0
    h_sum = harmonic_ratio * y_sum
    p_sum = y_sum - h_sum
    harmonic = np.array([h_sum / 2, h_sum / 2])
    percussive = np.array([p_sum / 2, p_sum / 2])
    mocker.patch("librosa.effects.hpss", return_value=(harmonic, percussive))
    y = np.array([1.0, 1.0, 1.0, 1.0])
    return y, sr


def test_predict_genre_heuristic_metal(mocker: pytest.MonkeyPatch) -> None:
    """metal: fast, percussive_dominant, wide_band."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright (doesn't matter for metal)
        bandwidth=4000.0,  # wide_band > 3000
        zcr=0.05,
        mfcc_var=5.0,  # not complex (doesn't matter)
        mfcc_row0_mean=0.0,
        tempo=150.0,  # fast
        harmonic_ratio=0.2,  # percussive_dominant < 0.4
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "metal"
    assert confidence == 0.45


def test_predict_genre_heuristic_disco(mocker: pytest.MonkeyPatch) -> None:
    """disco: fast, bright, not percussive_dominant."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2600.0,  # bright > 2500
        bandwidth=2000.0,  # not wide_band (so metal fails)
        zcr=0.05,
        mfcc_var=5.0,
        mfcc_row0_mean=0.0,
        tempo=150.0,  # fast
        harmonic_ratio=0.6,  # not percussive_dominant >= 0.4
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "disco"
    assert confidence == 0.40


def test_predict_genre_heuristic_rock(mocker: pytest.MonkeyPatch) -> None:
    """rock: fast, not bright, complex_texture."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright <= 2500
        bandwidth=2000.0,  # not wide_band
        zcr=0.05,
        mfcc_var=20.0,  # complex_texture > 10
        mfcc_row0_mean=0.0,
        tempo=150.0,  # fast
        harmonic_ratio=0.6,  # not percussive_dominant
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "rock"
    assert confidence == 0.40


def test_predict_genre_heuristic_pop(mocker: pytest.MonkeyPatch) -> None:
    """pop: fast, not complex_texture (metal/disco/rock all fail)."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright
        bandwidth=2000.0,  # not wide_band
        zcr=0.05,
        mfcc_var=5.0,  # not complex_texture <= 10
        mfcc_row0_mean=0.0,
        tempo=150.0,  # fast
        harmonic_ratio=0.6,  # not percussive_dominant
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "pop"
    assert confidence == 0.35


def test_predict_genre_heuristic_jazz(mocker: pytest.MonkeyPatch) -> None:
    """jazz: bright, complex_texture, not fast."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2600.0,  # bright > 2500
        bandwidth=2000.0,
        zcr=0.05,
        mfcc_var=20.0,  # complex_texture > 10
        mfcc_row0_mean=0.0,
        tempo=100.0,  # not fast <= 120
        harmonic_ratio=0.6,
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "jazz"
    assert confidence == 0.40


def test_predict_genre_heuristic_classical(mocker: pytest.MonkeyPatch) -> None:
    """classical: bright, not complex_texture, not fast."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2600.0,  # bright > 2500
        bandwidth=2000.0,
        zcr=0.05,
        mfcc_var=5.0,  # not complex_texture <= 10
        mfcc_row0_mean=0.0,
        tempo=100.0,  # not fast <= 120
        harmonic_ratio=0.6,
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "classical"
    assert confidence == 0.40


def test_predict_genre_heuristic_hiphop(mocker: pytest.MonkeyPatch) -> None:
    """hiphop: not bright, tempo < 100, zcr > 0.07."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright <= 2500
        bandwidth=2000.0,
        zcr=0.08,  # > 0.07
        mfcc_var=5.0,
        mfcc_row0_mean=0.0,
        tempo=80.0,  # < 100
        harmonic_ratio=0.6,
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "hiphop"
    assert confidence == 0.35


def test_predict_genre_heuristic_blues(mocker: pytest.MonkeyPatch) -> None:
    """blues: not bright, not fast, zcr > 0.05 (hiphop fails because tempo >= 100)."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright
        bandwidth=2000.0,
        zcr=0.06,  # > 0.05, but <= 0.07 so hiphop fails
        mfcc_var=5.0,
        mfcc_row0_mean=0.0,
        tempo=110.0,  # not fast (<=120), but >= 100 so hiphop fails
        harmonic_ratio=0.6,
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "blues"
    assert confidence == 0.35


def test_predict_genre_heuristic_reggae(mocker: pytest.MonkeyPatch) -> None:
    """reggae: not fast, mfccs[0].mean() < -200."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright
        bandwidth=2000.0,
        zcr=0.03,  # <= 0.05 so blues fails
        mfcc_var=5.0,
        mfcc_row0_mean=-300.0,  # < -200
        tempo=100.0,  # not fast (<= 120)
        harmonic_ratio=0.6,
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "reggae"
    assert confidence == 0.35


def test_predict_genre_heuristic_default_country(mocker: pytest.MonkeyPatch) -> None:
    """When no other branch matches, default is 'country'."""
    y, sr = _setup_genre_mocks(
        mocker,
        spectral_centroid=2000.0,  # not bright
        bandwidth=2000.0,
        zcr=0.03,  # <= 0.05 so blues fails
        mfcc_var=5.0,
        mfcc_row0_mean=-100.0,  # >= -200 so reggae fails
        tempo=100.0,  # not fast
        harmonic_ratio=0.6,
    )

    genre, confidence = _predict_genre_heuristic(y, sr)

    assert genre == "country"
    assert confidence == 0.30


# ---------------------------------------------------------------------------
# _predict_mood_heuristic  --  each branch
# ---------------------------------------------------------------------------


def _setup_mood_mocks(
    mocker: pytest.MonkeyPatch,
    *,
    rms: float,
    tempo: float,
    spectral_centroid: float,
) -> tuple[np.ndarray, int]:
    """Helper: set up all librosa mocks for _predict_mood_heuristic."""
    sr = 22050
    mocker.patch("librosa.feature.rms", return_value=np.array([[rms]]))
    mocker.patch(
        "librosa.feature.rhythm.tempo",
        return_value=np.array([tempo]),
    )
    mocker.patch(
        "librosa.feature.spectral_centroid",
        return_value=np.array([[spectral_centroid]]),
    )
    y = np.array([0.5, -0.3, 0.1])
    return y, sr


def test_predict_mood_heuristic_aggressive(mocker: pytest.MonkeyPatch) -> None:
    """Aggressive: high_energy, fast, bright."""
    y, sr = _setup_mood_mocks(mocker, rms=0.2, tempo=130.0, spectral_centroid=2600.0)
    mood, confidence = _predict_mood_heuristic(y, sr)
    assert mood == "Aggressive"
    assert confidence == 0.45


def test_predict_mood_heuristic_passionate(mocker: pytest.MonkeyPatch) -> None:
    """Passionate: high_energy, fast, not bright."""
    y, sr = _setup_mood_mocks(mocker, rms=0.2, tempo=130.0, spectral_centroid=2000.0)
    mood, confidence = _predict_mood_heuristic(y, sr)
    assert mood == "Passionate"
    assert confidence == 0.40


def test_predict_mood_heuristic_cheerful(mocker: pytest.MonkeyPatch) -> None:
    """Cheerful: high_energy, not fast."""
    y, sr = _setup_mood_mocks(mocker, rms=0.2, tempo=100.0, spectral_centroid=2000.0)
    mood, confidence = _predict_mood_heuristic(y, sr)
    assert mood == "Cheerful"
    assert confidence == 0.35


def test_predict_mood_heuristic_quirky(mocker: pytest.MonkeyPatch) -> None:
    """Quirky: not high_energy, bright."""
    y, sr = _setup_mood_mocks(mocker, rms=0.05, tempo=100.0, spectral_centroid=2600.0)
    mood, confidence = _predict_mood_heuristic(y, sr)
    assert mood == "Quirky"
    assert confidence == 0.35


def test_predict_mood_heuristic_poignant(mocker: pytest.MonkeyPatch) -> None:
    """Poignant: not high_energy, not bright (the else clause)."""
    y, sr = _setup_mood_mocks(mocker, rms=0.05, tempo=100.0, spectral_centroid=2000.0)
    mood, confidence = _predict_mood_heuristic(y, sr)
    assert mood == "Poignant"
    assert confidence == 0.35


# ---------------------------------------------------------------------------
# MusicClassifier.predict_genre_and_mood
# ---------------------------------------------------------------------------


def test_predict_genre_and_mood_fallback_on_load_error(mocker: pytest.MonkeyPatch) -> None:
    """When audio loading fails, fallback defaults are returned."""
    classifier = MusicClassifier(model_dir=Path("/nonexistent"))
    mocker.patch(
        "vibecheck.analyzers.music_classifier.load_audio_safely",
        side_effect=Exception("load failure"),
    )
    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(
        Path("/nonexistent/file.mp3")
    )
    assert genre == "ambient"
    assert genre_conf == 0.5
    assert mood == "Calm"
    assert mood_conf == 0.5


def test_predict_genre_and_mood_with_onnx_success(mocker: pytest.MonkeyPatch) -> None:
    """When ONNX returns a result, genre comes from ONNX and mood from heuristics."""
    classifier = MusicClassifier(model_dir=Path("/nonexistent"))
    y = np.array([0.5, -0.3, 0.1])
    sr = 16000
    mocker.patch(
        "vibecheck.analyzers.music_classifier.load_audio_safely",
        return_value=(y, sr),
    )
    # Mock the ONNX method to return a known genre
    mocker.patch.object(classifier, "_predict_genre_onnx", return_value=("rock", 0.85))
    # Mock mood heuristic to return a known mood
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_mood_heuristic",
        return_value=("Aggressive", 0.45),
    )

    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(Path("/some/file.wav"))

    assert genre == "rock"
    assert genre_conf == 0.85
    assert mood == "Aggressive"
    assert mood_conf == 0.45


def test_predict_genre_and_mood_onnx_none_fallsback_to_heuristic(
    mocker: pytest.MonkeyPatch,
) -> None:
    """When ONNX returns None, genre is predicted via heuristics."""
    classifier = MusicClassifier(model_dir=Path("/nonexistent"))
    y = np.array([0.5, -0.3, 0.1])
    sr = 16000
    mocker.patch(
        "vibecheck.analyzers.music_classifier.load_audio_safely",
        return_value=(y, sr),
    )
    mocker.patch.object(classifier, "_predict_genre_onnx", return_value=None)
    # Mock heuristic genre
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_genre_heuristic",
        return_value=("jazz", 0.40),
    )
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_mood_heuristic",
        return_value=("Quirky", 0.35),
    )

    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(Path("/some/file.wav"))

    assert genre == "jazz"
    assert genre_conf == 0.40
    assert mood == "Quirky"
    assert mood_conf == 0.35


# ---------------------------------------------------------------------------
# MusicClassifier._predict_genre_onnx
# ---------------------------------------------------------------------------


def test_predict_genre_onnx_returns_none_when_models_missing(
    mocker: pytest.MonkeyPatch,
) -> None:
    """_predict_genre_onnx returns None when model files do not exist."""
    classifier = MusicClassifier(model_dir=Path("/nonexistent"))
    y = np.array([0.5, -0.3, 0.1])

    result = classifier._predict_genre_onnx(y)

    assert result is None


# ---------------------------------------------------------------------------
# Existing integration-style tests (real librosa calls)
# ---------------------------------------------------------------------------


def test_music_classifier_heuristic_returns_reasonable_values(tmp_path: Path) -> None:
    """Validate that heuristic predictions return expected types and ranges."""
    wav_path = _create_sine_wav(tmp_path / "test_sine.wav", duration=2.0, frequency=440.0)
    classifier = MusicClassifier(model_dir=tmp_path)
    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(wav_path)
    assert isinstance(genre, str)
    assert isinstance(mood, str)
    assert 0.0 <= genre_conf <= 1.0
    assert 0.0 <= mood_conf <= 1.0
    assert len(genre) > 0
    assert len(mood) > 0


def test_music_classifier_fallback_on_load_error(tmp_path: Path) -> None:
    """Validate fallback defaults when audio file cannot be loaded."""
    classifier = MusicClassifier(model_dir=tmp_path)
    file_path = tmp_path / "mock_track.mp3"
    file_path.write_bytes(b"")
    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(file_path)
    assert genre == "ambient"
    assert genre_conf == 0.5
    assert mood == "Calm"
    assert mood_conf == 0.5


# ---------------------------------------------------------------------------
# ONNX inference failure — uncovered except block (lines 295-326)
# ---------------------------------------------------------------------------


def test_predict_genre_onnx_returns_none_when_inference_fails(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """_predict_genre_onnx returns None when ONNX InferenceSession raises."""
    model_dir = tmp_path / "models"
    model_dir.mkdir(parents=True)
    (model_dir / "discogs-effnet-bsdynamic-1.onnx").write_bytes(b"")
    (model_dir / "mtg_jamendo_genre-discogs-effnet-1.onnx").write_bytes(b"")

    classifier = MusicClassifier(model_dir=model_dir)
    y = np.zeros((16000,), dtype=np.float64)

    # Mock the mel spectrogram to return a valid shape so we pass that step
    mocker.patch(
        "vibecheck.analyzers.music_classifier._compute_mel_spectrogram",
        return_value=np.zeros((1, 128, 96), dtype=np.float32),
    )
    # Make onnxruntime.InferenceSession raise an exception
    mocker.patch(
        "onnxruntime.InferenceSession",
        side_effect=RuntimeError("ONNX model failed to load"),
    )

    result = classifier._predict_genre_onnx(y)

    assert result is None


def test_onnx_inference_failure_falls_back_to_heuristic(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When ONNX models exist but inference raises, fall back to heuristics.

    This test exercises the full predict_genre_and_mood code path where
    _predict_genre_onnx raises an exception (lines 295-326), ensuring the
    except block is covered and the heuristic fallback is invoked.
    """
    model_dir = tmp_path / "models"
    model_dir.mkdir(parents=True)
    (model_dir / "discogs-effnet-bsdynamic-1.onnx").write_bytes(b"")
    (model_dir / "mtg_jamendo_genre-discogs-effnet-1.onnx").write_bytes(b"")

    classifier = MusicClassifier(model_dir=model_dir)
    y = np.array([0.5, -0.3, 0.1])
    sr = 16000

    mocker.patch(
        "vibecheck.analyzers.music_classifier.load_audio_safely",
        return_value=(y, sr),
    )
    # Mock mel spectrogram to pass the computation step
    mocker.patch(
        "vibecheck.analyzers.music_classifier._compute_mel_spectrogram",
        return_value=np.zeros((1, 128, 96), dtype=np.float32),
    )
    # Make onnxruntime.InferenceSession raise to trigger the except block
    mocker.patch(
        "onnxruntime.InferenceSession",
        side_effect=RuntimeError("ONNX inference failure"),
    )
    # Mock the heuristic fallbacks so we can verify they are called
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_genre_heuristic",
        return_value=("jazz", 0.40),
    )
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_mood_heuristic",
        return_value=("Quirky", 0.35),
    )

    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(tmp_path / "dummy.wav")

    assert genre == "jazz"
    assert genre_conf == 0.40
    assert mood == "Quirky"
    assert mood_conf == 0.35


def test_onnx_inference_partial_failure_in_stage_two(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When embedding succeeds but classifier session fails, fall back.

    Stage 1 (embedding) passes, but Stage 2 (classifier session) raises.
    The except block catches the error and returns None.
    """
    model_dir = tmp_path / "models"
    model_dir.mkdir(parents=True)
    (model_dir / "discogs-effnet-bsdynamic-1.onnx").write_bytes(b"")
    (model_dir / "mtg_jamendo_genre-discogs-effnet-1.onnx").write_bytes(b"")

    classifier = MusicClassifier(model_dir=model_dir)
    y = np.array([0.5, -0.3, 0.1])
    sr = 16000

    mocker.patch(
        "vibecheck.analyzers.music_classifier.load_audio_safely",
        return_value=(y, sr),
    )
    mocker.patch(
        "vibecheck.analyzers.music_classifier._compute_mel_spectrogram",
        return_value=np.zeros((1, 128, 96), dtype=np.float32),
    )
    # First call to InferenceSession (embedding) succeeds
    mock_embedding_session = mocker.MagicMock()
    mock_embedding_session.get_inputs.return_value = [mocker.MagicMock()]
    mock_embedding_session.get_inputs.return_value[0].name = "input"
    mock_embedding_session.get_outputs.return_value = [
        mocker.MagicMock(),
        mocker.MagicMock(),
    ]
    mock_embedding_session.get_outputs.return_value[1].name = "output"
    mock_embedding_session.run.return_value = [np.zeros((1, 1280), dtype=np.float32)]

    # Second call to InferenceSession (classifier) raises
    mock_classifier_session = mocker.MagicMock()
    mock_classifier_session.get_inputs.side_effect = RuntimeError("Classifier session corrupted")

    mocker.patch(
        "onnxruntime.InferenceSession",
        side_effect=[
            mock_embedding_session,
            mock_classifier_session,
        ],
    )

    # Mock heuristics for fallback
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_genre_heuristic",
        return_value=("rock", 0.40),
    )
    mocker.patch(
        "vibecheck.analyzers.music_classifier._predict_mood_heuristic",
        return_value=("Passionate", 0.40),
    )

    genre, genre_conf, mood, mood_conf = classifier.predict_genre_and_mood(tmp_path / "partial.wav")

    assert genre == "rock"
    assert genre_conf == 0.40
    assert mood == "Passionate"
    assert mood_conf == 0.40
