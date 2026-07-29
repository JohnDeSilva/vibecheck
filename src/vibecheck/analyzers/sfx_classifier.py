"""SFX audio classification combining librosa heuristics and YAMNet ONNX inference."""

from pathlib import Path

import numpy as np
from loguru import logger

from vibecheck.analyzers.features import compute_peak_and_loudness, load_audio_safely


class SfxClassifier:
    """Classifies sound effects using librosa heuristics and YAMNet ONNX models."""

    def __init__(self, model_path: Path | None = None) -> None:
        """Initialize the SFX classifier.

        Args:
            model_path: Optional path to the yamnet.onnx file.
        """
        self.model_path = model_path or Path.home() / ".vibecheck" / "models" / "yamnet.onnx"
        self._session = None

    def classify_sfx(self, file_path: Path) -> tuple[str, float, str, str, float, float]:
        """Perform sound effect classification on an audio file.

        Args:
            file_path: Absolute path to the audio file.

        Returns:
            Tuple of (category, confidence, alt_categories, duration_category, peak, loudness).
        """
        logger.debug("Classifying SFX for {}", file_path)

        # 1. Load audio and compute basic features
        y, sr = load_audio_safely(file_path)
        peak, loudness = compute_peak_and_loudness(y)
        duration = len(y) / sr

        # 2. Heuristic: Duration bucket
        if duration < 0.5:
            duration_category = "very_short"
        elif duration < 3.0:
            duration_category = "short"
        elif duration < 15.0:
            duration_category = "medium"
        else:
            duration_category = "long"

        # Heuristic: Attack Profile / Category guess
        if duration < 1.5:
            # Short sounds are transient in nature (impacts/foley click/keys)
            predicted_category = "Impact" if duration < 0.5 else "Foley"
        else:
            # Longer sounds are classified based on onset strength
            import librosa

            onset_env = librosa.onset.onset_strength(y=y, sr=sr)
            if len(onset_env) > 0 and float(np.max(onset_env)) > 0.1:
                predicted_category = "Foley"
            else:
                predicted_category = "Ambience"

        category_confidence = 0.5
        alt_categories = "Impact (30%), Whoosh (20%)"

        # 3. YAMNet ONNX inference if model exists
        if self.model_path.exists():
            try:
                import onnxruntime as ort

                session = self._session
                if session is None:
                    options = ort.SessionOptions()
                    options.log_severity_level = 3
                    session = ort.InferenceSession(str(self.model_path), options)
                    self._session = session

                y_16k = librosa.resample(y, orig_sr=sr, target_sr=16000)

                input_name = session.get_inputs()[0].name
                outputs = session.run(None, {input_name: y_16k.astype(np.float32)})
                scores = outputs[0]

                mean_scores = scores.mean(axis=0)
                top_indices = np.argsort(mean_scores)[::-1][:3]

                # Mapping subset of AudioSet class indices to app categories
                # 310: Whoosh/Swoosh, 325: Impact, 137: Footstep, 141: Foley
                audioset_mapping = {
                    137: "Footsteps",
                    325: "Impact",
                    310: "Whoosh",
                    141: "Foley",
                }

                mapped_results = []
                for idx in top_indices:
                    score = float(mean_scores[idx])
                    cat = audioset_mapping.get(int(idx), None)
                    if cat:
                        mapped_results.append((cat, score))

                if mapped_results:
                    mapped_results.sort(key=lambda x: x[1], reverse=True)
                    predicted_category = mapped_results[0][0]
                    category_confidence = mapped_results[0][1]

                    alts = [f"{c} ({int(s * 100)}%)" for c, s in mapped_results[1:]]
                    alt_categories = ", ".join(alts) if alts else "None"

            except Exception as exception:
                logger.error(
                    "YAMNet classification failed, falling back to heuristics: {}", exception
                )

        return (
            predicted_category,
            category_confidence,
            alt_categories,
            duration_category,
            peak,
            loudness,
        )
