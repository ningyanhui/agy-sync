---
name: agy-sync
description: >-
  Cross-device Antigravity synchronization via Google Drive for Windows and macOS.
  Use when the user asks to turn on/off sync, check sync status, push/pull configs,
  rules, skills, plugins, memories, or shared-project conversations across devices,
  bind a non-Git project directory across OSes, install missing dependencies after sync,
  or roll back to a pre-sync snapshot.
---

# Antigravity Cross-Device Sync (`agy-sync`)

Synchronize your Antigravity environment across Windows and macOS using your Google account via the official `gdrive` plugin (zero OAuth setup) or an optional local Google Drive Desktop folder (`drive-folder` mode).

## Core Principles
1. **Never hand-copy raw `~/.gemini` folders or overwrite `config.json` / `conversation_summaries.db` directly.** Always use `agy_sync_*` MCP tools.
2. **Project-scoped conversation filtering**: Project conversations are synced ONLY when BOTH devices have that project (matched by normalized Git remote URL or manual binding via `agy_sync_bind_project`). Global conversations (`outside-of-project`) sync by default unless disabled.
3. **Secrets stay local**: `.env`, `*.local.json`, tokens, `auth.json`, `installation_id`, `node_modules/`, `.venv/`, and compiled binaries are excluded automatically.
4. **Cross-OS dependencies**: After pulling onto another OS (e.g. Windows <-> macOS), run `agy_sync_install_dependencies` to rewrite foreign OS paths and install only missing Node/Python/MCP dependencies, and emit `<plugin-card catalog-id="..."></plugin-card>` for any missing Marketplace plugins.

---

## Workflow 1: Turn On Sync / First-Time Setup

1. Call `agy_sync_status` to inspect current `syncEnabled`, `deviceId`, `transport`, and discovered projects.
2. Call `agy_sync_configure` with `{ "syncEnabled": true }` (and optionally `pullIntervalMinutes`, `modules`, `ignorePatterns`, or `transport: "drive-folder"` + `driveFolderPath` if the user prefers Google Drive Desktop).
3. If using default `gdrive-cli` transport:
   - Ensure the `gdrive` CLI is initialized if needed and check `gdrive readonly ls`.
   - If `gdrive` reports authentication is needed, follow the `gdrive` skill auth flow (never call `gdrive auth login` when Antigravity manages sign-in).
   - Check if a root folder named `AntigravitySync` exists on Google Drive (`gdrive readonly search --name-contains "AntigravitySync"`). If not, create it (`gdrive mutate mkdir "AntigravitySync"`).
   - Save the folder ID via `agy_sync_configure({ "driveRootFolderId": "<FOLDER_ID>" })`.
4. Check if `sync-meta.json` already exists inside `AntigravitySync/` on Drive:
   - **If remote `sync-meta.json` exists** -> run **Workflow 2 (Two-Way Sync)**.
   - **If remote `sync-meta.json` does not exist** -> run **Push** (`agy_sync_prepare_push` -> upload files -> `agy_sync_mark_pushed`).

---

## Workflow 2: Full Two-Way Sync (Pull -> Merge -> Auto-Install -> Push)

### Step A: Pull Remote Metadata & Compute Shared Projects
1. Using `gdrive readonly ls <driveRootFolderId>`, locate `sync-meta.json` and `conversations-index.json` (if present).
2. Download both into `<pluginDataDir>/staging/pull/` via `gdrive readonly download <FILE_ID> --out <path>`.
3. Call `agy_sync_plan_pull`. Inspect:
   - `bundlesToDownload` (`config-bundle.tar.gz`, `memories-bundle.tar.gz`)
   - `conversationsToDownload` (already filtered to projects present on BOTH this device and remote, plus `_global`)
   - `skippedRemoteOnlyProjects` (inform the user which remote-only projects were safely skipped)
4. Download the listed bundles and conversation `.tar.gz` files into `<pluginDataDir>/staging/pull/` preserving relative paths (e.g. `conversations/<hash>/<cid>.tar.gz`).

