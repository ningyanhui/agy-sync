<div align="center">
  <img src="assets/logo.svg" width="84" height="84" alt="agy-sync logo" />
  <h1>agy-sync</h1>
  <p><strong>基于 Google Drive 的 Antigravity 跨设备同步插件（支持 Windows 与 macOS）</strong></p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License" /></a>
    <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-10B981" alt="Windows & macOS" />
    <img src="https://img.shields.io/badge/Dependencies-零运行时依赖%20(Python%20标准库)-3B82F6" alt="Zero Dependencies" />
  </p>
  <p>
    <a href="README.md">English</a> | <strong>简体中文</strong>
  </p>
</div>

---

`agy-sync` 让你在多台电脑（例如公司的 Windows 电脑与家里的 macOS 电脑）上登录同一个 Google 账号并开启同步后，保持 Antigravity 环境完全一致。插件内置**原生 4 分区可视化控制面板**（同时支持左侧导航栏与右侧辅助面板），**无需 `npm install` 或 `pip install`**，并自动处理跨系统路径转换、缺失依赖安装与冲突保护。

## 核心特性

- **三种同步通道自由切换**：
  - **私有 Git 仓库 (`git-repo`，推荐)**：使用自己的私有 GitHub / GitLab / Gitee 仓库同步（支持 `gh` 一键创建），**无需安装 Google Drive 桌面端、免配 OAuth、0 会话**，采用解包文件级增量同步、`--depth 1` 浅拉取、`git ls-remote` 零流量检查、自动探测系统代理、~35 MB 分批断点续传推送与历史压缩。
  - **Google Drive 桌面端目录 (`drive-folder`)**：直连本机同步盘目录，**免配置 OAuth**、纯后台无会话执行、带五阶段实时进度条与静默自动同步。
  - **官方 `gdrive` 插件 (`gdrive-cli`)**：零配置复用官方插件登录态（在当前对话内由 Agent 执行）。
- **定时检查开关与单模块独立拉取/推送**：支持关闭后台定时检查实现零后台流量消耗，并支持对任意模块或标签页单独执行 **拉取** 或 **推送**。
- **5 分区 Bento 可视化控制中心**（自动适配浅色/深色主题，每页顶部附带可折叠使用说明，右上角支持 `中 / EN` 一键切换）：
  1. **总览与开关**：同步总开关、**一键立即同步**按钮、传输模式设置与 6 大模块独立开关。
  2. **Skills 与插件对账**：自动按 **Plugins**、**Rules**、**Skills** 隔离分区展示，支持逐项开关与本区批量开关（`参与同步` ↔ `仅本机`），以及远端删除确认卡片。
  3. **项目与对话**：自动扫描 Git 仓库（含一级子仓库），展示远端设备上的仓库与完整 Git Remote URL，支持非 Git 目录跨系统别名绑定及单项目排除开关。
  4. **密钥与环境变量** *（默认关闭，按勾选显式放行）*：支持勾选同步 `.env`、`*.local.json`、`agy-powertools/ai-providers.json` 等插件配置，以及跨系统用户环境变量（Windows 注册表 ↔ macOS `~/.zshrc`），并支持可选同步口令加密。
  5. **依赖与回滚**：检测本机运行时环境、一键自动安装缺失依赖，以及同步前快照一键回滚。
- **按共有项目条件同步历史对话**：使用 SQLite 在线备份安全导出对话与 `brain/` 产物。**项目对话仅在两台电脑都存在该项目时才同步**（按 Git Remote 或手动别名匹配），无项目全局对话（`outside-of-project`）默认同步且可开关。
- **跨系统缺失依赖自动补齐**：自动将 Windows 路径转换为 macOS 路径，仅安装缺失的 `npm` / Python `.venv` / `uv tool` 依赖，并为缺失的市场插件弹出 `<plugin-card>` 一键安装卡片。
- **安全过滤与冲突保护**：
  - 默认严格排除 `.env`、`*.local.json`、`auth.json`、各类密钥/Token、`node_modules/`、`.venv/`、缓存及二进制可执行文件。
  - 归档解压内置 Zip-Slip 路径穿越防御。
  - 每次拉取与删除前自动生成本地快照（支持 `agy_sync_rollback` 回滚），双端冲突自动保留较新版并生成 `.sync-conflict-<deviceId>` 副本。
  - 主动删除采用**墓碑追踪 + 面板二次确认**，绝不静默误删本机文件。

