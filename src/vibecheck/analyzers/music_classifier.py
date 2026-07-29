"""Music genre classification via onnxruntime + discogs-effnet embeddings."""

from pathlib import Path

import numpy as np
from loguru import logger

from vibecheck.analyzers.features import load_audio_safely

_MTG_JAMENDO_GENRES: list[str] = [
    "60s",
    "70s",
    "80s",
    "90s",
    "acidjazz",
    "alternative",
    "alternativerock",
    "ambient",
    "atmospheric",
    "blues",
    "bluesrock",
    "bossanova",
    "breakbeat",
    "celtic",
    "chanson",
    "chillout",
    "choir",
    "classical",
    "classicrock",
    "club",
    "contemporary",
    "country",
    "dance",
    "darkambient",
    "darkwave",
    "deephouse",
    "disco",
    "downtempo",
    "drumnbass",
    "dub",
    "dubstep",
    "easylistening",
    "edm",
    "electronic",
    "electronica",
    "electropop",
    "ethno",
    "eurodance",
    "experimental",
    "folk",
    "funk",
    "fusion",
    "groove",
    "grunge",
    "hard",
    "hardrock",
    "hiphop",
    "house",
    "idm",
    "improvisation",
    "indie",
    "industrial",
    "instrumentalpop",
    "instrumentalrock",
    "jazz",
    "jazzfusion",
    "latin",
    "lounge",
    "medieval",
    "metal",
    "minimal",
    "newage",
    "newwave",
    "orchestral",
    "pop",
    "popfolk",
    "poprock",
    "postrock",
    "progressive",
    "psychedelic",
    "punkrock",
    "rap",
    "reggae",
    "rnb",
    "rock",
    "rocknroll",
    "singersongwriter",
    "soul",
    "soundtrack",
    "swing",
    "symphonic",
    "synthpop",
    "techno",
    "trance",
    "triphop",
    "world",
    "worldfusion",
]

_EMBEDDING_INPUT_NAME: str = "serving_default_melspectrogram"
_EMBEDDING_OUTPUT_NAME: str = "PartitionedCall:1"
_CLASSIFIER_INPUT_NAME: str = "model/Placeholder"
_CLASSIFIER_OUTPUT_NAME: str = "model/Sigmoid"

_N_FFT: int = 512
_HOP_LENGTH: int = 256
_N_MELS: int = 96
_N_FRAMES: int = 128
_TARGET_SR: int = 16000


def _compute_mel_spectrogram(y: np.ndarray) -> np.ndarray:
    """Compute mel-spectrogram matching Essentia's TensorflowInputEffnetDiscogs.

    Args:
        y: Audio array at 16 kHz.

    Returns:
        Mel-spectrogram of shape (1, 128, 96).
    """
    import librosa

    mel = librosa.feature.melspectrogram(
        y=y,
        sr=_TARGET_SR,
        n_fft=_N_FFT,
        hop_length=_HOP_LENGTH,
        n_mels=_N_MELS,
        fmax=_TARGET_SR // 2,
        power=2.0,
    )
    mel = librosa.power_to_db(mel, ref=np.max, top_db=80.0)
    mel = (mel + 80.0) / 80.0

    if mel.shape[1] < _N_FRAMES:
        pad_width = _N_FRAMES - mel.shape[1]
        mel = np.pad(mel, ((0, 0), (0, pad_width)), mode="constant", constant_values=0.0)
    else:
        mel = mel[:, :_N_FRAMES]

    return mel.T[np.newaxis, ...].astype(np.float32)


def _predict_genre_heuristic(y: np.ndarray, sr: int) -> tuple[str, float]:
    """Predict genre using librosa spectral features.

    Returns:
        Tuple of (predicted_genre, confidence).
    """
    import librosa

    spectral_centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
    bandwidth = float(np.mean(librosa.feature.spectral_bandwidth(y=y, sr=sr)))
    zcr = float(np.mean(librosa.feature.zero_crossing_rate(y)))
    mfccs = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    mfcc_var = float(np.mean(np.var(mfccs, axis=1)))
    tempo = float(librosa.feature.rhythm.tempo(y=y, sr=sr)[0])
    harmonic, percussive = librosa.effects.hpss(y)
    harmonic_ratio = float(np.sum(np.abs(harmonic)) / (np.sum(np.abs(y)) + 1e-6))

    bright = spectral_centroid > 2500
    fast = tempo > 120
    complex_texture = mfcc_var > 10
    percussive_dominant = harmonic_ratio < 0.4
    wide_band = bandwidth > 3000

    if fast and percussive_dominant and wide_band:
        predicted_genre = "metal"
        confidence = 0.45
    elif fast and bright and not percussive_dominant:
        predicted_genre = "disco"
        confidence = 0.40
    elif fast and not bright and complex_texture:
        predicted_genre = "rock"
        confidence = 0.40
    elif fast and not complex_texture:
        predicted_genre = "pop"
        confidence = 0.35
    elif bright and complex_texture and not fast:
        predicted_genre = "jazz"
        confidence = 0.40
    elif bright and not complex_texture:
        predicted_genre = "classical"
        confidence = 0.40
    elif not bright and tempo < 100 and zcr > 0.07:
        predicted_genre = "hiphop"
        confidence = 0.35
    elif not bright and not fast and zcr > 0.05:
        predicted_genre = "blues"
        confidence = 0.35
    elif not fast and mfccs[0].mean() < -200:
        predicted_genre = "reggae"
        confidence = 0.35
    else:
        predicted_genre = "country"
        confidence = 0.30

    return predicted_genre, confidence


