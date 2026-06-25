#!/usr/bin/env bash
#
# Build a lightweight installer DMG for CompanionAI.
#
# The DMG contains Companion.app, which bundles the source under
# Contents/Resources. On first launch the app opens a Terminal window that
# creates a virtualenv in ~/Library/Application Support/CompanionAI, installs
# the dependencies, and downloads the spaCy models (~490MB). Every launch after
# that starts the menu-bar app instantly with no Terminal.
#
# Usage:  ./packaging/build_dmg.sh [version]
set -euo pipefail

VERSION="${1:-0.1.0-alpha}"
SHORT_VERSION="${VERSION%%-*}"   # 0.1.0

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/packaging/dist"
APP="$BUILD/Companion.app"
DMG_ROOT="$BUILD/dmg"
DMG="$BUILD/Companion-$VERSION.dmg"
BUNDLE_ID="co.chastel.companion"

echo "==> Cleaning previous build"
rm -rf "$BUILD"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

echo "==> Bundling source into the app"
cp -R "$ROOT/src" "$APP/Contents/Resources/src"
cp "$ROOT/requirements.txt" "$APP/Contents/Resources/requirements.txt"
# Drop any __pycache__ that hitched a ride.
find "$APP/Contents/Resources/src" -name __pycache__ -type d -prune -exec rm -rf {} +

echo "==> Writing Info.plist"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>            <string>Companion</string>
  <key>CFBundleDisplayName</key>     <string>Companion</string>
  <key>CFBundleIdentifier</key>      <string>$BUNDLE_ID</string>
  <key>CFBundleVersion</key>         <string>$VERSION</string>
  <key>CFBundleShortVersionString</key> <string>$SHORT_VERSION</string>
  <key>CFBundleExecutable</key>      <string>Companion</string>
  <key>CFBundlePackageType</key>     <string>APPL</string>
  <key>LSMinimumSystemVersion</key>  <string>12.0</string>
  <key>LSUIElement</key>             <true/>
  <key>NSHighResolutionCapable</key> <true/>
</dict>
</plist>
PLIST

echo "==> Writing first-run setup script"
cat > "$APP/Contents/Resources/first-run.sh" <<'FIRSTRUN'
#!/usr/bin/env bash
# First-run setup: build the venv and download spaCy models, then launch.
set -euo pipefail

RES="$1"
SUPPORT="$HOME/Library/Application Support/CompanionAI"
VENV="$SUPPORT/.venv"
EN_MODEL="${EN_SPACY_MODEL:-en_core_web_lg}"
FR_MODEL="${FR_SPACY_MODEL:-fr_core_news_md}"

echo "============================================"
echo "  CompanionAI — first-run setup"
echo "============================================"
echo
echo "This is a one-time setup (~490MB of language models)."
echo "It runs entirely on your machine. Nothing is uploaded."
echo

PYTHON="$(command -v python3 || true)"
if [ -z "$PYTHON" ]; then
  echo "ERROR: python3 was not found."
  echo "Install Apple's Command Line Tools, then relaunch Companion:"
  echo "    xcode-select --install"
  echo
  read -n 1 -s -r -p "Press any key to close…"
  exit 1
fi

mkdir -p "$SUPPORT"
echo "==> Creating virtual environment"
"$PYTHON" -m venv "$VENV"
echo "==> Upgrading pip"
"$VENV/bin/python" -m pip install --quiet --upgrade pip wheel
echo "==> Installing dependencies"
"$VENV/bin/python" -m pip install -r "$RES/requirements.txt"
echo "==> Downloading models: $EN_MODEL, $FR_MODEL"
"$VENV/bin/python" -m spacy download "$EN_MODEL"
"$VENV/bin/python" -m spacy download "$FR_MODEL"

echo
echo "==> Setup complete. Launching CompanionAI — look for the shield in your menu bar."
PYTHONPATH="$RES/src" exec "$VENV/bin/python" -m companion_ai.app
FIRSTRUN
chmod +x "$APP/Contents/Resources/first-run.sh"

echo "==> Writing launcher"
cat > "$APP/Contents/MacOS/Companion" <<'LAUNCH'
#!/usr/bin/env bash
# App launcher. Fast path: venv exists -> start the app directly (no Terminal).
# First run: open Terminal to set up, then launch.
set -euo pipefail

RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
VENV="$HOME/Library/Application Support/CompanionAI/.venv"

if [ -x "$VENV/bin/python" ]; then
  export PYTHONPATH="$RES/src"
  exec "$VENV/bin/python" -m companion_ai.app
fi

# First launch: run setup visibly in Terminal (it launches the app when done).
/usr/bin/osascript <<OSA
tell application "Terminal"
  activate
  do script "bash " & quoted form of "$RES/first-run.sh" & " " & quoted form of "$RES"
end tell
OSA
LAUNCH
chmod +x "$APP/Contents/MacOS/Companion"

echo "==> Staging DMG contents"
mkdir -p "$DMG_ROOT"
cp -R "$APP" "$DMG_ROOT/Companion.app"
ln -s /Applications "$DMG_ROOT/Applications"
cat > "$DMG_ROOT/READ ME FIRST.txt" <<'README'
CompanionAI — alpha

1. Drag Companion.app onto the Applications folder.
2. Because this alpha is not yet code-signed, the FIRST launch must be:
       right-click Companion.app  ->  Open  ->  Open
   (a normal double-click will be blocked by Gatekeeper).
3. The first launch opens a Terminal window and downloads ~490MB of language
   models. This is a one-time setup and runs entirely on your machine.
4. After setup, look for the shield icon in your menu bar.

Requires macOS 12+ and python3 (install with: xcode-select --install).
README

echo "==> Building DMG: $DMG"
rm -f "$DMG"
hdiutil create \
  -volname "CompanionAI $VERSION" \
  -srcfolder "$DMG_ROOT" \
  -ov -format UDZO \
  "$DMG" >/dev/null

echo "==> Done:"
echo "    $DMG"
du -h "$DMG" | cut -f1 | sed 's/^/    size: /'
