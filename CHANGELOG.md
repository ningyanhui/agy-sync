# Changelog

All notable changes to `agy-sync` are documented in this file.

## [1.8.8] - 2026-12-05

### Added
- **Two-Way Conversation Deletion Sync & Anti-Resurrection**:
  - Added `detect_local_deleted_conversations` and `delete_local_conversation` in `conv_sync.py` with zero-false-positive guards (only tombstones a conversation if `conv:<cid>` was previously synced, `conversation_summaries.db` queries cleanly, the row is absent, and `conversations/<cid>.db` does not exist).
  - Syncs `deletedConversations` tombstones (with 90-day pruning) in `conversations-index.json` across `git-repo`, `drive-folder`, and `gdrive-cli` transports (`bundle_sync.py`), removing tombstoned archives/directories from the cloud mirror and preventing resurrection from other devices.
  - On pull, creates a `pre-pull` snapshot (`conversation_summaries.db` included) before applying remote `deletedConversations` tombstones locally, and records `conv:<cid>` fingerprints on pull so subsequent local deletions on any device propagate cleanly.
  - Updated `_split_dirty_status()` in `git_transport.py` to stage file deletions under `AntigravitySync/conversations/` so deleted conversation directories are cleanly removed from the Git tree.

## [1.8.7] - 2026-12-04

### Fixed
- **Automatic Self-Healing for Stale `.git/*.lock` & Diverged Shallow Mirrors**:
  - Automatically cleans stale `.git/shallow.lock`, `index.lock`, `HEAD.lock`, `packed-refs.lock`, `config.lock`, and `refs/**/*.lock` inside `git-sync-repo` whenever `sync_process_lock` is held.
  - Prevents `ensure_git_mirror` from falling back to stale local commits when a remote branch exists in `git ls-remote` (if shallow fetch still fails, rebuilds `.git` cleanly and re-fetches instead of accumulating `ahead N` commits that fail with `fetch first`).
  - Uses explicit refspec `+refs/heads/<branch>:refs/remotes/origin/<branch>` + `FETCH_HEAD` in mirror sync and `fetch first` retry recovery.

## [1.8.6] - 2026-12-04

### Fixed
- **Exclude Ephemeral `hook_state` & `.lock` Files**: Added `hook_state` to `EXCLUDED_DIR_NAMES` and `.lock` to `EXCLUDED_EXTENSIONS` in `secrets_filter.py` so per-machine runtime counters (such as `mempalace/hook_state/antigravity_save_count_*`) no longer cause constant pending-change churn or noisy background auto-pushes.

## [1.8.5] - 2026-12-03

### Fixed
- **Synced Projects Support Creating New Conversations (Auto Project Registration & ID Alignment)**: Added `SyncPaths.projects_dir`, `ensure_local_antigravity_project`, `list_antigravity_projects`, and `ensure_synced_projects_registered` (`project_matcher.py`, `conv_sync.py`, `bundle_sync.py`, `panel_bridge.py`, `mcp_server.py`) so imported/bound projects automatically create or reuse `~/.gemini/config/projects/<project_id>.json` (`gitFolder` with detected default branch or `folderUri`) and remap `project_id` across `conversation_summaries.db` and protobuf metadata blobs instead of appearing as read-only `Standalone` orphan folders.
- **Fresh MCP Panel Dispatch & Resilient Global Conversations View**: Routed `agy_sync_panel` / `agy_sync_panel_action` through fresh `panel_bridge.py` subprocesses (`mcp_server.py`) to eliminate stale in-memory module drift after plugin updates; added SQLite lock retry and `conversations/_global/*/conv-meta.json` directory fallback (`conv_sync.py`); added explicit stale-backend reload warning and `localOnly` badge in `sidecars/sync-panel/app.js`.

## [1.8.4] - 2026-12-03

### Fixed
- **MCP App Rate Limits (`too many tools to call`) & Toggle Snap-Backs**:
  - Added backend `batch_actions` endpoint (`panel_bridge.py` + `main.mjs` write serialization) to coalesce multiple config/item/project/conversation/secrets toggles into a single atomic save & state rebuild.
  - Serialized frontend RPC calls in `app.js` with automatic rate-limit backoff/retry, 350ms toggle debouncing with `mutationEpoch` stale-render protection, and chained `setTimeout` progress polling (3000ms in MCP App mode, yielding to pending user toggles).
