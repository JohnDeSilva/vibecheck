#!/usr/bin/env bash
set -euo pipefail

# Build Vibecheck as a macOS .app bundle using PyInstaller

APP_NAME="Vibecheck"
VERSION="${VERSION:-0.1.0}"
DIST_DIR="dist"
BUILD_DIR="build"

echo "Building $APP_NAME v$VERSION for macOS..."

# Clean previous builds
rm -rf "$DIST_DIR" "$BUILD_DIR"

# Run PyInstaller
uv run pyinstaller \
    --name "$APP_NAME" \
    --windowed \
    --onefile \
    --noconfirm \
    --clean \
    --icon resources/icon.icns \
    --osx-bundle-identifier com.vibecheck.app \
    --add-data "src/vibecheck:src/vibecheck" \
    --hidden-import PySide6.QtCore \
    --hidden-import PySide6.QtWidgets \
    --hidden-import PySide6.QtMultimedia \
    --hidden-import PySide6.QtGui \
    --hidden-import mutagen \
    --hidden-import librosa \
    --hidden-import soundfile \
    --hidden-import sqlalchemy \
    --hidden-import alembic \
    --hidden-import loguru \
    --hidden-import onnxruntime \
    --collect-submodules vibecheck \
    src/vibecheck/__main__.py

# Create DMG
DMG_NAME="${APP_NAME}-${VERSION}.dmg"
create-dmg \
    --volname "$APP_NAME" \
    --volicon resources/icon.icns \
    --window-pos 200 120 \
    --window-size 600 400 \
    --icon-size 100 \
    --icon "$APP_NAME.app" 175 190 \
    --hide-extension "$APP_NAME.app" \
    --app-drop-link 425 190 \
    "$DIST_DIR/$DMG_NAME" \
    "$DIST_DIR/$APP_NAME.app"

echo "macOS build complete: $DIST_DIR/$DMG_NAME"
