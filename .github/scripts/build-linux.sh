#!/usr/bin/env bash
set -euo pipefail

# Build Vibecheck as a Linux .AppImage using PyInstaller + appimagetool

APP_NAME="Vibecheck"
VERSION="${VERSION:-0.1.0}"
DIST_DIR="dist"
BUILD_DIR="build"

echo "Building $APP_NAME v$VERSION for Linux..."

# Clean previous builds
rm -rf "$DIST_DIR" "$BUILD_DIR"

# Run PyInstaller
# Note: --add-data includes the alembic directory so migration scripts are
# available inside the frozen bundle at runtime.
uv run pyinstaller \
    --name "$APP_NAME" \
    --windowed \
    --onefile \
    --noconfirm \
    --clean \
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

# Verify the executable was created
if [ ! -f "$DIST_DIR/$APP_NAME" ] && [ ! -d "$DIST_DIR/$APP_NAME" ]; then
    echo "ERROR: executable was not created by PyInstaller"
    ls -la "$DIST_DIR/"
    exit 1
fi

# Build AppDir structure for appimagetool
APPDIR="$DIST_DIR/$APP_NAME.AppDir"
mkdir -p "$APPDIR/usr/bin"
mkdir -p "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/icons/hicolor/256x256/apps"

# Copy PyInstaller build output (one-file mode produces a single binary)
if [ -f "$DIST_DIR/$APP_NAME" ]; then
    cp "$DIST_DIR/$APP_NAME" "$APPDIR/usr/bin/"
else
    # one-dir mode — copy the directory contents
    cp -r "$DIST_DIR/$APP_NAME"/* "$APPDIR/usr/bin/"
fi

# Copy icon if it exists, otherwise use a placeholder
if [ -f resources/icon.png ]; then
    cp resources/icon.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/vibecheck.png"
fi

# Create .desktop file
cat > "$APPDIR/usr/share/applications/vibecheck.desktop" << EOF
[Desktop Entry]
Name=Vibecheck
Comment=Organize and analyze your background music and sound effects library
Exec=vibecheck
Icon=vibecheck
Terminal=false
Type=Application
Categories=AudioVideo;Audio;
EOF

# Create AppRun
cat > "$APPDIR/AppRun" << 'APPRUN'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "${0}")")"
export PATH="${HERE}/usr/bin:${PATH}"
export LD_LIBRARY_PATH="${HERE}/usr/lib:${LD_LIBRARY_PATH}"
exec "${HERE}/usr/bin/Vibecheck" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

# Build AppImage
APPIMAGE_NAME="${APP_NAME}-${VERSION}.AppImage"
if command -v appimagetool &> /dev/null; then
    appimagetool "$APPDIR" "$DIST_DIR/$APPIMAGE_NAME"
else
    # Download appimagetool
    echo "appimagetool not found, downloading..."
    wget -q "https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage" -O /tmp/appimagetool
    chmod +x /tmp/appimagetool
    /tmp/appimagetool "$APPDIR" "$DIST_DIR/$APPIMAGE_NAME"
fi

echo "Linux build complete: $DIST_DIR/$APPIMAGE_NAME"
