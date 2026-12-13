#!/bin/bash
# Builds Buddy.app on a Mac (Apple Silicon or Intel). Needs Python 3.10+ (python3) and Xcode's command line tools
# (clang, for the small Claude hook). Unsigned on purpose: everything is ad-hoc signed, which macOS needs to run code.
# Output: dist-mac/Buddy.app
set -euo pipefail
cd "$(dirname "$0")"
HERE="$PWD"
PY="${PYTHON:-python3}"
V="$HERE/.venv-mac"
[ -x "$V/bin/python" ] || "$PY" -m venv "$V"
"$V/bin/pip" install -q --upgrade pip
"$V/bin/pip" install -q pyinstaller pywebview pyobjc-framework-Cocoa pyobjc-framework-Quartz pillow

B="$HERE/build/mac"; rm -rf "$B" "$HERE/dist-mac"; mkdir -p "$B/assets"

echo "── the Claude hook (helper/buddy-hook.c)"
clang -O2 -Wall -o "$B/assets/buddy-hook" helper/buddy-hook.c

echo "── icon (pixel art, scaled with hard edges)"
"$V/bin/python" - "$HERE/assets/buddy.png" "$B/Buddy.iconset" <<'EOF'
import os, sys
from PIL import Image
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
im = Image.open(src).convert("RGBA")
for s in (16, 32, 128, 256, 512):
    for k, n in ((1, f"icon_{s}x{s}.png"), (2, f"icon_{s}x{s}@2x.png")):
        im.resize((s * k, s * k), Image.NEAREST if s * k >= im.width else Image.LANCZOS).save(os.path.join(out, n))
EOF
iconutil -c icns "$B/Buddy.iconset" -o "$B/Buddy.icns"

echo "── Buddy.app"
"$V/bin/pyinstaller" --noconfirm --clean --windowed --onedir --name Buddy --icon "$B/Buddy.icns" \
  --osx-bundle-identifier com.alva.buddy \
  --hidden-import buddy_pet --hidden-import buddy_panel --hidden-import buddy_sizes \
  --hidden-import buddy_os_mac --hidden-import buddy_presence_mac --hidden-import buddy_tray_mac \
  --collect-all webview \
  --add-data "$HERE/characters:characters" --add-data "$HERE/lines:lines" --add-data "$HERE/mind:mind" \
  --add-data "$HERE/traits:traits" --add-data "$HERE/panel.html:." --add-data "$HERE/assets/buddy.png:assets" \
  --add-binary "$B/assets/buddy-hook:assets" \
  --paths "$HERE" --workpath "$B/work" --specpath "$B" --distpath "$HERE/dist-mac" "$HERE/buddy_main.py"

APP="$HERE/dist-mac/Buddy.app"
PL="$APP/Contents/Info.plist"
# a menu-bar app: no Dock icon for the walking buddy (the panel turns itself into a normal window when it opens)
/usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PL" 2>/dev/null || /usr/libexec/PlistBuddy -c "Set :LSUIElement true" "$PL"
/usr/libexec/PlistBuddy -c "Add :LSMinimumSystemVersion string 11.0" "$PL" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :NSHumanReadableCopyright string Buddy by alva" "$PL" 2>/dev/null || true
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP" && echo "signature ok"
du -sh "$APP"
echo "built $APP"
