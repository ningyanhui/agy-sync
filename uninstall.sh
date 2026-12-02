#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="$HOME/.gemini/config/plugins/agy-sync"
PURGE_DATA="false"

for arg in "$@"; do
  if [ "$arg" = "--purge-data" ]; then
    PURGE_DATA="true"
  else
    TARGET_DIR="$arg"
  fi
done

if [ -d "$TARGET_DIR" ]; then
  rm -rf "$TARGET_DIR"
  echo "Removed plugin directory: $TARGET_DIR"
else
  echo "Plugin directory not found (already uninstalled): $TARGET_DIR"
fi

if [ "$PURGE_DATA" = "true" ]; then
  DATA_DIR="$HOME/.gemini/antigravity/plugin_data/agy-sync"
  if [ -d "$DATA_DIR" ]; then
    rm -rf "$DATA_DIR"
    echo "Purged plugin data and snapshots: $DATA_DIR"
  fi
else
  echo "Local sync config & snapshots were preserved (pass --purge-data to remove them)."
fi
