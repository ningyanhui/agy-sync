When the user asks to enable, configure, or run cross-device synchronization, or when a `SessionStart` hook reports `[agy-sync]` pending sync, read and follow the `agy-sync` skill and use the `agy_sync_*` MCP tools.

Rules for `agy-sync`:
- Never directly overwrite `~/.gemini/config/config.json` or `~/.gemini/antigravity/conversation_summaries.db` with raw shell copy commands; always use `agy_sync_apply_pull` so portable fields are merged, machine-local keys are preserved, and an automatic snapshot is created first.
- Never sync `.env`, `*.local.json`, auth.json, tokens, or `node_modules/`/`.venv/` unless the user explicitly overrides exclusion rules.
- Never auto-delete local Skills, Rules, or Plugins on pull; surface `pendingDeletions` via `agy_sync_reconcile` or the visual panel `[Antigravity Sync](sidecar://agy-sync/sync-panel/)` for user confirmation.
- After pulling onto a different operating system (e.g. Windows <-> macOS), ensure `agy_sync_install_dependencies` runs and render `<plugin-card catalog-id="<id>"></plugin-card>` for any missing Marketplace plugins.
