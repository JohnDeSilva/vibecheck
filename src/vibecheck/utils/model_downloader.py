"""Download and symlink pre-trained audio analysis models."""

import os
import ssl
import urllib.request
from pathlib import Path
from typing import Final

from loguru import logger

FEATURE_EXTRACTORS_BASE_URL: Final[str] = "https://essentia.upf.edu/models/feature-extractors"

CLASSIFICATION_HEADS_BASE_URL: Final[str] = "https://essentia.upf.edu/models/classification-heads"

ESSENTIA_MODELS: Final[dict[str, str]] = {
    "discogs-effnet-bsdynamic-1.onnx": (
        f"{FEATURE_EXTRACTORS_BASE_URL}/discogs-effnet/discogs-effnet-bsdynamic-1.onnx"
    ),
    "mtg_jamendo_genre-discogs-effnet-1.onnx": (
        f"{CLASSIFICATION_HEADS_BASE_URL}/mtg_jamendo_genre/mtg_jamendo_genre-discogs-effnet-1.onnx"
    ),
}

GLOBAL_MODELS_DIR: Final[Path] = Path.home() / ".vibecheck" / "models"


def _download_file(url: str, destination: Path, ssl_context: ssl.SSLContext) -> None:
    """Download a file from *url* to *destination* with progress reporting."""
    response = urllib.request.urlopen(url, context=ssl_context)
    content_length = response.getheader("Content-Length")
    total_size = int(content_length) if content_length else 0
    downloaded = 0

    with open(destination, "wb") as dest_file:
        while chunk := response.read(8192):
            dest_file.write(chunk)
            downloaded += len(chunk)
            if total_size > 0:
                percent = min(100.0, downloaded / total_size * 100.0)
                logger.debug("Download progress: {:.1f}%", percent)


def ensure_models_downloaded() -> Path:
    """Download missing analysis models to ``~/.vibecheck/models/``.

    Downloads the Discogs-EffNet embedding model and the MTG-Jamendo genre
    classification head, both in ONNX format for onnxruntime inference.

    Returns:
        Path to the global models directory.
    """
    GLOBAL_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    for model_filename, download_url in ESSENTIA_MODELS.items():
        model_path = GLOBAL_MODELS_DIR / model_filename
        if model_path.exists():
            logger.debug(
                "Model {} already exists at {}, skipping download.",
                model_filename,
                model_path,
            )
            continue

        logger.info("Downloading model {} from {}...", model_filename, download_url)
        try:
            _download_file(download_url, model_path, ssl_context)
            logger.info("Successfully downloaded {}.", model_filename)
        except Exception as exception:
            logger.error("Failed to download model {}: {}", model_filename, exception)
            if model_path.exists():
                model_path.unlink()

    return GLOBAL_MODELS_DIR


def ensure_models_symlink(library_root: Path) -> Path:
    """Create or verify the symlink from ``library/.config/models`` to
    ``~/.vibecheck/models``.

    Args:
        library_root: Root path of the audio library.

    Returns:
        Resolved path to the models directory that will be used.
    """
    config_models = library_root / ".config" / "models"

    if config_models.is_symlink():
        if config_models.resolve() == GLOBAL_MODELS_DIR:
            logger.debug(
                "Symlink {} already points to {}.",
                config_models,
                GLOBAL_MODELS_DIR,
            )
            return GLOBAL_MODELS_DIR
        logger.info(
            "Replacing symlink {} -> {}.",
            config_models,
            GLOBAL_MODELS_DIR,
        )
        config_models.unlink()

    elif config_models.exists():
        if config_models.is_dir():
            logger.warning(
                "Library .config/models is a regular directory, not a "
                "symlink. Models will not be shared with other libraries. "
                "Remove it manually to enable model sharing."
            )
            return config_models
        config_models.unlink()

    config_models.parent.mkdir(parents=True, exist_ok=True)
    relative_target = os.path.relpath(GLOBAL_MODELS_DIR, config_models.parent)
    config_models.symlink_to(relative_target, target_is_directory=True)
    logger.info("Created symlink {} -> {}.", config_models, GLOBAL_MODELS_DIR)
    return GLOBAL_MODELS_DIR