- **macOS CI Cross-OS Executable Path Resolution**: Added `_is_any_os_abs_path` and `_any_os_basename` in `deps_provisioner.py` so Windows drive paths (`D:\...\tool.exe`) are rewritten cleanly on macOS/Linux.

## [1.8.3] - 2026-12-03

### Fixed
- **Concurrent Peer `fetch first` Recovery on Shallow Mirrors**: Replaced `git rebase`/`merge` (which failed on `--depth 1` shallow mirrors with dirty working trees) with `git fetch --depth 1` + `git reset --mixed origin/<branch>` + clean re-stage/re-commit for conversation batches, and full `ensure_git_mirror` + re-export recovery for metadata/tree pushes so peer updates (e.g. from another PC) are always preserved without rejecting local pushes.

## [1.8.2] - 2026-12-03

### Fixed
- **OS-Level Re-Entrant Sync Process Lock (`sync-worker.lock`)**: Added non-blocking `msvcrt.locking` / `fcntl.flock` exclusion across `sync_worker.py`, `panel_bridge.py`, and `git_transport.py` so auto-sync timers or panel clicks can never launch a second concurrent worker against the same mirror (`no changes added to commit` / `non-fast-forward`).
- **Resilient Chunked Staging & `non-fast-forward` Auto-Rebase**: Added `_stage_paths_safely` (40-path chunks with per-path fallback) and `_push_with_rebase_recovery` (auto-fetch + rebase/merge + retry if another peer pushes mid-batch).

## [1.8.1] - 2026-12-03

### Fixed
- **Windows `npm.cmd` `[WinError 2]` in Dependency Installer**: Resolved `npm` executable via `runtimes["npm"]` (`npm.cmd`) and wrapped dependency `subprocess.run` calls in `OSError` guards so missing/unrunnable binaries never abort `apply_pull`.
- **Windows Racy-Git `mtime` Flakiness & Empty Batch Guard**: Write fresh bytes in `export_unpacked_tree_for_git` instead of copying stale timestamps (`shutil.copy2`), and skip empty conversation folders during chunked `git add`.

## [1.8.0] - 2026-12-03

### Added
- **System Proxy Auto-Detection & Manual Override (`gitProxyUrl`)**: Automatically detects active HTTP/HTTPS/SOCKS proxies from environment variables, Windows Registry (`Internet Settings`), and macOS `scutil --proxy` without altering global `.gitconfig`, plus an optional Control Panel override (`direct` to bypass).
- **Chunked Incremental Git Push & Checkpoint/Resume**: Splits large conversation pushes into ~35 MB batches with live progress updates, `lastRemoteCommit` checkpointing after every batch, `http.lowSpeedTime` stall detection, automatic OpenSSL TLS fallback, and `gh` auth fallback on non-interactive shells.
- **Automated GitHub Release Workflow (`.github/workflows/release.yml`)**: Pushing `v*.*.*` tags runs the full Windows + macOS test matrix, builds clean `.tar.gz` and `.zip` release archives, and publishes GitHub Releases from `CHANGELOG.md`.

### Changed
- **Local Snapshot Retention**: Reduced `MAX_SNAPSHOTS` from `10` to `3` and automatically prunes older snapshots when listing or creating snapshots.

### Fixed
- **Windows GitHub Actions CI (`test_mcp_server_and_hook_subprocesses`)**: Added explicit `encoding="utf-8", errors="replace"` to `subprocess.run(..., text=True)` calls and `PYTHONUTF8=1` + `fail-fast: false` in CI so English Windows (`cp1252`) never fails decoding UTF-8 panel HTML.

## [1.7.1] - 2026-12-03

### Fixed
- **Windows Long Paths & Line Endings**: Enabled `core.longpaths true`, `core.autocrlf false`, and `core.quotepath false` on the Git sync mirror to support deep `brain/scratch/` paths (>260 chars on Windows) without `Filename too long` errors or CRLF warning churn.
- **Legacy Conversation Cleanup**: Automatically removes superseded per-conversation `.tar.gz` archives once unpacked into `AntigravitySync/conversations/.../<cid>/`.

