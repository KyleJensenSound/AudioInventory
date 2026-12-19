#!/bin/bash
# Builds the Linux app (dist/AudioInventory) and its Debian package (dist/audioinventory_<version>_<arch>.deb).
# Run from the repository root on Debian or Ubuntu with: python3 python3-venv python3-dev python3-tk binutils
# (the GitHub workflow uses a Debian 12 container, so the app also runs on newer systems and on Arch).
set -euo pipefail
cd "$(dirname "$0")/../.."

python3 -m venv /tmp/ai-venv
/tmp/ai-venv/bin/pip install -q --upgrade pip pyinstaller
PY=/tmp/ai-venv/bin/python
$PY stamp_build.py
$PY -m PyInstaller --noconfirm --clean --windowed --name AudioInventory \
  --add-data inventory/fonts:inventory/fonts \
  --hidden-import inventory.webserver --hidden-import inventory.webpage --hidden-import inventory.mdns \
  --hidden-import inventory.selfcert --hidden-import inventory.winfirewall --hidden-import inventory.updater \
  --hidden-import inventory.autostart AudioInventory.py
test -f dist/AudioInventory/_internal/inventory/fonts/Lexend-Regular.ttf

# Use the computer's own X11 and font libraries, not copies from the build system: a newer Linux
# (Arch, Debian 13...) has font settings that an older bundled fontconfig can't read, and then Tk
# finds no fonts at all. The packages depend on these libraries instead.
for lib in libX11.so.6 libXau.so.6 libXdmcp.so.6 libXext.so.6 libXft.so.2 libXrender.so.1 libXss.so.1 \
           libfontconfig.so.1 libfreetype.so.6 libpng16.so.16 libbrotlicommon.so.1 libbrotlidec.so.1 \
           libbsd.so.0 libmd.so.0; do
  rm -f "dist/AudioInventory/_internal/$lib"
done

VERSION=$($PY -c "import inventory; print(inventory.__version__)")
ARCH=$(dpkg --print-architecture)
ROOT=$(mktemp -d)
mkdir -p "$ROOT/DEBIAN" "$ROOT/opt" "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/doc/audioinventory"
cp -a dist/AudioInventory "$ROOT/opt/audioinventory"
ln -s /opt/audioinventory/AudioInventory "$ROOT/usr/bin/audioinventory"
install -m 644 installer/linux/audioinventory.desktop "$ROOT/usr/share/applications/"
for s in 16 32 64 256; do
  install -D -m 644 "icons/icon-$s.png" "$ROOT/usr/share/icons/hicolor/${s}x${s}/apps/audioinventory.png"
done
{ cat LICENSE; printf '\n\nThe Lexend typeface (/opt/audioinventory/_internal/inventory/fonts):\n\n'
  cat inventory/fonts/OFL.txt; } > "$ROOT/usr/share/doc/audioinventory/copyright"
chmod 644 "$ROOT/usr/share/doc/audioinventory/copyright"

cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: audioinventory
Version: $VERSION
Section: misc
Priority: optional
Architecture: $ARCH
Installed-Size: $(du -sk "$ROOT" | cut -f1)
Depends: libc6 (>= 2.35), libx11-6, libxext6, libxrender1, libxft2, libxss1, libfontconfig1, libfreetype6
Recommends: cups-client, fonts-urw-base35
Maintainer: Kyle Jensen Sound Design <KyleJensenSound@users.noreply.github.com>
Homepage: https://github.com/KyleJensenSound/AudioInventory
Description: Audio equipment inventory with barcode labels and check-out
 Tracks audio equipment, checks it out to people, prints barcode labels for
 12 mm Brother P-Touch tape and imports and exports CSV files. It can also act
 as a web server so other computers, tablets and phones can use it in a browser.
CONTROL
cat > "$ROOT/DEBIAN/postinst" <<'SCRIPT'
#!/bin/sh
set -e
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
exit 0
SCRIPT
cp "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/postrm"
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/postrm"

dpkg-deb --root-owner-group -Zxz --build "$ROOT" "dist/audioinventory_${VERSION}_${ARCH}.deb"
rm -rf "$ROOT"
echo "Built dist/audioinventory_${VERSION}_${ARCH}.deb"
