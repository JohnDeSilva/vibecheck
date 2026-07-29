"""Tests for the SFX classifier module."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from vibecheck.analyzers.sfx_classifier import SfxClassifier

# ---------------------------------------------------------------------------
# __init__
# ---------------------------------------------------------------------------


def test_sfx_classifier_init_default_model_path() -> None:
    """SfxClassifier uses the default model path when none is given."""
    classifier = SfxClassifier()
    expected = Path.home() / ".vibecheck" / "models" / "yamnet.onnx"
    assert classifier.model_path == expected


def test_sfx_classifier_init_provided_model_path(tmp_path: Path) -> None:
    """SfxClassifier uses the provided model path when given."""
    custom_path = tmp_path / "custom_yamnet.onnx"
    classifier = SfxClassifier(model_path=custom_path)
    assert classifier.model_path == custom_path


# ---------------------------------------------------------------------------
# classify_sfx  --  heuristic path (model does not exist)
# ---------------------------------------------------------------------------


def test_classify_sfx_very_short_impact_heuristic(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Short-duration (< 0.5 s) audio returns 'Impact' and 'very_short' category."""
    model_path = tmp_path / "nonexistent.onnx"
    classifier = SfxClassifier(model_path=model_path)

    # 0.2 s of audio at 22050 Hz = 4410 samples
    y = np.full(4410, 0.5, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, 22050),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.5, -12.0),
    )

    category, confidence, alt_categories, duration_category, peak, loudness = (
        classifier.classify_sfx(tmp_path / "impact.wav")
    )

    assert category == "Impact"
    assert duration_category == "very_short"
    assert 0.0 <= confidence <= 1.0
    assert isinstance(alt_categories, str)
    assert peak == 0.5
    assert loudness == -12.0


def test_classify_sfx_very_short_foley_heuristic(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Audio between 0.5 and 1.5 seconds returns 'Foley' and 'short' category."""
    model_path = tmp_path / "nonexistent.onnx"
    classifier = SfxClassifier(model_path=model_path)

    # 0.8 s of audio at 22050 Hz = 17640 samples
    y = np.full(17640, 0.3, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, 22050),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.3, -15.0),
    )

    category, confidence, alt_categories, duration_category, peak, loudness = (
        classifier.classify_sfx(tmp_path / "foley.wav")
    )

    assert category == "Foley"
    assert duration_category == "short"
    assert peak == 0.3
    assert loudness == -15.0


def test_classify_sfx_medium_duration_high_onset_foley(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Medium duration (>= 1.5 s) with high onset strength returns 'Foley'."""
    model_path = tmp_path / "nonexistent.onnx"
    classifier = SfxClassifier(model_path=model_path)

    # 5.0 s of audio at 22050 Hz
    y = np.full(5 * 22050, 0.3, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, 22050),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.3, -15.0),
    )
    # High onset strength → Foley
    mocker.patch(
        "librosa.onset.onset_strength",
        return_value=np.array([0.2, 0.5, 0.3]),
    )

    category, confidence, alt_categories, duration_category, peak, loudness = (
        classifier.classify_sfx(tmp_path / "medium_foley.wav")
    )

    assert category == "Foley"
    assert duration_category == "medium"
    assert peak == 0.3


def test_classify_sfx_medium_duration_low_onset_ambience(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Medium duration (>= 1.5 s) with low onset strength returns 'Ambience'."""
    model_path = tmp_path / "nonexistent.onnx"
    classifier = SfxClassifier(model_path=model_path)

    # 5.0 s of audio at 22050 Hz
    y = np.full(5 * 22050, 0.3, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, 22050),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.3, -15.0),
    )
    # Low onset strength → Ambience
    mocker.patch(
        "librosa.onset.onset_strength",
        return_value=np.array([0.01, 0.02, 0.01]),
    )

    category, confidence, alt_categories, duration_category, peak, loudness = (
        classifier.classify_sfx(tmp_path / "medium_ambience.wav")
    )

    assert category == "Ambience"
    assert duration_category == "medium"


# ---------------------------------------------------------------------------
# classify_sfx  --  YAMNet path (model exists)
# ---------------------------------------------------------------------------


def test_classify_sfx_with_yamnet_inference(mocker: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """When model exists and onnxruntime succeeds, YAMNet inference is used."""
    model_path = tmp_path / "yamnet.onnx"
    model_path.write_bytes(b"dummy onnx content")
    classifier = SfxClassifier(model_path=model_path)

    y = np.full(5 * 22050, 0.3, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, 22050),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.3, -15.0),
    )

    # Mock onnxruntime InferenceSession
    mock_session = mocker.MagicMock()
    mock_session.get_inputs.return_value = [mocker.MagicMock()]
    mock_session.get_inputs.return_value[0].name = "input_audio"
    # Return 1-frame scores: shape (1, 527) for AudioSet classes
    scores = np.zeros((1, 527), dtype=np.float32)
    scores[0, 325] = 0.9  # Impact
    scores[0, 141] = 0.7  # Foley
    scores[0, 310] = 0.5  # Whoosh
    mock_session.run.return_value = [scores]
    mocker.patch(
        "onnxruntime.InferenceSession",
        return_value=mock_session,
    )
    # Resample is called for YAMNet (16 kHz)
    mocker.patch(
        "librosa.resample",
        return_value=np.full(int(5 * 16000), 0.3, dtype=np.float64),
    )

    category, confidence, alt_categories, duration_category, peak, loudness = (
        classifier.classify_sfx(tmp_path / "yamnet_test.wav")
    )

    # Highest mapped class is Impact (index 325, score 0.9)
    assert category == "Impact"
    assert confidence == pytest.approx(0.9, abs=0.01)
    assert "Foley" in alt_categories or "Whoosh" in alt_categories
    assert duration_category == "medium"
    assert peak == 0.3
    assert loudness == -15.0


def test_classify_sfx_yamnet_fallback_on_exception(
    mocker: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When model exists but onnxruntime raises, falls back to heuristics."""
    model_path = tmp_path / "yamnet.onnx"
    model_path.write_bytes(b"dummy onnx content")
    classifier = SfxClassifier(model_path=model_path)

    y = np.full(5 * 22050, 0.3, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, 22050),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.3, -15.0),
    )
    mocker.patch(
        "librosa.onset.onset_strength",
        return_value=np.array([0.01, 0.02, 0.01]),
    )
    # Make onnxruntime.InferenceSession raise an exception
    mocker.patch(
        "onnxruntime.InferenceSession",
        side_effect=Exception("ONNX load failure"),
    )
    mocker.patch(
        "librosa.resample",
        return_value=np.full(int(5 * 16000), 0.3, dtype=np.float64),
    )

    category, confidence, alt_categories, duration_category, peak, loudness = (
        classifier.classify_sfx(tmp_path / "yamnet_fallback.wav")
    )

    # Falls back to heuristic → Ambience (low onset)
    assert category == "Ambience"
    assert duration_category == "medium"
    assert peak == 0.3
    assert loudness == -15.0