## [1.7.0] - 2026-12-03

### Added
- **Zero-Loss Incremental `git-repo` Sync**: Stores configs, skills, rules, plugins, memories, and conversations as unpacked files (`AntigravitySync/tree/...` and `AntigravitySync/conversations/.../<cid>/`) with `--depth 1` shallow fetch, `git ls-remote` zero-traffic change detection, and `compact=True` orphan history squashing (`--force-with-lease`). Preserves **100% of `brain/.system_generated/` and `brain/scratch/`** session memories.
- **Scheduled Auto-Sync Toggle (`autoSyncEnabled`)**: Independently disable periodic background checks & SessionStart auto-sync in the Control Panel for zero background bandwidth usage, while keeping manual sync ready anytime.
- **Per-Module Pull / Push Controls**: Added dedicated **Pull** and **Push** buttons on every module row in Overview as well as scoped Pull/Push buttons in the Skills & Plugins, Projects, and Secrets tabs (`--direction pull|push|both --modules ...`).
- **Bento UI Polish & Collapsible Tab Guides**: Refined dark/light Bento cards and added collapsible **Usage Guide** cards at the top of every tab.

## [1.6.0] - 2026-12-02

### Added
- **Private Git Repository Transport (`git-repo`)**: Pure background two-way sync via any private GitHub / GitLab / Gitee repository (`git_transport.py`), with 1-click **Create Private GitHub Repo via `gh`**, zero Drive Desktop installation, zero chat conversations, 5-stage progress bar, and background auto-sync.
- **CLI Config Auto-Discovery**: Automatically discovers `~/.qbi/config.yaml` and `~/.lark-cli/config.json` (with YAML top-level key extraction) in the **Secrets & Env** tab.

### Improved
- **`gdrive-cli` One-Click Sync UX**: Clicking **Sync Now** in the right auxiliary pane now dispatches directly to the **current** bound conversation (never spawns a new chat); clicking in the left global view provides a 1-click **Copy Prompt** button alongside a shortcut to switch to `git-repo`.

## [1.5.0] - 2026-12-02

### Added
- **Opt-In Secrets & Cross-OS Env Var Sync (`modules.secrets`, default OFF)**:
  - New **Secrets & Env** tab in the Control Panel to explicitly opt in `.env`, `*.local.json`, plugin data configs (e.g. `agy-powertools/ai-providers.json`), custom home files, and user environment variables (`ARK_API_KEY`, `DASHSCOPE_API_KEY`, etc.).
  - Optional pure-stdlib **PBKDF2-SHA256 + HMAC-SHA256** authenticated encryption (`secrets-bundle.json`) with per-device local passphrase storage (`secrets-passphrase.local.json`).
  - Cross-OS env var persistence: writes to `HKCU\Environment` on Windows and an idempotent managed block in `~/.zshrc` (plus `~/.bashrc` if present) on macOS/Linux.

## [1.4.0] - 2026-12-02

### Removed
- **OAuth 2.0 (`gdrive-api`) Mode**: Removed standalone Google Cloud OAuth 2.0 Client ID / PKCE setup (`gdrive_api.py`, `oauth_callback_worker.py`, and panel OAuth UI) to keep setup effortless for individual users. Only **Local Drive Folder (`drive-folder`)** and **Official `gdrive` plugin (`gdrive-cli`)** remain.

## [1.3.1] - 2026-12-02

### Fixed
- **OAuth Login Inline Feedback & 1-Click JSON Import**: Fixed silent failure UX when clicking **Sign in with Google** without saved credentials (scrolls/alerts out of view), added auto-save when Client ID is typed in the input, added inline status/link box directly below the OAuth buttons, and added **Import `credentials.json`** to auto-fill and immediately launch browser sign-in.

## [1.3.0] - 2026-12-02

### Added
- **Remote Delete in Control Panel**: Added **Delete Remote** on Skills/Plugins/Rules rows with a built-in modal offering **Cloud Only (Keep Local)** or **Delete Cloud & Local** (auto-snapshot first), plus **Connected Devices** management with **Remove Device** for retiring old machines.
- **3+ Machine Peer Support**: Added `Connected Devices` panel card, cross-machine tar bundle preservation when one device excludes an item locally, and tombstone anti-resurrection when another device pushes before confirming deletion.
- **Silent Background Auto-Sync**: In `gdrive-api` / `drive-folder` modes with Master Sync enabled, both `SessionStart` and the sidecar periodic timer trigger `sync_worker.py` silently in the background with zero conversations.

