#!/usr/bin/env bash
# Builds dist/Buddy/Buddy.exe. Needs Python 3.10+ with: pip install pyinstaller pywebview pystray pillow
set -e
cd "$(dirname "$0")"
CSC=/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe
"$CSC" -nologo -target:winexe -out:assets\buddy-hook.exe -r:System.Web.Extensions.dll helper\buddy-hook.cs
"$CSC" -nologo -target:winexe -out:assets\buddy-keeper.exe helper\buddy-keeper.cs
"$CSC" -nologo -target:exe -out:assets\gamewatch.exe helper\gamewatch.cs
P="$(cygpath -m "$PWD")"; W="$P/build/pyi"
python -m PyInstaller --noconfirm --clean --windowed --onedir --name Buddy --icon "$P/assets/buddy.ico" \
  --version-file "$P/build/version.txt" --hidden-import buddy_pet --hidden-import buddy_panel --hidden-import pystray._win32 --collect-all webview \
  --paths "$P" --workpath "$W/work" --specpath "$W" --distpath "$P/dist" "$P/buddy_main.py"
D=dist/Buddy; rm -rf "$D/characters" "$D/lines" "$D/assets" "$D/traits" "$D/mind"
cp -r characters lines traits mind panel.html "$D/"; mkdir -p "$D/assets"
cp assets/buddy.ico assets/buddy.png assets/gamewatch.exe assets/buddy-hook.exe assets/buddy-keeper.exe "$D/assets/"
echo "built $D/Buddy.exe"
