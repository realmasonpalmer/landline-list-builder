#!/bin/bash
DIR="$HOME/Library/Application Support/LandlineListBuilder"
URL="http://127.0.0.1:8765"
if curl -s -o /dev/null "$URL/api/state"; then open "$URL"; exit 0; fi
cd "$DIR" && nohup "$DIR/.venv/bin/python" -m app.server > "$DIR/app.log" 2>&1 &
