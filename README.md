<div align="center">
  <img src="assets/logo.svg" width="84" height="84" alt="agy-sync logo" />
  <h1>agy-sync</h1>
  <p><strong>Cross-Device Antigravity Synchronization via Google Drive (Windows &amp; macOS)</strong></p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License" /></a>
    <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-10B981" alt="Windows & macOS" />
    <img src="https://img.shields.io/badge/Dependencies-Zero%20(Python%20Stdlib)-3B82F6" alt="Zero Dependencies" />
  </p>
  <p>
    <strong>English</strong> | <a href="README.zh-CN.md">简体中文</a>
  </p>
</div>

---

`agy-sync` keeps your Antigravity environment consistent across multiple computers (e.g. a Windows PC at work and a Mac at home) using **Google Drive**. It ships with a native **4-tab Control Center** (both in the left sidebar and the right auxiliary pane), requires **zero `npm install` or `pip install`**, and automatically handles cross-OS path translation, missing dependency installation, and safe conflict resolution.

## Key Features

- **3 Sync Transport Modes**:
  - **Private Git Repo (`git-repo`, Recommended)**: Sync via your own private GitHub/GitLab/Gitee repo (with 1-click `gh` creation) — **zero Drive Desktop install, zero OAuth, zero chats**, unpacked incremental file-level commits, `--depth 1` shallow fetch, `git ls-remote` zero-traffic check, automatic system proxy detection, chunked ~35 MB resumable conversation push, and orphan history compaction.
  - **Local Drive Folder (`drive-folder`)**: Direct sync via Google Drive for Desktop — **zero OAuth setup**, pure background execution with live 5-stage progress bar and silent auto-sync.
  - **Official `gdrive` plugin (`gdrive-cli`)**: Zero OAuth setup inside Antigravity conversations.
- **Scheduled Auto-Check Toggle & Per-Module Pull/Push**: Turn off background polling anytime for zero idle traffic, and trigger **Pull** or **Push** independently for any individual module or tab.
- **5-Tab Bento Visual Control Center** (with Light/Dark theme adaptation, collapsible per-tab Usage Guides, & live `中 / EN` toggle):
  1. **Overview**: Master sync switch, **Sync Now** button, transport settings, and 6 module toggles.
  2. **Skills & Plugins**: Auto-separated **Plugins**, **Rules**, and **Skills** cards with per-item & batch switches (`Synced` vs `Local Only`), plus pending remote deletion confirmations.
  3. **Projects**: Discovers Git repositories (including nested sub-repos), shows remote-only repos on other devices, binds non-Git folders across OSes, and lets you exclude individual projects.
  4. **Secrets & Env** *(Opt-in, Off by Default)*: Explicitly check `.env`, `*.local.json`, plugin configs (`agy-powertools/ai-providers.json`), and cross-OS user env vars (Windows `HKCU\Environment` ↔ macOS `~/.zshrc`), with optional PBKDF2+HMAC encryption.
  5. **Deps & Rollback**: Audits runtimes, auto-installs missing dependencies, and restores any pre-sync snapshot in 1 click.
- **Conditional Conversation Sync**: Uses SQLite online backup to export conversations + `brain/` artifacts. Project conversations sync **only when both devices have the project** (matched via normalized Git remote URL or manual alias). Global (`outside-of-project`) conversations sync by default and can be toggled off.
- **Cross-OS Dependency Auto-Provisioning**: Rewrites Windows ↔ macOS paths in custom plugin configs, installs only missing `npm` / Python `.venv` / `uv tool` dependencies, and surfaces `<plugin-card>` prompts for missing Marketplace plugins.
- **Security & Conflict Protection**:
  - Automatically excludes `.env`, `*.local.json`, `auth.json`, tokens, `node_modules/`, `.venv/`, caches, and compiled binaries.
  - Validates tar archive entries against Zip-Slip path traversal.
  - Creates automatic pre-pull / pre-delete snapshots (`agy_sync_rollback`) and preserves two-sided edits as `.sync-conflict-<deviceId>`.
  - Tracks deletions via tombstones and **never silently deletes** local Skills/Plugins/Rules without panel confirmation.

