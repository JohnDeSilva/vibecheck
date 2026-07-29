"""Librosa and SoundFile wrapper for audio feature extraction."""

from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from loguru import logger


def load_audio_safely(file_path: Path, target_sample_rate: int = 22050) -> tuple[np.ndarray, int]:
    """Load an audio file using soundfile first, falling back to librosa.

    Args:
        file_path: Absolute path to the audio file.
        target_sample_rate: Target sample rate for resampling.

    Returns:
        Tuple of (y, sr) where y is the float audio array and sr is the sample rate.
    """
    try:
        # Try loading using soundfile first (fast and handles WAV/FLAC cleanly)
        data, sample_rate = sf.read(str(file_path))
        # Convert to mono if stereo
        if len(data.shape) > 1:
            data = data.mean(axis=1)
        # Resample if sample rate doesn't match target
        if sample_rate != target_sample_rate:
            data = librosa.resample(data, orig_sr=sample_rate, target_sr=target_sample_rate)
        return data, target_sample_rate
    except Exception as exception:
        logger.debug("SoundFile load failed, falling back to librosa: {}", exception)
        # Fallback to librosa (handles MP3/AAC via audioread)
        data, sample_rate = librosa.load(str(file_path), sr=target_sample_rate, mono=True)
        return data, int(sample_rate)


def extract_tempo_and_beat(y: np.ndarray, sr: int) -> float:
    """Compute the tempo (BPM) of the audio array.

    Args:
        y: Audio numpy array.
        sr: Sample rate.

    Returns:
        Estimated tempo as float.
    """
    try:
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        tempo, _ = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr)
        # Handle librosa shape formats
        if isinstance(tempo, np.ndarray):
            val = float(tempo[0]) if len(tempo) > 0 else 120.0
        else:
            val = float(tempo)
        return val
    except Exception as exception:
        logger.warning("Failed to estimate tempo: {}", exception)
        return 120.0


def estimate_key(y: np.ndarray, sr: int) -> str:
    """Estimate the musical key of the audio using chroma profiling.

    Args:
        y: Audio numpy array.
        sr: Sample rate.

    Returns:
        String representing the key, e.g. "C maj" or "A min".
    """
    try:
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
        chroma_mean = chroma.mean(axis=1)

        # 12 notes starting at C
        notes = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

        # Major and minor key profile templates (Krumhansl-Schmuckler)
        major_profile = np.array(
            [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
        )
        minor_profile = np.array(
            [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
        )

        best_major_idx = 0
        best_major_corr = -1.0
        best_minor_idx = 0
        best_minor_corr = -1.0

        for shift in range(12):
            shifted_profile = np.roll(chroma_mean, -shift)

            major_corr = float(np.corrcoef(shifted_profile, major_profile)[0, 1])
            if major_corr > best_major_corr:
                best_major_corr = major_corr
                best_major_idx = shift

            minor_corr = float(np.corrcoef(shifted_profile, minor_profile)[0, 1])
            if minor_corr > best_minor_corr:
                best_minor_corr = minor_corr
                best_minor_idx = shift

        if best_major_corr >= best_minor_corr:
            return f"{notes[best_major_idx]} maj"
        else:
            return f"{notes[best_minor_idx]} min"
    except Exception as exception:
        logger.warning("Failed to estimate key: {}", exception)
        return "Unknown"


def compute_energy(y: np.ndarray) -> float:
    """Compute the average RMS energy of the audio.

    Args:
        y: Audio numpy array.

    Returns:
        Energy value as a float.
    """
    try:
        rms = librosa.feature.rms(y=y)
        return float(np.mean(rms))
    except Exception as exception:
        logger.warning("Failed to compute energy: {}", exception)
        return 0.0


def compute_danceability(y: np.ndarray, sr: int) -> float:
    """Compute a danceability heuristic based on tempo/beat consistency.

    Args:
        y: Audio numpy array.
        sr: Sample rate.

    Returns:
        Danceability score between 0.0 and 1.0.
    """
    try:
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        tempogram = librosa.feature.tempogram(onset_envelope=onset_env, sr=sr)
        tempogram_mean = tempogram.mean(axis=1)
        danceability = float(np.max(tempogram_mean) / (np.sum(tempogram_mean) + 1e-6))
        return min(max(danceability * 10, 0.0), 1.0)
    except Exception as exception:
        logger.warning("Failed to compute danceability: {}", exception)
        return 0.0


def compute_peak_and_loudness(y: np.ndarray) -> tuple[float, float]:
    """Compute the peak level and loudness (dBFS relative to peak).

    Args:
        y: Audio numpy array.

    Returns:
        Tuple of (peak_level, loudness_db).
    """
    try:
        peak = float(np.max(np.abs(y)))
        rms = float(np.sqrt(np.mean(y**2)))
        loudness = float(20 * np.log10(rms + 1e-6))
        return peak, loudness
    except Exception as exception:
        logger.warning("Failed to compute peak/loudness: {}", exception)
        return 0.0, -60.0
