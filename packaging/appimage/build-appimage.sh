#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-1.0.0}"
REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
DIST_DIR="${REPO_DIR}/dist"
BUILD_DIR="$(mktemp -d)"
APPDIR="${BUILD_DIR}/WalrusLCD.AppDir"
OUT="${DIST_DIR}/WalrusLCD-${VERSION}-x86_64.AppImage"

trap 'rm -rf "${BUILD_DIR}"' EXIT

mkdir -p "${DIST_DIR}" "${APPDIR}/usr/bin" "${APPDIR}/usr/share/icons/hicolor/scalable/apps"

if ! command -v pyinstaller >/dev/null 2>&1; then
  echo "[!] pyinstaller not found. Install it with: pip install pyinstaller" >&2
  exit 1
fi

if ! command -v appimagetool >/dev/null 2>&1; then
  echo "[!] appimagetool not found. Download from https://github.com/AppImage/appimagetool/releases" >&2
  exit 1
fi

pyinstaller --noconfirm --onedir --windowed \
  --name walrus-gui \
  --distpath "${BUILD_DIR}/pyi-dist" \
  --workpath "${BUILD_DIR}/pyi-work" \
  --specpath "${BUILD_DIR}" \
  --add-data "${REPO_DIR}/assets/walrus-lcd.svg:assets" \
  "${REPO_DIR}/src/walrus_gui.py"

cp -r "${BUILD_DIR}/pyi-dist/walrus-gui/"* "${APPDIR}/usr/bin/"
cp "${REPO_DIR}/src/walrus_lcd.py" "${APPDIR}/usr/bin/walrus-lcd"
cp "${REPO_DIR}/src/config_walrus.py" "${APPDIR}/usr/bin/walrus-config"
chmod +x "${APPDIR}/usr/bin/walrus-lcd" "${APPDIR}/usr/bin/walrus-config"

cp "${REPO_DIR}/assets/walrus-lcd.svg" "${APPDIR}/walrus-lcd.svg"
cp "${REPO_DIR}/assets/walrus-lcd.svg" "${APPDIR}/usr/share/icons/hicolor/scalable/apps/walrus-lcd.svg"
cp "${REPO_DIR}/packaging/walrus-lcd.desktop" "${APPDIR}/walrus-lcd.desktop"

cat > "${APPDIR}/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "${HERE}/usr/bin/walrus-gui" "$@"
EOF
chmod +x "${APPDIR}/AppRun"

ARCH=x86_64 appimagetool "${APPDIR}" "${OUT}"
echo "Built: ${OUT}"
