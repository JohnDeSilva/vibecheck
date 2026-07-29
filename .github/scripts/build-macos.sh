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
# Note: --add-data includes the alembic directory (with migration scripts and
# env.py) as package data so that Alembic can find them at runtime inside the
# frozen bundle.
uv run pyinstaller \
    --name "$APP_NAME" \
    --windowed \
    --onefile \
    --noconfirm \
    --clean \
    --icon resources/icon.icns \
    --osx-bundle-identifier com.vibecheck.app \
    --add-data "src/vibecheck/alembic:vibecheck/alembic" \
    --add-data "src/vibecheck/models:vibecheck/models" \
    --hidden-import PySide6.QtCore \
    --hidden-import PySide6.QtWidgets \
    --hidden-import PySide6.QtMultimedia \
    --hidden-import PySide6.QtGui \
    --hidden-import mutagen \
    --hidden-import librosa \
    --hidden-import soundfile \
    --hidden-import sqlalchemy \
    --hidden-import alembic \
    --hidden-import alembic.runtime.environment \
    --hidden-import alembic.ddl.sqlite \
    --hidden-import loguru \
    --hidden-import onnxruntime \
    --hidden-import importlib.resources \
    --collect-submodules vibecheck \
    --collect-submodules sqlalchemy \
    src/vibecheck/__main__.py

# Verify the .app was created
if [ ! -d "$DIST_DIR/$APP_NAME.app" ]; then
    echo "ERROR: .app bundle was not created by PyInstaller"
    exit 1
fi

# Create DMG
DMG_NAME="${APP_NAME}-${VERSION}.dmg"
if command -v create-dmg &> /dev/null; then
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
else
    # Fallback: zip the .app
    echo "create-dmg not available, zipping .app instead"
    ditto -c -k --keepParent "$DIST_DIR/$APP_NAME.app" "$DIST_DIR/$DMG_NAME"
fi

echo "macOS build complete: $DIST_DIR/$DMG_NAME"