### Step B: Preview & Apply Pull
1. Call `agy_sync_apply_pull({ "dryRun": true })` if you want to preview changes or if conflicts/major updates are expected.
2. Call `agy_sync_apply_pull({ "dryRun": false, "autoInstallDeps": true })`.
3. Inspect the returned report:
   - **`snapshotId`**: Always mention the auto-created rollback snapshot ID.
   - **`files.conflicts`**: If any `.sync-conflict-*` files were created, list them clearly so the user can review.
   - **`restartRecommended`**: If `true` (`config.json` was updated), remind the user to restart/reload Antigravity if UI settings or plugin toggles changed.
   - **`dependencies.missingMarketplacePlugins`**: For every entry with a non-empty `catalogId`, emit `<plugin-card catalog-id="<catalogId>"></plugin-card>` on its own line so the user can 1-click install the native OS build!
   - **`dependencies.missingRuntimes`**: If `node` or `python` is missing, display the exact `brew install` / `winget install` hint.

### Step C: Push Local Changes Back
1. Call `agy_sync_prepare_push`.
2. If `transport == "drive-folder"`, push is already complete.
3. If `transport == "gdrive-cli"`, iterate `uploadPlan`:
   - Ensure remote subdirectories exist (`conversations/<hash>/`) under `driveRootFolderId` using `gdrive readonly ls` / `gdrive mutate mkdir`.
   - If `remoteFileIds[remotePath]` exists, run `gdrive mutate update <FILE_ID> <localPath>`; otherwise run `gdrive mutate upload <localPath> --parent <PARENT_FOLDER_ID>`.
   - Collect the resulting `{ remotePath: fileId }` map and call `agy_sync_mark_pushed({ "driveRootFolderId": ..., "remoteFileIds": ... })`.

---

## Workflow 3: Bind Non-Git Projects Across Windows & macOS

When a project is not a Git repository (e.g., `D:\Projects\my-notes` on Windows and `~/Documents/my-notes` on macOS):
1. Run `agy_sync_bind_project` with no arguments to see auto-discovered projects and current bindings.
2. Pick a shared `canonicalProjectId` (e.g. `my-notes`) and bind on both devices:
   - Windows: `agy_sync_bind_project({ "canonicalProjectId": "my-notes", "localPath": "D:\\Projects\\my-notes" })`
   - macOS: `agy_sync_bind_project({ "canonicalProjectId": "my-notes", "localPath": "/Users/<you>/Documents/my-notes" })`

---

## Visual Control Panel
When the plugin is enabled, offer the user the side-pane control panel link `[Antigravity Sync](sidecar://agy-sync/sync-panel/)` so they can toggle the master switch, 6 sync modules, per-Skill/Plugin exclusions, remote deletion confirmations, project bindings, dependency installation, and snapshots visually.

## Workflow 4: Itemized Reconciliation, Deletions & Rollback

- **Reconcile Skills / Plugins / Rules**: Call `agy_sync_reconcile` to see `synced`, `local_only`, `remote_only`, `conflict`, `remote_deleted`, and `excluded` items.
- **Exclude/include an item**: Call `agy_sync_toggle_item({ "itemKey": "agents-skill:internal-bi-tool", "excluded": true })`.
- **Confirm remote deletion or conflict**: Call `agy_sync_resolve_item({ "itemKey": "...", "kind": "deletion", "action": "delete" | "keep_local" })` or `kind: "conflict", action: "keep_local" | "use_remote"`.
- **Check / install missing deps anytime**: Call `agy_sync_check_dependencies` -> `agy_sync_install_dependencies`.
- **Exclude company-specific skills/files**: Call `agy_sync_configure({ "ignorePatterns": ["agents/skills/internal-bi-tool/**", "agents/skills/internal-sql-tool/**"] })`.
- **Rollback**: Call `agy_sync_list_snapshots` -> `agy_sync_rollback({ "snapshotId": "..." })`.
