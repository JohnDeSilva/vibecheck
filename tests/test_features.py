"""Tests for the audio features extraction module."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from vibecheck.analyzers.features import (
    compute_danceability,
    compute_energy,
    compute_peak_and_loudness,
    estimate_key,
    extract_tempo_and_beat,
    load_audio_safely,
)

# ---------------------------------------------------------------------------
# Existing integration-style test (real librosa calls, synthetic WAV file)
# ---------------------------------------------------------------------------


def test_features_on_sine_wave(
    tmp_path: Path, test_wav_factory: Callable[[Path, float, float], Path]
) -> None:
    """Validate feature extraction values on a known sine wave (A440)."""
    # A440 has frequency 440Hz, 1.0 second duration
    wav_path = test_wav_factory(tmp_path / "sine.wav", 1.0, 440.0)

    y, sr = load_audio_safely(wav_path)
    assert sr == 22050
    assert len(y) > 0

    # Key estimation
    key = estimate_key(y, sr)
    assert key != "Unknown"

    # Energy of sine wave
    energy = compute_energy(y)
    assert energy > 0.0

    # Peak & Loudness
    peak, loudness = compute_peak_and_loudness(y)
    assert round(peak, 1) == 1.0
    assert loudness > -10.0

    # Tempo & Danceability
    tempo = extract_tempo_and_beat(y, sr)
    assert tempo > 0.0

    danceability = compute_danceability(y, sr)
    assert 0.0 <= danceability <= 1.0


# ---------------------------------------------------------------------------
# load_audio_safely
# ---------------------------------------------------------------------------


def test_load_audio_safely_soundfile_path(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """load_audio_safely uses soundfile when it succeeds."""
    test_file = tmp_path / "test.wav"
    test_file.write_bytes(b"dummy")
    mock_data = np.array([0.5, -0.3, 0.1, -0.2], dtype=np.float64)
    mock_sr = 44100
    mocker.patch("vibecheck.analyzers.features.sf.read", return_value=(mock_data, mock_sr))

    y, sr = load_audio_safely(test_file)

    assert sr == 22050  # resampled to target
    assert isinstance(y, np.ndarray)
    assert len(y) > 0


def test_load_audio_safely_librosa_fallback(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """load_audio_safely falls back to librosa when soundfile raises."""
    test_file = tmp_path / "test.mp3"
    test_file.write_bytes(b"dummy")
    mocker.patch(
        "vibecheck.analyzers.features.sf.read", side_effect=Exception("unsupported format")
    )
    mock_data = np.array([0.5, -0.3], dtype=np.float64)
    mock_sr = 22050
    mocker.patch("vibecheck.analyzers.features.librosa.load", return_value=(mock_data, mock_sr))

    y, sr = load_audio_safely(test_file)

    assert sr == 22050
    assert isinstance(y, np.ndarray)
    assert len(y) > 0


# ---------------------------------------------------------------------------
# extract_tempo_and_beat
# ---------------------------------------------------------------------------


def test_extract_tempo_and_beat_with_float_tempo(mocker: pytest.MonkeyPatch) -> None:
    """extract_tempo_and_beat returns the float value when librosa returns a float."""
    y = np.array([0.5, -0.3, 0.1])
    sr = 22050
    mocker.patch(
        "vibecheck.analyzers.features.librosa.onset.onset_strength",
        return_value=np.array([0.1, 0.2]),
    )
    mocker.patch(
        "vibecheck.analyzers.features.librosa.beat.beat_track",
        return_value=(120.0, np.array([1, 2, 3])),
    )

    tempo = extract_tempo_and_beat(y, sr)

    assert tempo == 120.0


def test_extract_tempo_and_beat_with_ndarray_tempo(mocker: pytest.MonkeyPatch) -> None:
    """extract_tempo_and_beat extracts the first element when tempo is an ndarray."""
    y = np.array([0.5, -0.3, 0.1])
    sr = 22050
    mocker.patch(
        "vibecheck.analyzers.features.librosa.onset.onset_strength",
        return_value=np.array([0.1, 0.2]),
    )
    mocker.patch(
        "vibecheck.analyzers.features.librosa.beat.beat_track",
        return_value=(np.array([150.0]), np.array([1, 2, 3])),
    )

    tempo = extract_tempo_and_beat(y, sr)

    assert tempo == 150.0


def test_extract_tempo_and_beat_returns_default_on_exception(
    mocker: pytest.MonkeyPatch,
) -> None:
    """extract_tempo_and_beat returns 120.0 when librosa raises an exception."""
    y = np.array([0.5, -0.3])
    sr = 22050
    mocker.patch(
        "vibecheck.analyzers.features.librosa.onset.onset_strength",
        side_effect=Exception("onset computation failed"),
    )

    tempo = extract_tempo_and_beat(y, sr)

    assert tempo == 120.0


# ---------------------------------------------------------------------------
# estimate_key
# ---------------------------------------------------------------------------


def test_estimate_key_with_major_key_dominance(mocker: pytest.MonkeyPatch) -> None:
    """estimate_key returns 'C maj' when chroma matches major profile at shift 0."""
    y = np.array([0.5, -0.3, 0.1])
    sr = 22050
    # C major profile as chroma mean → perfect correlation at shift 0 → "C maj"
    major_profile = np.array(
        [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
    )
    # chroma_cqt returns shape (12, n_frames); we provide a single frame
    mocker.patch(
        "vibecheck.analyzers.features.librosa.feature.chroma_cqt",
        return_value=major_profile.reshape(12, 1),
    )

    key = estimate_key(y, sr)

    assert key == "C maj"


def test_estimate_key_with_minor_key_dominance(mocker: pytest.MonkeyPatch) -> None:
    """estimate_key returns 'C min' when chroma matches minor profile at shift 0."""
    y = np.array([0.5, -0.3, 0.1])
    sr = 22050
    # C minor profile as chroma mean → perfect correlation at shift 0 → "C min"
    minor_profile = np.array(
        [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
    )
    mocker.patch(
        "vibecheck.analyzers.features.librosa.feature.chroma_cqt",
        return_value=minor_profile.reshape(12, 1),
    )

    key = estimate_key(y, sr)

    assert key == "C min"


def test_estimate_key_returns_unknown_on_exception(mocker: pytest.MonkeyPatch) -> None:
    """estimate_key returns 'Unknown' when librosa raises an exception."""
    y = np.array([0.5, -0.3])
    sr = 22050
    mocker.patch(
        "vibecheck.analyzers.features.librosa.feature.chroma_cqt",
        side_effect=Exception("chroma computation failed"),
    )

    key = estimate_key(y, sr)

    assert key == "Unknown"


# ---------------------------------------------------------------------------
# compute_energy
# ---------------------------------------------------------------------------


def test_compute_energy_with_known_audio(mocker: pytest.MonkeyPatch) -> None:
    """compute_energy returns the mean RMS value from librosa output."""
    y = np.array([0.5, -0.3, 0.1])
    # librosa.feature.rms returns shape (1, n_frames); mean of [[0.4, 0.6]] = 0.5
    mocker.patch(
        "vibecheck.analyzers.features.librosa.feature.rms",
        return_value=np.array([[0.4, 0.6]]),
    )

    energy = compute_energy(y)

    assert energy == 0.5


def test_compute_energy_returns_zero_on_exception(mocker: pytest.MonkeyPatch) -> None:
    """compute_energy returns 0.0 when librosa raises an exception."""
    y = np.array([0.5, -0.3])
    mocker.patch(
        "vibecheck.analyzers.features.librosa.feature.rms",
        side_effect=Exception("rms failed"),
    )

    energy = compute_energy(y)

    assert energy == 0.0


# ---------------------------------------------------------------------------
# compute_danceability
# ---------------------------------------------------------------------------


def test_compute_danceability_with_known_data(mocker: pytest.MonkeyPatch) -> None:
    """compute_danceability returns a value in [0.0, 1.0] for valid input."""
    y = np.array([0.5, -0.3, 0.1, 0.2, -0.1])
    sr = 22050
    # onset_strength returns (n_frames,)
    mocker.patch(
        "vibecheck.analyzers.features.librosa.onset.onset_strength",
        return_value=np.array([0.1, 0.2, 0.15]),
    )
    # tempogram returns shape (n_bins, n_frames)
    # With a single dominant bin, tempogram_mean is mostly zero except one peak
    tempogram = np.zeros((10, 3))
    tempogram[3, :] = [0.8, 0.9, 1.0]
    mocker.patch(
        "vibecheck.analyzers.features.librosa.feature.tempogram",
        return_value=tempogram,
    )
    # sum(tempogram_mean) ~ 0.27, max(tempogram_mean) ~ 0.27, ratio ~ 1.0 * 10 = 10 capped to 1.0
    danceability = compute_danceability(y, sr)

    assert 0.0 <= danceability <= 1.0
    assert danceability > 0.9  # highly danceable with dominant periodicity


def test_compute_danceability_returns_zero_on_exception(mocker: pytest.MonkeyPatch) -> None:
    """compute_danceability returns 0.0 when librosa raises an exception."""
    y = np.array([0.5, -0.3])
    sr = 22050
    mocker.patch(
        "vibecheck.analyzers.features.librosa.onset.onset_strength",
        side_effect=Exception("onset failed"),
    )

    danceability = compute_danceability(y, sr)

    assert danceability == 0.0


# ---------------------------------------------------------------------------
# compute_peak_and_loudness
# ---------------------------------------------------------------------------


def test_compute_peak_and_loudness_with_known_audio() -> None:
    """compute_peak_and_loudness returns correct peak (1.0) and loudness for full-scale audio."""
    # DC at 1.0 → peak = 1.0, rms = 1.0, loudness = 20*log10(1.0) ≈ 0.0
    y = np.array([1.0, 1.0, 1.0, 1.0])

    peak, loudness = compute_peak_and_loudness(y)

    assert peak == 1.0
    # rms = 1.0, 20*log10(1) = 0
    # Due to 1e-6 epsilon inside log10, a DC signal yields a very small positive value
    assert loudness == pytest.approx(0.0, abs=1e-4)


def test_compute_peak_and_loudness_with_sine_wave() -> None:
    """compute_peak_and_loudness works with a real sine wave."""
    t = np.linspace(0, 1, 44100, endpoint=False)
    y = 0.5 * np.sin(2 * np.pi * 440 * t)

    peak, loudness = compute_peak_and_loudness(y)

    assert peak == pytest.approx(0.5, abs=1e-6)
    assert loudness < 0.0  # less than 0 dBFS


def test_compute_peak_and_loudness_returns_defaults_on_exception() -> None:
    """compute_peak_and_loudness returns (0.0, -60.0) when the array is empty."""
    y = np.array([], dtype=np.float64)

    peak, loudness = compute_peak_and_loudness(y)

    # np.max of empty array raises, caught by the exception handler
    assert peak == 0.0
    assert loudness == -60.0
