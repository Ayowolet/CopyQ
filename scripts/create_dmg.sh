#!/bin/bash
# Create DMG installer for CopyQ-NG

set -e  # Exit on error

APP_NAME="CopyQ-NG"
VERSION="1.0.0"
DMG_NAME="${APP_NAME}-${VERSION}.dmg"
DMG_TEMP="${APP_NAME}-temp.dmg"

echo "📦 Creating DMG installer for ${APP_NAME}..."

# Check if app bundle exists
if [ ! -d "dist/${APP_NAME}.app" ]; then
    echo "❌ App bundle not found at dist/${APP_NAME}.app"
    echo "Please run ./scripts/build_macos.sh first"
    exit 1
fi

# Create temporary DMG directory
echo "🗂️  Preparing DMG contents..."
rm -rf dmg_temp
mkdir dmg_temp

# Copy app to temp directory
cp -r "dist/${APP_NAME}.app" dmg_temp/

# Create Applications symlink
ln -s /Applications dmg_temp/Applications

# Create DMG
echo "💿 Creating DMG..."
rm -f "${DMG_NAME}" "${DMG_TEMP}"

hdiutil create -volname "${APP_NAME}" \
    -srcfolder dmg_temp \
    -ov -format UDRW \
    "${DMG_TEMP}"

# Mount the DMG
echo "🔧 Mounting DMG..."
MOUNT_DIR="/Volumes/${APP_NAME}"
hdiutil attach "${DMG_TEMP}" -readwrite -noverify -noautoopen

# Wait for mount
sleep 2

# Set window properties (optional, requires AppleScript)
if command -v osascript &> /dev/null; then
    echo "🎨 Setting DMG appearance..."
    osascript <<EOF || true
tell application "Finder"
    tell disk "${APP_NAME}"
        open
        set current view of container window to icon view
        set toolbar visible of container window to false
        set statusbar visible of container window to false
        set the bounds of container window to {100, 100, 600, 400}
        set theViewOptions to the icon view options of container window
        set arrangement of theViewOptions to not arranged
        set icon size of theViewOptions to 128
        set position of item "${APP_NAME}.app" of container window to {120, 120}
        set position of item "Applications" of container window to {380, 120}
        update without registering applications
        delay 1
    end tell
end tell
EOF
fi

# Unmount
echo "🔓 Unmounting DMG..."
hdiutil detach "${MOUNT_DIR}" || true
sleep 2

# Compress DMG
echo "🗜️  Compressing DMG..."
hdiutil convert "${DMG_TEMP}" \
    -format UDZO \
    -o "${DMG_NAME}"

# Clean up
rm -rf dmg_temp "${DMG_TEMP}"

if [ -f "${DMG_NAME}" ]; then
    echo "✅ DMG created successfully!"
    echo ""
    echo "Installer: ${DMG_NAME}"
    echo "Size: $(du -h "${DMG_NAME}" | cut -f1)"
    echo ""
    echo "To test the installer:"
    echo "  open ${DMG_NAME}"
else
    echo "❌ DMG creation failed"
    exit 1
fi
