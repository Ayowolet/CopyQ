#!/bin/bash
# Build CopyQ-NG for macOS using PyInstaller

set -e  # Exit on error

echo "🔨 Building CopyQ-NG for macOS..."

# Check if poetry is installed
if ! command -v poetry &> /dev/null; then
    echo "❌ Poetry not found. Please install Poetry first."
    exit 1
fi

# Check if pyinstaller is installed
if ! poetry run pyinstaller --version &> /dev/null; then
    echo "📦 Installing PyInstaller..."
    poetry add --group dev pyinstaller
fi

# Clean previous builds
echo "🧹 Cleaning previous builds..."
rm -rf build dist *.spec.backup

# Build with PyInstaller
echo "🏗️  Building with PyInstaller..."
poetry run pyinstaller copyqng.spec

# Check if build succeeded
if [ -d "dist/CopyQ-NG.app" ]; then
    echo "✅ Build successful!"
    echo ""
    echo "Application bundle created at: dist/CopyQ-NG.app"
    echo ""
    echo "To test the app:"
    echo "  open dist/CopyQ-NG.app"
    echo ""
    echo "To create a DMG installer:"
    echo "  ./scripts/create_dmg.sh"
else
    echo "❌ Build failed. Check the output above for errors."
    exit 1
fi
