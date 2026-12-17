#!/bin/bash
# Builds the Mac installer: dist/AudioInventory-<version>.dmg
# Run on a Mac with Python 3 from python.org installed. Uses only tools built into macOS.
set -euo pipefail
cd "$(dirname "$0")"

./build_mac.sh

VERSION=$(python3 -c "import inventory; print(inventory.__version__)")
BUILD=$(python3 -c "import inventory; print(inventory.__build__)")
APP="dist/AudioInventory.app"
PLIST="$APP/Contents/Info.plist"

# name, version and copyright that Finder and "About" show
plutil -replace CFBundleName -string "Audio Inventory" "$PLIST"
plutil -replace CFBundleDisplayName -string "Audio Inventory" "$PLIST"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$BUILD" "$PLIST"
plutil -replace NSHumanReadableCopyright -string "Copyright (c) 2026 Kyle Jensen Sound Design, All Rights Reserved" "$PLIST"
plutil -replace LSApplicationCategoryType -string "public.app-category.business" "$PLIST"
plutil -replace LSMinimumSystemVersion -string "10.13" "$PLIST"
# changing Info.plist invalidates the signature PyInstaller made, so sign again (ad hoc, no Apple ID needed)
codesign --force --deep --sign - "$APP"

# the disk image: the app plus a shortcut to Applications to drag it onto
STAGE="dist/dmg-contents"
DMG="dist/AudioInventory-$VERSION.dmg"
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
ditto "$APP" "$STAGE/Audio Inventory.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Audio Inventory $VERSION" -srcfolder "$STAGE" -fs HFS+ \
  -format UDZO -imagekey zlib-level=9 -ov "$DMG"
rm -rf "$STAGE"

echo
echo "Done: $DMG"
echo "Open it and drag Audio Inventory onto Applications."
