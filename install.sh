#!/bin/bash
# Install or reinstall Landline List Builder on macOS.
#   bash <(curl -fsSL https://raw.githubusercontent.com/realmasonpalmer/landline-list-builder/main/install.sh)
# or from a clone:  ./install.sh
set -euo pipefail
REPO_URL="${REPO_URL:-https://github.com/realmasonpalmer/landline-list-builder.git}"
DIR="$HOME/Library/Application Support/LandlineListBuilder"
APP="/Applications/Landline List Builder.app"

command -v git >/dev/null || { echo "Install git first: xcode-select --install"; exit 1; }
command -v python3 >/dev/null || { echo "Install Python 3 first (python.org or brew install python)"; exit 1; }

if [ -d "$DIR/.git" ]; then git -C "$DIR" pull --ff-only
else git clone "$REPO_URL" "$DIR"; fi

python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
cp "$DIR/macos/Info.plist" "$APP/Contents/Info.plist"
cp "$DIR/macos/launcher.sh" "$APP/Contents/MacOS/launcher"
chmod +x "$APP/Contents/MacOS/launcher"
echo "Installed. Open 'Landline List Builder' from Applications."
open "$APP"
