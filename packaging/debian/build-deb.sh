#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-1.0.0}"
REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
DIST_DIR="${REPO_DIR}/dist"
STAGE="$(mktemp -d)"
PKG_NAME="walrus-lcd-driver"
DEB_FILE="${DIST_DIR}/${PKG_NAME}_${VERSION}_all.deb"

trap 'rm -rf "${STAGE}"' EXIT

mkdir -p "${DIST_DIR}"
mkdir -p \
  "${STAGE}/DEBIAN" \
  "${STAGE}/usr/lib/walrus-lcd" \
  "${STAGE}/usr/bin" \
  "${STAGE}/usr/lib/systemd/user" \
  "${STAGE}/lib/udev/rules.d" \
  "${STAGE}/usr/share/applications" \
  "${STAGE}/usr/share/icons/hicolor/scalable/apps" \
  "${STAGE}/usr/share/doc/${PKG_NAME}"

install -m755 "${REPO_DIR}/src/walrus_lcd.py" "${STAGE}/usr/lib/walrus-lcd/walrus_lcd.py"
install -m755 "${REPO_DIR}/src/config_walrus.py" "${STAGE}/usr/lib/walrus-lcd/config_walrus.py"
install -m755 "${REPO_DIR}/src/walrus_gui.py" "${STAGE}/usr/lib/walrus-lcd/walrus_gui.py"
install -m644 "${REPO_DIR}/src/config.example.toml" "${STAGE}/usr/lib/walrus-lcd/config.example.toml"

ln -s /usr/lib/walrus-lcd/walrus_lcd.py "${STAGE}/usr/bin/walrus-lcd"
ln -s /usr/lib/walrus-lcd/config_walrus.py "${STAGE}/usr/bin/walrus-config"
ln -s /usr/lib/walrus-lcd/walrus_gui.py "${STAGE}/usr/bin/walrus-gui"

sed \
  -e "s|__INSTALL_DIR__|/usr/lib/walrus-lcd|g" \
  -e "s|__VENV_PYTHON__|/usr/bin/python3|g" \
  "${REPO_DIR}/systemd/cooler-lcd.service" > "${STAGE}/usr/lib/systemd/user/cooler-lcd.service"
chmod 644 "${STAGE}/usr/lib/systemd/user/cooler-lcd.service"

install -m644 "${REPO_DIR}/udev/99-cooler-lcd.rules" "${STAGE}/lib/udev/rules.d/99-cooler-lcd.rules"
install -m644 "${REPO_DIR}/packaging/walrus-lcd.desktop" "${STAGE}/usr/share/applications/walrus-lcd.desktop"
install -m644 "${REPO_DIR}/assets/walrus-lcd.svg" "${STAGE}/usr/share/icons/hicolor/scalable/apps/walrus-lcd.svg"
install -m644 "${REPO_DIR}/README.md" "${STAGE}/usr/share/doc/${PKG_NAME}/README.md"
install -m644 "${REPO_DIR}/LICENSE" "${STAGE}/usr/share/doc/${PKG_NAME}/copyright"

cat > "${STAGE}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-psutil, libhidapi-hidraw0 | libhidapi-libusb0
Recommends: python3-pyqt6, lm-sensors
Suggests: python3-pynvml
Maintainer: fam-rizz-ve <fam-rizz-ve@users.noreply.github.com>
Homepage: https://github.com/fam-rizz-ve/DriverLinuxWalrusAssasion90
Description: Native Linux LCD driver and GUI for UPSIREN Walrus Assassin 90
 Lightweight Python driver, CLI configurator, and PyQt6 graphical manager
 for the UPSIREN Walrus Assassin 90 USB HID (5131:2007) LCD CPU cooler display.
EOF

cat > "${STAGE}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules >/dev/null 2>&1 || true
    udevadm trigger >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
echo "Walrus LCD Driver installed. Enable the user service with:"
echo "  systemctl --user enable --now cooler-lcd.service"
echo "Launch the GUI with: walrus-gui"
exit 0
EOF
chmod 755 "${STAGE}/DEBIAN/postinst"

dpkg-deb --build --root-owner-group "${STAGE}" "${DEB_FILE}"
echo "Built: ${DEB_FILE}"
