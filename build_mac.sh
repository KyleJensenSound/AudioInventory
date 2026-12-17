#!/bin/bash
# Builds dist/AudioInventory.app (run on a Mac with Python 3 from python.org installed)
set -e
cd "$(dirname "$0")"
python3 -m pip install --upgrade pyinstaller
python3 stamp_build.py
# python.org's Python is "universal2": then build one app for both Apple silicon and Intel Macs
ARCH=()
if python3 -c "import sysconfig, sys; sys.exit(0 if 'universal2' in sysconfig.get_platform() else 1)"; then
  ARCH=(--target-arch universal2)
fi
python3 -m PyInstaller --noconfirm --clean --windowed --name AudioInventory --icon icons/AudioInventory.icns --osx-bundle-identifier com.kylejensensounddesign.audioinventory "${ARCH[@]}" --hidden-import inventory.webserver --hidden-import inventory.webpage --hidden-import inventory.mdns --hidden-import inventory.selfcert --hidden-import inventory.winfirewall AudioInventory.py
echo
echo "Done. Drag dist/AudioInventory.app to /Applications."
echo "First launch: right-click the app > Open (it is not signed by Apple)."