### Fixed
- **Zero-Conversation Guarantee**: Clicking **Sync Now** in `gdrive-cli` mode no longer calls `CreateConversation`; it prompts users to switch to a background transport mode (`gdrive-api` or `drive-folder`).
- **Progress Lock & Completion Reset**: Active background worker PIDs no longer trigger false `Sync lock expired after inactivity` timeouts, and `mark_pushed` / `drive-folder` completion cleanly resets progress to `done / 100%` and clears any prior error.

## [1.2.1] - 2026-12-02

### Fixed
- **Dependency Check False Positives**: Skip zero-dependency Node packages (`package.json` without non-empty `dependencies` or `optionalDependencies`) and zero-dependency Python packages (comment-only `requirements.txt` or empty `pyproject.toml` dependencies) when auditing `missingPackageDeps`.

## [1.2.0] - 2026-12-02

### Added
- **In-Panel Live Progress Bar**: Clicking **Sync Now** now displays an animated 5-stage progress card (`Connect` -> `Download` -> `Merge` -> `Pack` -> `Upload`) with percentage and live detail right inside the control panel (`/api/sync-progress`, `/api/clear-progress`).
- **Background Worker & Single-Flight Lock**: Added detached `sync_worker.py` + `progress.py` (`sync-progress.json` with 300s stale-lock auto-expiry) so `gdrive-api` and `drive-folder` modes run purely in the background without opening chat conversations or spawning duplicate runs on rapid clicks.

### Changed
- Removed the **View Sync Chat** (`toggleConversation`) button from the panel banner so syncing stays inside the control panel.

## [1.1.0] - 2026-12-02

### Added
- **Standalone Direct Google Drive REST API v3 (`gdrive-api`)**: Added pure Python stdlib OAuth 2.0 (PKCE) + Drive v3 sync engine (`gdrive_api.py`, `oauth_callback_worker.py`). One-click **Sync Now** now executes full two-way sync directly from the Left Sidebar Global view, Right Aux Pane, or CLI with zero chat conversation required.

## [1.0.1] - 2026-12-02

### Fixed
- **One-Click "Sync Now" (`gdrive-cli` mode)**: Backend `panel_bridge.py` now directly triggers a dedicated `Antigravity Sync` conversation via `ConversationService/CreateConversation` so one-click sync works from both the left-sidebar Global view and the right auxiliary pane, with a green status banner and 1-click fallback copy button.

## [1.0.0] - 2026-12-02

### Added
- **Cross-Device Sync Engine (Pure Python Stdlib)**: Synchronize Rules, Skills (`~/.gemini/config/skills` and `~/.agents/skills`), Hooks, MCP configs, custom plugin source, portable `config.json` fields, `~/.mempalace/` memories, and SQLite conversations via Google Drive (`gdrive` CLI or local Google Drive Desktop folder).
- **Visual Control Center (Sidecar + Native Left-Sidebar MCP App)**:
  - 4-tab UI (`Overview`, `Skills & Plugins`, `Projects`, `Deps & Rollback`) with Light/Dark high-contrast theme support and live `中 / EN` language switching.
  - Auto-separated **Plugins**, **Rules**, and **Skills** cards with batch `Sync All` / `Local Only All` toggles.
  - Git Remote sub-repo discovery, cross-OS non-Git project alias binding, and per-project sync switches.
- **Safety & Cross-OS Provisioning**:
  - Automatic pre-pull/pre-delete local snapshots with 1-click rollback (`agy_sync_rollback`).
  - Default exclusion of `.env`, `*.local.json`, tokens, `auth.json`, `node_modules/`, `.venv/`, and binaries, plus Zip-Slip tar extraction validation.
  - Tombstone deletion tracking with panel confirmation (never silently deletes local items).
  - Automatic foreign-OS path rewriting and missing dependency installation (`npm`, Python `.venv`, `uv tool`) plus `<plugin-card>` recommendations for missing Marketplace plugins.