# ---------------------------------------------------------------------------
# Return-type check
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("duration", "onset_max", "expected_category", "expected_duration"),
    [
        (0.2, None, "Impact", "very_short"),
        (0.8, None, "Foley", "short"),
        (2.0, 0.5, "Foley", "short"),
        (2.0, 0.01, "Ambience", "short"),
        (10.0, 0.5, "Foley", "medium"),
        (10.0, 0.01, "Ambience", "medium"),
        (20.0, 0.5, "Foley", "long"),
        (20.0, 0.01, "Ambience", "long"),
    ],
)
def test_classify_sfx_all_return_types_correct(
    mocker: pytest.MonkeyPatch,
    tmp_path: Path,
    duration: float,
    onset_max: float | None,
    expected_category: str,
    expected_duration: str,
) -> None:
    """classify_sfx always returns a 6-tuple with correct types across all branches."""
    model_path = tmp_path / "nonexistent.onnx"
    classifier = SfxClassifier(model_path=model_path)

    sample_rate = 22050
    num_samples = int(duration * sample_rate)
    y = np.full(num_samples, 0.5, dtype=np.float64)
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.load_audio_safely",
        return_value=(y, sample_rate),
    )
    mocker.patch(
        "vibecheck.analyzers.sfx_classifier.compute_peak_and_loudness",
        return_value=(0.5, -12.0),
    )

    if onset_max is not None:
        mocker.patch(
            "librosa.onset.onset_strength",
            return_value=np.array([onset_max * 0.5, onset_max, onset_max * 0.3]),
        )

    result = classifier.classify_sfx(tmp_path / f"test_{duration}.wav")

    # Must be a 6-tuple
    assert isinstance(result, tuple)
    assert len(result) == 6

    category, confidence, alt_categories, duration_category, peak, loudness = result

    assert isinstance(category, str)
    assert isinstance(confidence, float)
    assert isinstance(alt_categories, str)
    assert isinstance(duration_category, str)
    assert isinstance(peak, float)
    assert isinstance(loudness, float)

    assert category == expected_category
    assert duration_category == expected_duration
    assert 0.0 <= confidence <= 1.0
    assert peak == 0.5
    assert loudness == -12.0


# ---------------------------------------------------------------------------
# Existing integration-style test (real audio via test_wav_factory)
# ---------------------------------------------------------------------------


def test_sfx_classifier_heuristics(
    tmp_path: Path, test_wav_factory: Callable[[Path, float, float], Path]
) -> None:
    """Validate that the heuristics fallback yields correct categories and durations."""
    classifier = SfxClassifier(model_path=tmp_path / "yamnet.onnx")

    # 1. Very short transient sound
    short_wav = test_wav_factory(tmp_path / "impact.wav", 0.2, 880.0)
    category, conf, alts, duration_cat, peak, loudness = classifier.classify_sfx(short_wav)
    assert duration_cat == "very_short"
    assert category in ("Impact", "Foley")
    assert peak > 0.0
    assert loudness > -30.0

    # 2. Long static tone
    long_wav = test_wav_factory(tmp_path / "ambience.wav", 4.0, 100.0)
    category, conf, alts, duration_cat, peak, loudness = classifier.classify_sfx(long_wav)
    assert duration_cat == "medium"
    assert category == "Ambience"