## Screenshots

<p align="center">
  <img src="docs/screenshots/panel-overview-en.png" alt="Overview & Module Toggles (Light Theme)" width="860" />
</p>

<details open>
<summary><strong>More Views: Skills &amp; Plugins Reconciliation, Git Remote Projects, and Dark Theme</strong></summary>

| Skills / Plugins / Rules (3-Card Reconciliation) | Git Remote Projects & Cross-OS Bindings |
| :---: | :---: |
| <img src="docs/screenshots/panel-reconcile-en.png" alt="Skills, Plugins & Rules Reconciliation" width="460" /> | <img src="docs/screenshots/panel-projects-en.png" alt="Git Remote Projects" width="460" /> |

<p align="center">
  <img src="docs/screenshots/panel-deps-dark-en.png" alt="Dependencies & Snapshot Rollback (Dark Theme)" width="860" />
</p>

</details>

## Architecture

```mermaid
flowchart LR
    WIN["Windows Work PC"] -->|Prepare Push| GD["Google Drive (AntigravitySync/)"]
    MAC["macOS Home Mac"] -->|Pull & Reconcile| GD
    GD -->|3-Way Merge + Snapshot| LOCAL["Local ~/.gemini & ~/.agents"]
    LOCAL -->|Cross-OS Path Rewrite + Deps| READY["Ready on Target OS"]
```

## Installation, Update & Uninstall

### Prerequisites
- **Node.js** and **Python 3.10+** installed on both computers.
- Official **Google Drive (`gdrive`)** plugin enabled and signed in with the same Google account (or Google Drive for Desktop).

### Option 1: Let Your AI Agent Do It (Recommended)

Simply copy and send one of the prompts below to Antigravity:

- **Install**:
  > Clone `https://github.com/ningyanhui/agy-sync` to a local folder and run the installer (`install.ps1` on Windows or `install.sh` on macOS/Linux) to install the `agy-sync` plugin for me.
- **Update**:
  > Pull the latest changes in my `agy-sync` repository (`git pull`) and re-run `install.ps1` (Windows) or `install.sh` (macOS/Linux) to update the plugin.
- **Uninstall**:
  > Run `uninstall.ps1` (Windows) or `uninstall.sh` (macOS/Linux) from the `agy-sync` repository to uninstall the plugin (keep my local sync config & snapshots unless I ask to purge).

### Option 2: Manual CLI

#### Install
**Windows (PowerShell):**
```powershell
git clone https://github.com/ningyanhui/agy-sync.git
cd agy-sync
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**macOS / Linux:**
```bash
git clone https://github.com/ningyanhui/agy-sync.git
cd agy-sync
bash ./install.sh
```

#### Update
Run `git pull` inside your cloned `agy-sync` folder, then re-run `install.ps1` (Windows) or `install.sh` (macOS/Linux) — the installer updates files in-place without overwriting your sync config or snapshots.

#### Uninstall
- **Windows**: `powershell -ExecutionPolicy Bypass -File .\uninstall.ps1` (add `-PurgeData` to also remove snapshots & config)
- **macOS / Linux**: `bash ./uninstall.sh` (add `--purge-data` to also remove snapshots & config)

## Quick Start

1. Open **Antigravity Sync** from the left navigation sidebar or the right auxiliary pane `+` menu.
2. Turn on the **Master Sync** switch and toggle off any company-only Skills or Git projects you want to keep local-only.
3. Click **Sync Now** (or ask Antigravity: *"Run a full two-way sync with Google Drive"*).
4. On your second computer, install `agy-sync`, sign in to the same Google account in `gdrive`, and click **Sync Now** — your configs, rules, skills, shared-project chats, and missing dependencies will be provisioned automatically.

## License

[MIT](LICENSE) © 2026 ningyanhui
