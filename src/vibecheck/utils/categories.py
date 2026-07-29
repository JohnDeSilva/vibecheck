"""Load and edit SFX taxonomy configurations for category classification."""

import tomllib
from pathlib import Path

from loguru import logger

from vibecheck.utils.paths import get_app_data_directory

DEFAULT_CATEGORIES: dict[str, list[str]] = {
    "Ambience": ["Indoor", "Outdoor", "Nature", "City", "Room Tone"],
    "Footsteps": ["Concrete", "Grass", "Wood", "Carpet", "Gravel", "Snow"],
    "Impact": ["Explosion", "Punch", "Hit", "Crash", "Break", "Metal"],
    "Whoosh": ["Swoosh", "Riser", "Downer", "Glide", "Pass-by"],
    "UI": ["Click", "Beep", "Alert", "Alarm", "Notification"],
    "Foley": ["Cloth", "Door", "Kitchen", "Paper", "Keys"],
    "Weapons": ["Gunshot", "Sword", "Laser", "Bow"],
    "Vehicle": ["Car", "Plane", "Train", "Engine", "Horn"],
    "Human": ["Crowd", "Breathing", "Heartbeat", "Applause", "Whisper"],
    "Machine": ["Engine", "Drone", "Motor", "Fan", "Generator"],
}


def get_categories_filepath() -> Path:
    """Return the absolute path to the SFX categories TOML file.

    If a library is currently open, this is located inside the library's
    '.config/' subfolder. Otherwise it falls back to the app data directory.
    """
    import vibecheck.session as db_session

    lib_root = db_session.get_library_root()
    if lib_root is not None:
        return lib_root / ".config" / "sfx_categories.toml"
    return get_app_data_directory() / "sfx_categories.toml"


def load_sfx_categories() -> dict[str, list[str]]:
    """Load SFX categories taxonomy from TOML configuration.

    If the file does not exist, it will write the default taxonomy first.
    """
    path = get_categories_filepath()
    if not path.exists():
        logger.info("SFX categories file not found, creating default at {}", path)
        save_sfx_categories(DEFAULT_CATEGORIES)
        return DEFAULT_CATEGORIES

    try:
        with open(path, "rb") as file:
            data = tomllib.load(file)

        categories: dict[str, list[str]] = {}
        for category_name, content in data.items():
            if isinstance(content, dict) and "subcategories" in content:
                subcategories = content["subcategories"]
                if isinstance(subcategories, list):
                    categories[category_name] = [str(sub) for sub in subcategories]

        return categories
    except Exception as exception:
        logger.error("Failed to load SFX categories from {}: {}", path, exception)
        return DEFAULT_CATEGORIES


def save_sfx_categories(categories: dict[str, list[str]]) -> bool:
    """Save SFX categories dictionary to TOML format.

    Args:
        categories: Taxonomy map of category -> list of subcategories.

    Returns:
        True if successfully written, False otherwise.
    """
    path = get_categories_filepath()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        for category_name, subcategories in categories.items():
            lines.append(f"[{category_name}]")
            subcategories_string = ", ".join(f'"{sub}"' for sub in subcategories)
            lines.append(f"subcategories = [{subcategories_string}]")
            lines.append("")

        path.write_text("\n".join(lines), encoding="utf-8")
        logger.debug("Successfully saved SFX categories to {}", path)
        return True
    except Exception as exception:
        logger.error("Failed to save SFX categories to {}: {}", path, exception)
        return False
