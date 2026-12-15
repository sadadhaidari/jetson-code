#!/bin/bash
set -euo pipefail

# Only run the test build. Never replace the universal bundle we publish.
app="$PWD/src-tauri/target/aarch64-apple-darwin/release/bundle/macos/EAMA.app"
plist="$app/Contents/Info.plist"
binary="$app/Contents/MacOS/$(plutil -extract CFBundleExecutable raw "$plist")"
before=$(plutil -extract CFBundleShortVersionString raw "$plist")
latest=$(curl -fsSL --retry 2 https://github.com/sadadhaidari/jetson-code/releases/latest/download/latest.json | jq -er .version)
echo "Testing EAMA $before to $latest"
test "$before" != "$latest"
"$binary" &
original=$!

# The updater must replace the bundle and start a different process.
for i in {1..90}; do
  sleep 1
  if kill -0 "$original" 2>/dev/null; then continue; fi
  if [ "$(plutil -extract CFBundleShortVersionString raw "$plist")" != "$latest" ]; then break; fi
  if restarted=$(pgrep -f "^$binary" | head -1); then
    sleep 5
    kill -0 "$restarted"
    codesign --verify --deep --strict "$app"
    kill "$restarted"
    echo "EAMA restarted with the published version."
    exit 0
  fi
done

echo "EAMA did not restart with $latest." >&2
exit 1