## 界面预览

<p align="center">
  <img src="docs/screenshots/panel-overview-zh.png" alt="总览与模块开关（浅色主题）" width="860" />
</p>

<details open>
<summary><strong>更多界面：Skills 与插件三区对账、Git 远程项目、深色主题依赖与回滚</strong></summary>

| Skills / Plugins / Rules 三区自动隔离对账 | Git 远程仓库与跨系统项目绑定 |
| :---: | :---: |
| <img src="docs/screenshots/panel-reconcile-zh.png" alt="Skills 与插件对账" width="460" /> | <img src="docs/screenshots/panel-projects-zh.png" alt="Git 远程项目" width="460" /> |

<p align="center">
  <img src="docs/screenshots/panel-deps-dark-zh.png" alt="依赖检测与快照回滚（深色主题）" width="860" />
</p>

</details>

## 架构概览

```mermaid
flowchart LR
    WIN["公司 Windows 电脑"] -->|打包推送| GD["Google Drive (AntigravitySync/)"]
    MAC["家里 macOS 电脑"] -->|拉取与对账| GD
    GD -->|三路合并 + 自动快照| LOCAL["本机 ~/.gemini 与 ~/.agents"]
    LOCAL -->|跨系统路径重写 + 缺失依赖安装| READY["目标系统开箱即用"]
```

## 安装、更新与卸载

### 前置条件
- 两台电脑均已安装 **Node.js** 与 **Python 3.10+**。
- 已启用官方 **Google Drive (`gdrive`)** 插件并登录同一个 Google 账号（或使用 Google Drive 桌面端目录）。

### 方式一：直接交给 AI Agent 自动完成（推荐）

无需手动敲命令，直接把下面对应的指令发给 Antigravity 即可：

- **自动安装**：
  > 请帮我克隆 `https://github.com/ningyanhui/agy-sync` 到本地，并根据当前系统自动运行 `install.ps1`（Windows）或 `install.sh`（macOS/Linux）安装 `agy-sync` 插件。
- **自动更新**：
  > 请帮我在本地 `agy-sync` 仓库拉取最新代码（`git pull`），并重新运行 `install.ps1`（Windows）或 `install.sh`（macOS/Linux）原地更新插件。
- **自动卸载**：
  > 请帮我运行 `agy-sync` 仓库里的 `uninstall.ps1`（Windows）或 `uninstall.sh`（macOS/Linux）卸载插件（默认保留本地同步配置和快照）。

### 方式二：手动终端命令

#### 安装
**Windows (PowerShell)：**
```powershell
git clone https://github.com/ningyanhui/agy-sync.git
cd agy-sync
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**macOS / Linux：**
```bash
git clone https://github.com/ningyanhui/agy-sync.git
cd agy-sync
bash ./install.sh
```

#### 更新
进入本地克隆的 `agy-sync` 目录执行 `git pull`，再重新运行一次 `install.ps1`（Windows）或 `install.sh`（macOS/Linux）即可完成原地热更新（不会丢失配置与快照）。

#### 卸载
- **Windows**：`powershell -ExecutionPolicy Bypass -File .\uninstall.ps1`（加 `-PurgeData` 可同时清理快照与配置）
- **macOS / Linux**：`bash ./uninstall.sh`（加 `--purge-data` 可同时清理快照与配置）

## 快速上手

1. 在 Antigravity 左侧导航栏或右侧辅助面板 `+` 菜单中打开 **Antigravity Sync**。
2. 打开右上角 **同步总开关**，并在「Skills 与插件对账」及「项目与对话」中将公司专属项拨为 **仅本机**。
3. 点击 **一键立即同步**（或在对话中说：*“开启多设备同步并立即与 Google Drive 执行一次双向同步”*）。
4. 回到另一台电脑安装 `agy-sync`、在 `gdrive` 登录同一个 Google 账号后点击 **一键立即同步**，即可自动拉取配置、共有项目对话并补齐缺失依赖。

## 开源协议

[MIT](LICENSE) © 2026 ningyanhui
