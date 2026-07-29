"""Check for updates, download releases, and apply in-place updates.

Update strategy:
  - On launch, check GitHub Releases API for newer version matching the current
    release channel (beta → pre-releases, main → stable only).
  - If found, prompt the user with release notes and a download button.
  - On macOS: download the .dmg, detach the old .app from /Applications,
    mount the DMG, copy the new .app, and relaunch.
  - Settings (~/.vibecheck/) and library databases (user-chosen library folders)
    are never touched during updates.
"""

import json
import platform
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loguru import logger

from vibecheck.utils.paths import get_app_data_directory

GITHUB_REPO: str = "vibecheck/vibecheck"
RELEASES_API_URL: str = f"https://api.github.com/repos/{GITHUB_REPO}/releases"
CURRENT_VERSION: str = "0.1.0"

# macOS .app bundle metadata
APP_BUNDLE_ID: str = "com.vibecheck.app"
APP_NAME: str = "Vibecheck"


@dataclass(frozen=True)
class ReleaseInfo:
    """Information about a GitHub release."""

    tag_name: str
    version: str
    is_prerelease: bool
    body: str
    download_url: str | None


def _parse_version(tag_name: str) -> str:
    """Extract version string from a git tag (e.g. 'v1.2.3' -> '1.2.3')."""
    return tag_name.lstrip("v")


def _compare_versions(version_a: str, version_b: str) -> int:
    """Compare two semver strings. Returns -1, 0, or 1."""
    parts_a = [int(x) for x in version_a.split(".")]
    parts_b = [int(x) for x in version_b.split(".")]
    for part_a, part_b in zip(parts_a, parts_b):
        if part_a < part_b:
            return -1
        if part_a > part_b:
            return 1
    return 0


def _get_app_data_directory() -> Path:
    """Return the path to the application data directory (~/.vibecheck/)."""
    return get_app_data_directory()


def _get_current_channel() -> str:
    """Determine the update channel based on the current release classifier.

    Beta releases have 'b' in the version, RCs have 'rc'.
    Stable releases are plain semver.
    """
    if "b" in CURRENT_VERSION:
        return "beta"
    if "rc" in CURRENT_VERSION:
        return "rc"
    return "stable"