def _predict_mood_heuristic(y: np.ndarray, sr: int) -> tuple[str, float]:
    """Predict mood using energy and tempo features.

    Returns:
        Tuple of (predicted_mood, confidence).
    """
    import librosa

    rms = float(np.mean(librosa.feature.rms(y=y)))
    tempo = float(librosa.feature.rhythm.tempo(y=y, sr=sr)[0])
    spectral_centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))

    high_energy = rms > 0.1
    fast = tempo > 120
    bright = spectral_centroid > 2500

    if high_energy and fast and bright:
        predicted_mood = "Aggressive"
        confidence = 0.45
    elif high_energy and fast:
        predicted_mood = "Passionate"
        confidence = 0.40
    elif high_energy and not fast:
        predicted_mood = "Cheerful"
        confidence = 0.35
    elif not high_energy and bright:
        predicted_mood = "Quirky"
        confidence = 0.35
    else:
        predicted_mood = "Poignant"
        confidence = 0.35

    return predicted_mood, confidence


class MusicClassifier:
    """Classifies music genre using ONNX models via onnxruntime.

    Uses a two-stage pipeline:
        1. discogs-effnet embedding model (mel-spectrogram -> 1280-d vector)
        2. MTG-Jamendo genre classification head (1280-d -> 87 genre scores)
    """

    def __init__(self, model_dir: Path | None = None) -> None:
        """Initialize the classifier.

        Args:
            model_dir: Directory containing the ONNX model files.
        """
        self.model_dir = model_dir or Path.home() / ".vibecheck" / "models"

    def predict_genre_and_mood(self, file_path: Path) -> tuple[str, float, str, float]:
        """Predict the genre and mood of an audio file.

        Uses the ONNX pipeline when models are available; falls back to
        librosa heuristics otherwise.

        Args:
            file_path: Absolute path to the audio file.

        Returns:
            Tuple of (predicted_genre, genre_confidence, predicted_mood, mood_confidence).
        """
        logger.debug("Running music classification for {}", file_path)

        try:
            y, sr = load_audio_safely(file_path, target_sample_rate=_TARGET_SR)
        except Exception as exception:
            logger.error("Failed to load audio for classification: {}", exception)
            return "ambient", 0.5, "Calm", 0.5

        genre_result = self._predict_genre_onnx(y)
        if genre_result is not None:
            predicted_genre, genre_confidence = genre_result
        else:
            predicted_genre, genre_confidence = _predict_genre_heuristic(y, sr)

        predicted_mood, mood_confidence = _predict_mood_heuristic(y, sr)

        return predicted_genre, genre_confidence, predicted_mood, mood_confidence

    def _predict_genre_onnx(self, y: np.ndarray) -> tuple[str, float] | None:
        """Run the ONNX genre classification pipeline.

        Returns:
            (genre, confidence) or None if models are missing or inference fails.
        """
        embedding_path = self.model_dir / "discogs-effnet-bsdynamic-1.onnx"
        classifier_path = self.model_dir / "mtg_jamendo_genre-discogs-effnet-1.onnx"

        if not embedding_path.exists() or not classifier_path.exists():
            logger.debug("ONNX models not found at {}, using heuristics.", self.model_dir)
            return None

        try:
            import onnxruntime as ort

            mel = _compute_mel_spectrogram(y)

            # --- Stage 1: compute embeddings ---
            embedding_session = ort.InferenceSession(str(embedding_path))
            embedding_input_name = embedding_session.get_inputs()[0].name
            embedding_output_name = embedding_session.get_outputs()[1].name
            embeddings = embedding_session.run(
                [embedding_output_name], {embedding_input_name: mel}
            )[0]
            embeddings = embeddings.reshape(1, -1)

            # --- Stage 2: classify genre ---
            classifier_session = ort.InferenceSession(str(classifier_path))
            classifier_input_name = classifier_session.get_inputs()[0].name
            classifier_output_name = classifier_session.get_outputs()[0].name
            scores = classifier_session.run(
                [classifier_output_name], {classifier_input_name: embeddings}
            )[0]
            scores = scores.flatten()

            best_idx = int(scores.argmax())
            confidence = float(scores[best_idx])
            predicted_genre = _MTG_JAMENDO_GENRES[best_idx]

            return predicted_genre, confidence

        except Exception as exception:
            logger.warning("ONNX genre inference failed: {}", exception)
            return None
