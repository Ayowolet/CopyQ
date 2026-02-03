#!/bin/bash
# Complete packaging script: build + create DMG

set -e

echo "📦 Complete CopyQ-NG Packaging Script"
echo "======================================"
echo ""

# Build the app
./scripts/build_macos.sh

echo ""
echo "======================================"
echo ""

# Create DMG
./scripts/create_dmg.sh

echo ""
echo "✅ Packaging complete!"
echo ""
echo "You can now distribute: CopyQ-NG-1.0.0.dmg"
