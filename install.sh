#!/bin/zsh
# Installe l'environnement Python et crée « XDJ Catalogue.app » dans ~/Applications.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"

[ -d "$DIR/.venv" ] || python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"

# CD-TEXT (facultatif) : cd-info, fourni par libcdio
command -v cd-info >/dev/null || brew install libcdio || echo "libcdio non installé : CD-TEXT ignoré"

APP="/Applications/XDJ Catalogue.app"
[ -w /Applications ] || APP="$HOME/Applications/XDJ Catalogue.app"
mkdir -p "$APP/Contents/MacOS"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>XDJ Catalogue</string>
  <key>CFBundleIdentifier</key><string>local.xdj-catalogue</string>
  <key>CFBundleExecutable</key><string>run</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
</dict></plist>
EOF
cat > "$APP/Contents/MacOS/run" <<EOF
#!/bin/zsh
export PATH="/opt/homebrew/bin:/usr/local/bin:\$PATH"
cd "$DIR" && exec "$DIR/.venv/bin/python" -m xdjcat.app
EOF
chmod +x "$APP/Contents/MacOS/run"

# Icône du Finder / Launchpad, tirée de l'icône de la page mobile
"$DIR/.venv/bin/python" -m xdjcat.app --headless-check >/dev/null
ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir -p "$ICONSET" "$APP/Contents/Resources"
for s in 16 32 128 256 512; do
  sips -z $s $s "$DIR/data/site/icon-512.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$DIR/data/site/icon-512.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
touch "$APP"

# Ancienne installation dans le dossier personnel
[ "$APP" != "$HOME/Applications/XDJ Catalogue.app" ] && rm -rf "$HOME/Applications/XDJ Catalogue.app"
echo "Installé : $APP"