def fetch_latest_release(channel: str) -> ReleaseInfo | None:
    """Fetch the latest release from GitHub matching the given channel.

    Args:
        channel: One of 'stable', 'rc', 'beta'.

    Returns:
        ReleaseInfo if a newer version is found, None otherwise.
    """
    try:
        logger.debug("Fetching releases from {}", RELEASES_API_URL)
        request = urllib.request.Request(
            RELEASES_API_URL,
            headers={"Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            releases: list[dict[str, Any]] = json.loads(response.read().decode())
    except Exception as exception:
        logger.warning("Failed to fetch releases: {}", exception)
        return None

    for release in releases:
        tag_name: str = release["tag_name"]
        is_prerelease: bool = release["prerelease"]
        version: str = _parse_version(tag_name)

        # Filter by channel
        if channel == "stable" and is_prerelease:
            continue
        if channel == "rc" and "rc" not in version:
            continue
        if channel == "beta" and "b" not in version and "rc" not in version:
            continue

        # Only consider newer versions
        if _compare_versions(version, CURRENT_VERSION) <= 0:
            continue

        # Find the appropriate asset download URL
        download_url: str | None = None
        system: str = platform.system().lower()
        for asset in release.get("assets", []):
            asset_name: str = asset["name"]
            if system == "darwin" and asset_name.endswith(".dmg"):
                download_url = asset["browser_download_url"]
                break
            if system == "linux" and asset_name.endswith(".AppImage"):
                download_url = asset["browser_download_url"]
                break

        return ReleaseInfo(
            tag_name=tag_name,
            version=version,
            is_prerelease=is_prerelease,
            body=release.get("body", ""),
            download_url=download_url,
        )

    return None


def check_for_update() -> ReleaseInfo | None:
    """Check for a newer version on the current channel.

    Returns:
        ReleaseInfo if an update is available, None otherwise.
    """
    channel: str = _get_current_channel()
    logger.info("Checking for updates (channel: {})", channel)
    return fetch_latest_release(channel)


def download_release(release_info: ReleaseInfo, download_directory: Path) -> Path | None:
    """Download a release asset to a local directory.

    Args:
        release_info: The release to download.
        download_directory: Directory to save the downloaded file.

    Returns:
        Path to the downloaded file, or None on failure.
    """
    if release_info.download_url is None:
        logger.error("No download URL available for release {}", release_info.tag_name)
        return None

    download_directory.mkdir(parents=True, exist_ok=True)
    file_name: str = release_info.download_url.rsplit("/", 1)[-1]
    destination_path: Path = download_directory / file_name

    logger.info("Downloading {} from {}", file_name, release_info.download_url)
    try:
        urllib.request.urlretrieve(release_info.download_url, destination_path)
        logger.info("Downloaded to {}", destination_path)
        return destination_path
    except Exception as exception:
        logger.error("Download failed: {}", exception)
        return None


def _install_macos(downloaded_file: Path) -> bool:
    """Install the update on macOS by replacing the .app bundle.

    Steps:
      1. Detach the running app (user must quit).
      2. Mount the .dmg.
      3. Copy the new .app to /Applications.
      4. Detach the DMG.

    Returns:
        True if installation succeeded.
    """
    try:
        # Mount the DMG
        mount_result = subprocess.run(
            ["hdiutil", "attach", str(downloaded_file), "-nobrowse", "-mountrandom", "/tmp"],
            capture_output=True,
            text=True,
            check=True,
        )
        mount_point: str = ""
        for line in mount_result.stdout.splitlines():
            if "/Volumes" in line:
                mount_point = line.split("\t")[-1].strip()
                break

        if not mount_point:
            logger.error("Could not find DMG mount point")
            return False

        # Find the .app inside the DMG
        app_source: Path = Path(mount_point) / f"{APP_NAME}.app"
        if not app_source.exists():
            logger.error(".app not found in DMG at {}", app_source)
            subprocess.run(["hdiutil", "detach", mount_point], check=False)
            return False

        # Destination in /Applications
        app_destination: Path = Path("/Applications") / f"{APP_NAME}.app"

        # Remove old version
        if app_destination.exists():
            shutil.rmtree(app_destination)

        # Copy new version
        shutil.copytree(app_source, app_destination, symlinks=True)

        # Detach DMG
        subprocess.run(["hdiutil", "detach", mount_point], check=False)

        logger.info("Installed update to {}", app_destination)
        return True

    except Exception as exception:
        logger.error("macOS update installation failed: {}", exception)
        return False


def _install_linux(downloaded_file: Path) -> bool:
    """Install the update on Linux by replacing the .AppImage.

    The AppImage is placed in ~/.local/bin/ for the current user
    (no sudo required).

    Returns:
        True if installation succeeded.
    """
    try:
        install_directory: Path = Path.home() / ".local" / "bin"
        install_directory.mkdir(parents=True, exist_ok=True)

        destination: Path = install_directory / f"{APP_NAME}.AppImage"

        # Remove old version
        if destination.exists():
            destination.unlink()

        # Copy new version
        shutil.copy2(downloaded_file, destination)
        destination.chmod(0o755)

        logger.info("Installed update to {}", destination)
        return True

    except Exception as exception:
        logger.error("Linux update installation failed: {}", exception)
        return False


def apply_update(downloaded_file: Path) -> bool:
    """Install a downloaded update for the current platform.

    Args:
        downloaded_file: Path to the downloaded .dmg or .AppImage.

    Returns:
        True if the update was applied successfully.
    """
    system: str = platform.system()
    logger.info("Applying update on {} from {}", system, downloaded_file)

    if system == "Darwin":
        return _install_macos(downloaded_file)
    if system == "Linux":
        return _install_linux(downloaded_file)

    logger.error("Unsupported platform: {}", system)
    return False


def relaunch_application() -> None:
    """Relaunch the application after an update.

    On macOS, opens the .app in /Applications.
    On Linux, runs the AppImage from ~/.local/bin/.
    """
    system: str = platform.system()
    try:
        if system == "Darwin":
            app_path: Path = Path("/Applications") / f"{APP_NAME}.app"
            subprocess.Popen(["open", str(app_path)])
        elif system == "Linux":
            app_image: Path = Path.home() / ".local" / "bin" / f"{APP_NAME}.AppImage"
            if app_image.exists():
                subprocess.Popen([str(app_image)])
    except Exception as exception:
        logger.error("Relaunch failed: {}", exception)

    sys.exit(0)
