#!/usr/bin/env bash
set -euo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${1:-$HOME/.gemini/config/plugins/agy-sync}"

echo "Installing agy-sync from $SOURCE_DIR to $TARGET_DIR ..."

if ! command -v node >/dev/null 2>&1; then
  echo "Warning: Node.js not found on PATH. Install it (e.g., brew install node)." >&2
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Warning: python3 not found on PATH. Install it (e.g., brew install python)." >&2
fi

rm -rf "$TARGET_DIR"
mkdir -p "$TARGET_DIR"

for item in plugin.json mcp_config.json hooks.json README.md assets rules skills scripts sidecars; do
  if [ -d "$SOURCE_DIR/$item" ]; then
    rm -rf "$TARGET_DIR/$item/$item"
    mkdir -p "$TARGET_DIR/$item"
    cp -R "$SOURCE_DIR/$item/." "$TARGET_DIR/$item/"
  elif [ -f "$SOURCE_DIR/$item" ]; then
    cp "$SOURCE_DIR/$item" "$TARGET_DIR/$item"
  fi
done

find "$TARGET_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
chmod +x "$TARGET_DIR/scripts/run-python.mjs" "$TARGET_DIR/install.sh" 2>/dev/null || true

echo "Installed agy-sync successfully to $TARGET_DIR!"
echo "Next steps:"
echo "  1. Open the Antigravity Sync sidecar panel and choose Private Git Repo (recommended) or Google Drive."
echo "  2. In Antigravity, ask: '开启多设备同步并检查当前同步状态'"
