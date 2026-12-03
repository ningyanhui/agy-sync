const I18N = {
  zh: {
    loadingSubtitle: '加载同步状态中...',
    masterSwitch: '同步总开关',
    syncNow: '一键立即同步',
    syncing: '同步中...',
    tabOverview: '总览与开关',
    tabReconcile: 'Skills 与插件对账',
    tabProjects: '项目与对话',
    tabDeps: '依赖与回滚',
    statPendingLabel: '待推送本地变更',
    statTrackedLabel: '已跟踪配置/记忆',
    statPullLabel: '上次拉取',
    statPushLabel: '上次推送',
    modulesTitle: '同步模块开关',
    modulesHint: '勾选希望在多台设备间保持一致的内容（敏感凭据与密钥默认始终排除）。',
    transportTitle: '同步传输与频率',
    transportModeLabel: '传输模式',
    transportGdriveCli: '官方 gdrive 插件账号 (零配置)',
    transportDriveFolder: 'Google Drive 桌面端本地目录',
    intervalLabel: '自动检查间隔 (分钟)',
    driveFolderLabel: 'Google Drive 本地同步目录路径',
    driveFolderPh: '例如 G:\\My Drive 或 ~/Library/CloudStorage/GoogleDrive-...',
    saveTransport: '保存连接设置',
    reconcileTitle: 'Skills / Plugins / Rules 自动分区对账',
    reconcileHint: '已自动按 Plugins、Rules、Skills 隔离展示；首次同步默认取并集不丢本地项，关闭开关则保留“仅本机”。',
    searchPh: '搜索名称...',
    pluginsTitle: 'Plugins（插件）',
    pluginsHint: '市场插件同步安装清单与开关；自定义插件同步源码（排除 node_modules 与二进制）。',
    rulesTitle: 'Rules（全局规则）',
    rulesHint: '~/.gemini/config/rules/ 下的跨项目规则文件。',
    skillsTitle: 'Skills（技能）',
    skillsHint: '~/.gemini/config/skills/ 与 ~/.agents/skills/ 下的工作流技能（自动排除 .env 与 *.local.json）。',
    batchAllSync: '本区全同步',
    batchAllLocal: '本区仅本机',
    collapse: '折叠',
    expand: '展开',
    gitProjectsTitle: 'Git 远程仓库项目（跨系统自动匹配）',
    gitProjectsHint: '按 Git Remote URL 自动匹配 Windows 与 macOS 项目；双端都有同一仓库时自动同步其历史对话。',
    scanRootPh: '添加代码扫描根目录 (如 E:\\Projects 或 ~/code)',
    addRoot: '添加扫描目录',
    nonGitTitle: '非 Git 目录与跨系统别名绑定',
    nonGitHint: '普通文件夹（如 D:\\Projects\\my-notes ↔ ~/Documents/my-notes）可在两端绑定同一别名以同步对话。',
    bindCidPh: '共享别名 (如 my-notes)',
    bindPathPh: '本机文件夹绝对路径',
    bindProject: '绑定项目',
    depsTitle: '跨系统依赖检测与自动安装',
    depsHint: '仅安装缺失的 npm / Python / MCP 依赖，并自动重写 Windows ↔ macOS 路径。',
    checkDeps: '检测依赖',
    installDeps: '自动安装缺失依赖',
    snapshotsTitle: '同步前自动快照与一键回滚',
    snapshotsHint: '每次拉取或确认删除前自动备份，保留最近 3 份。',
    subtitleOn: (mode) => `多设备同步已开启 (${mode})`,
    subtitleOff: '多设备同步当前已关闭，打开右上角开关即可启用',
    modeDriveFolder: '本地 Drive 目录',
    modeGitRepo: '私有 Git 仓库',
    modeGdriveCli: '官方 gdrive 插件',
    transportGitRepo: '私有 Git 仓库 (推荐 · 纯后台零会话免装盘)',
    gitRepoUrlLabel: '私有 Git 仓库地址 (GitHub / GitLab / Gitee)',
    gitBranchLabel: '同步分支',
    gitProxyLabel: 'Git 代理地址（留空自动探测系统代理，填 direct 强制直连）',
    gitProxyPh: '例如 http://127.0.0.1:7897 或 socks5h://127.0.0.1:7897（留空自动）',
    createGhRepoBtn: '用 gh 一键创建私有仓库',
    gitRepoHint: '两台电脑填同一个私有仓库地址即可，纯后台 0 会话同步。',
    unitItems: '项',
    unitFiles: '文件',
    neverPulled: '尚未拉取',
    neverPushed: '尚未推送',
    participateSync: '参与同步',
    localOnlySwitch: '仅本机',
    noMatch: '暂无匹配项',
    copyUrl: '复制地址',
    copiedUrl: '已复制 Git Remote 地址',
    fillBind: '填入绑定',
    unbind: '解绑',
    rollbackBtn: '一键回滚',
    noSnapshots: '暂无同步快照。',
    noGitProjects: '暂未检测到 Git 远程仓库，可在上方添加代码根目录进行扫描。',
    noNonGitProjects: '暂无非 Git 项目目录。',
    depsHealthy: '当前设备依赖环境完整，无缺失项。',
    modules: {
      config: ['核心配置、Rules 与 Hooks', '~/.gemini/config/rules、skills、hooks.json、mcp_config.json 及便携设置'],
      plugins: ['插件清单与自定义插件源码', '市场插件开关与安装清单 + 自定义插件源码（自动排除 node_modules 与二进制）'],
      agentsSkills: ['~/.agents/skills 技能库', '通用工作流 Skills（自动排除 .env 与 *.local.json）'],
      memories: ['MemPalace 记忆库', '~/.mempalace/ 跨设备记忆（排除锁文件）'],
      conversations: ['共有项目历史对话与产物', '仅当两端设备都存在该项目时才同步（按 Git remote 或绑定匹配）'],
      globalConversations: ['无项目全局对话（按勾选白名单）', '不绑定工作区的通用对话；默认仅本机，在「项目与对话」中勾选的会话才会同步'],
      secrets: ['API Key 与环境变量（默认关闭）', '按勾选同步 .env、*.local.json、ai-providers.json 与跨系统环境变量（可选口令加密）'],
    },
    tabSecrets: '密钥与环境变量',
    secretsTitle: 'API Key 与环境变量同步',
    secretsHint: '默认关闭；仅显式勾选的文件与环境变量会参与同步。可设置同步口令（PBKDF2+HMAC 加密后上传，每台电脑输入一次保存在本机）。',
    secretsEnableLabel: '启用密钥同步',
    secretsPassphraseLabel: '可选同步口令（留空则直接随私有同步存储传输；设置后多台设备需填写相同口令）',
    secretsPassphrasePh: '输入同步口令以启用端到端加密...',
    savePassphraseBtn: '保存口令',
    clearPassphraseBtn: '清除口令',
    skillSecretsTitle: 'Skill / 配置本地密钥文件',
    skillSecretsHint: '自动扫描 .env、*.local.json 等文件（仅展示键名，绝不回显密钥值）。',
    pluginSecretsTitle: '插件数据与自定义密钥文件',
    pluginSecretsHint: '包含如 agy-powertools/ai-providers.json 等插件配置，也可手动添加主目录下的其他文件。',
    customSecretPathPh: '输入主目录下的文件路径 (如 plugin_data/agy-powertools/ai-providers.json 或绝对路径)',
    addSecretFileBtn: '添加文件',
    envSecretsTitle: '跨系统用户环境变量',
    envSecretsHint: 'Windows 写入当前用户环境变量（HKCU\\Environment），macOS 自动写入 ~/.zshrc 托管区块。',
    customEnvNamePh: '输入环境变量名 (如 ARK_API_KEY)',
    addSecretEnvBtn: '添加变量',
    status: {
      synced: ['已同步', 'ok'],
      local_only: ['仅本机', 'muted'],
      remote_only: ['仅云端', 'warn'],
      conflict: ['云端差异', 'warn'],
      remote_deleted: ['远端已删除', 'danger'],
      excluded: ['已排除', 'muted'],
    },
    projStatus: {
      shared: ['多机共享 · 同步对话', 'ok'],
      local_only: ['仅本机', 'muted'],
      remote_only: ['仅云端设备', 'warn'],
    },
    delAlertTitle: (n) => `待确认的远端删除 (${n} 项)`,
    delAlertHint: '以下项目曾同步过，但其他设备已将其删除。确认后将先自动建快照再删除本机副本。',
    keepLocal: '保留本机',
    confirmDelete: '确认同步删除',
    confAlertTitle: (n) => `云端同名内容差异 (${n} 项)`,
    confAlertHint: '多台设备已有同名但内容不同的 Skill / Plugin / Rule，请选择保留哪一方。',
    useRemote: '采用云端',
    devicesTitle: '已连接设备',
    devicesHint: '支持 3 台及以上设备对等同步；可随时移除不再使用的旧设备。',
    remoteDeleteBtn: '远端删除',
    removeDeviceBtn: '从云端移除',
    undoBtn: '撤销',
    currentDeviceBadge: '当前设备',
    pendingRemoveBadge: '待移除',
    autoSyncLabel: '定时自动检查与同步',
    autoSyncHint: '关闭后停止周期拉取，仅在您点击「一键立即同步」或模块「拉取 / 推送」时才消耗流量。',
    pullBtn: '拉取',
    pushBtn: '推送',
    pullScopeBtn: '拉取本区',
    pushScopeBtn: '推送本区',
    guideToggle: '收起/展开',
    guideOverviewTitle: '使用说明 · 同步总览与手动控制',
    guideOverviewBody: '关闭下方「定时自动检查」后后台零流量消耗；需要同步时可点右上角「一键立即同步」，或在每个模块右侧单独点「拉取 / 推送」。会话同步完整保留 brain/.system_generated/ 与 brain/scratch/ 记忆。',
    guideReconcileTitle: '使用说明 · Skills 与插件对账',
    guideReconcileBody: '按 Plugins、Rules、Skills 分区管理；关闭开关保留「仅本机」。调整后可直接点下方「拉取本区 / 推送本区」立即同步，无需全量同步。',
    guideProjectsTitle: '使用说明 · 项目与会话同步',
    guideProjectsBody: '双端均有同一 Git 仓库或绑定同一别名时，自动增量同步历史对话与 brain/ 产物（完整保留 .system_generated 与 scratch 记忆）并自动重写跨系统路径。',
    guideSecretsTitle: '使用说明 · 密钥与环境变量同步',
    guideSecretsBody: '默认关闭，仅勾选的文件和变量会同步。强烈建议设置同步口令进行端到端加密后再推送，支持单独拉取/推送密钥模块。',
    guideDepsTitle: '使用说明 · 依赖检测与自动快照',
    guideDepsBody: '换机拉取后可一键检测并补装缺失的 npm / Python / MCP 依赖。每次拉取或删除前均会自动生成快照，支持随时一键回滚。',
    globalConvsTitle: '无项目（全局）会话',
    globalConvsHint: '默认仅本机保存，勾选后同步该会话（含子 Agent 对话）；其他设备已勾选推送的会话将自动拉取。',
    globalConvSearchPh: '按标题或会话 ID 筛选无项目会话...',
    batchSelectAllGlobal: '全选当前',
    batchDeselectAllGlobal: '全不选',
    noGlobalConvs: '暂无无项目（全局）会话。',
    viewDiffBtn: '查看差异',
    diffPendingHint: '点击查看变更详情 ›',
    diffTitlePending: '待推送的本地变更详情',
    diffLoading: '正在计算文件差异...',
    diffEmpty: '当前没有文件内容差异（可能是元数据时间戳更新，刷新后即可同步）。',
    diffBinary: '二进制文件无法文本对比',
    diffTruncated: '差异内容过长，仅展示前 300 行。',
  },
  en: {
    loadingSubtitle: 'Loading sync status...',
    masterSwitch: 'Master Sync',
    syncNow: 'Sync Now',
    syncing: 'Syncing...',
    tabOverview: 'Overview',
    tabReconcile: 'Skills & Plugins',
    tabProjects: 'Projects',
    tabDeps: 'Deps & Rollback',
    statPendingLabel: 'Pending Local Changes',
    statTrackedLabel: 'Tracked Config & Memory',
    statPullLabel: 'Last Pull',
    statPushLabel: 'Last Push',
    modulesTitle: 'Sync Modules',
    modulesHint: 'Choose what stays consistent across your devices (secrets, tokens, and .env files are always excluded).',
    transportTitle: 'Sync Transport & Interval',
    transportModeLabel: 'Transport Mode',
    transportGdriveCli: 'Official gdrive plugin (Zero-config)',
    transportDriveFolder: 'Local Google Drive Desktop folder',
    intervalLabel: 'Auto-check Interval (min)',
    driveFolderLabel: 'Local Google Drive Folder Path',
    driveFolderPh: 'e.g. G:\\My Drive or ~/Library/CloudStorage/GoogleDrive-...',
    saveTransport: 'Save Connection Settings',
    reconcileTitle: 'Skills / Plugins / Rules Reconciliation',
    reconcileHint: 'Automatically grouped into Plugins, Rules, and Skills. First sync uses a lossless union; switch off to keep an item local-only.',
    searchPh: 'Filter by name...',
    pluginsTitle: 'Plugins',
    pluginsHint: 'Marketplace manifests & toggles + custom plugin source (excludes node_modules & binaries).',
    rulesTitle: 'Global Rules',
    rulesHint: 'Cross-project rule files under ~/.gemini/config/rules/.',
    skillsTitle: 'Skills',
    skillsHint: 'Workflow skills under ~/.gemini/config/skills/ and ~/.agents/skills/ (.env & *.local.json excluded).',
    batchAllSync: 'Sync All',
    batchAllLocal: 'Local Only All',
    collapse: 'Collapse',
    expand: 'Expand',
    gitProjectsTitle: 'Git Remote Projects (Auto-Matched)',
    gitProjectsHint: 'Matched across Windows & macOS via normalized Git Remote URL. Conversations sync when both devices have the repo.',
    scanRootPh: 'Add code root folder to scan (e.g. E:\\Projects or ~/code)',
    addRoot: 'Add Scan Root',
    nonGitTitle: 'Non-Git Folders & Cross-OS Bindings',
    nonGitHint: 'Bind non-Git folders (e.g. D:\\Projects\\my-notes ↔ ~/Documents/my-notes) to the same alias on both devices.',
    bindCidPh: 'Shared alias (e.g. my-notes)',
    bindPathPh: 'Absolute local folder path',
    bindProject: 'Bind Project',
    depsTitle: 'Cross-OS Dependency Check & Auto-Install',
    depsHint: 'Installs only missing npm / Python / MCP dependencies and rewrites Windows ↔ macOS paths.',
    checkDeps: 'Check Deps',
    installDeps: 'Auto-Install Missing',
    snapshotsTitle: 'Pre-Sync Snapshots & One-Click Rollback',
    snapshotsHint: 'Automatic backup before every pull or confirmed deletion (keeps last 3).',
    subtitleOn: (mode) => `Multi-device sync is ON (${mode})`,
    subtitleOff: 'Multi-device sync is OFF — toggle Master Sync to enable',
    modeDriveFolder: 'Local Drive Folder',
    modeGitRepo: 'Private Git Repo',
    modeGdriveCli: 'Official gdrive plugin',
    transportGitRepo: 'Private Git Repo (Recommended · Background, Zero Chats)',
    gitRepoUrlLabel: 'Private Git Repo URL (GitHub / GitLab / Gitee)',
    gitBranchLabel: 'Sync Branch',
    gitProxyLabel: 'Git Proxy URL (blank = auto-detect system proxy, "direct" = bypass)',
    gitProxyPh: 'e.g. http://127.0.0.1:7897 or socks5h://127.0.0.1:7897 (blank = auto)',
    createGhRepoBtn: 'Create Private GitHub Repo via gh',
    gitRepoHint: 'Use the same private repo URL on all devices for pure background sync.',
    unitItems: 'items',
    unitFiles: 'files',
    neverPulled: 'Never pulled',
    neverPushed: 'Never pushed',
    participateSync: 'Synced',
    localOnlySwitch: 'Local Only',
    noMatch: 'No matching items',
    copyUrl: 'Copy URL',
    copiedUrl: 'Copied Git Remote URL',
    fillBind: 'Fill Form',
    unbind: 'Unbind',
    rollbackBtn: 'Rollback',
    noSnapshots: 'No snapshots yet.',
    noGitProjects: 'No Git remote repositories detected yet. Add a scan root above.',
    noNonGitProjects: 'No non-Git project folders found.',
    depsHealthy: 'All local dependencies and runtimes look healthy.',
    modules: {
      config: ['Core Config, Rules & Hooks', '~/.gemini/config/rules, skills, hooks.json, mcp_config.json & portable settings'],
      plugins: ['Plugins Manifest & Custom Source', 'Marketplace toggles + custom plugin source (excludes node_modules & binaries)'],
      agentsSkills: ['~/.agents/skills Library', 'Shared workflow skills (.env & *.local.json excluded)'],
      memories: ['MemPalace Memories', '~/.mempalace/ cross-device memories (locks excluded)'],
      conversations: ['Shared-Project Conversations', 'Synced ONLY when both devices have the project (Git remote or manual binding)'],
      globalConversations: ['Global Conversations (Opt-in Whitelist)', 'Workspace-free conversations; local-only by default, only checked items sync'],
      secrets: ['API Keys & Env Vars (Off by Default)', 'Opt-in sync for .env, *.local.json, ai-providers.json & cross-OS env vars (optional passphrase)'],
    },
    tabSecrets: 'Secrets & Env',
    secretsTitle: 'API Keys & Environment Variables Sync',
    secretsHint: 'Disabled by default; only explicitly checked files and env vars sync. Optionally set a passphrase for PBKDF2+HMAC encryption.',
    secretsEnableLabel: 'Enable Secrets Sync',
    secretsPassphraseLabel: 'Optional Sync Passphrase (leave empty for direct private sync, or set same passphrase on all devices)',
    secretsPassphrasePh: 'Enter sync passphrase for encrypted bundle...',
    savePassphraseBtn: 'Save Passphrase',
    clearPassphraseBtn: 'Clear Passphrase',
    skillSecretsTitle: 'Skill & Config Secret Files',
    skillSecretsHint: 'Auto-discovers .env and *.local.json files (key names only; secret values are never displayed).',
    pluginSecretsTitle: 'Plugin Data & Custom Secret Files',
    pluginSecretsHint: 'Includes plugin configs like agy-powertools/ai-providers.json plus custom home paths.',
    customSecretPathPh: 'File path under home (e.g. plugin_data/agy-powertools/ai-providers.json or full path)',
    addSecretFileBtn: 'Add File',
    envSecretsTitle: 'Cross-OS User Environment Variables',
    envSecretsHint: 'Writes to HKCU\\Environment on Windows and managed ~/.zshrc block on macOS.',
    customEnvNamePh: 'Env var name (e.g. ARK_API_KEY)',
    addSecretEnvBtn: 'Add Env Var',
    status: {
      synced: ['Synced', 'ok'],
      local_only: ['Local Only', 'muted'],
      remote_only: ['Cloud Only', 'warn'],
      conflict: ['Conflict', 'warn'],
      remote_deleted: ['Deleted Remotely', 'danger'],
      excluded: ['Excluded', 'muted'],
    },
    projStatus: {
      shared: ['Shared · Syncs Chats', 'ok'],
      local_only: ['Local Only', 'muted'],
      remote_only: ['Remote Only', 'warn'],
    },
    delAlertTitle: (n) => `Pending Remote Deletions (${n})`,
    delAlertHint: 'These previously synced items were deleted on another device. Confirming creates a snapshot first.',
    keepLocal: 'Keep Local',
    confirmDelete: 'Confirm Delete',
    confAlertTitle: (n) => `Cloud Conflicts (${n})`,
    confAlertHint: 'Multiple devices modified these items. Choose which version to keep.',
    useRemote: 'Use Cloud',
    devicesTitle: 'Connected Devices',
    devicesHint: 'Supports 3+ peer devices; remove retired devices anytime.',
    remoteDeleteBtn: 'Delete Remote',
    removeDeviceBtn: 'Remove Device',
    undoBtn: 'Undo',
    currentDeviceBadge: 'This Device',
    pendingRemoveBadge: 'Pending Removal',
    autoSyncLabel: 'Scheduled Auto-Check & Sync',
    autoSyncHint: 'Turn off to stop periodic background polling and save bandwidth; sync only when you click Sync Now or a module Pull/Push button.',
    pullBtn: 'Pull',
    pushBtn: 'Push',
    pullScopeBtn: 'Pull Section',
    pushScopeBtn: 'Push Section',
    guideToggle: 'Toggle',
    guideOverviewTitle: 'Guide · Overview & Manual Control',
    guideOverviewBody: 'Disable Scheduled Auto-Check below for zero background traffic. Use Sync Now or per-module Pull / Push buttons anytime. Conversation sync preserves 100% of brain/.system_generated/ and brain/scratch/.',
    guideReconcileTitle: 'Guide · Skills & Plugins Reconciliation',
    guideReconcileBody: 'Manage Plugins, Rules, and Skills by section. Turn off any item to keep it local-only, then click Pull Section / Push Section to sync without waiting for a full run.',
    guideProjectsTitle: 'Guide · Projects & Conversations',
    guideProjectsBody: 'When both devices share a Git remote or alias, chat history and brain/ artifacts (including .system_generated and scratch) sync incrementally with automatic cross-OS path rewriting.',
    guideSecretsTitle: 'Guide · Secrets & Env Vars',
    guideSecretsBody: 'Disabled by default; only explicitly checked files and env vars sync. Set a passphrase for PBKDF2+HMAC encryption, and use Pull/Push Section to sync secrets independently.',
    guideDepsTitle: 'Guide · Dependencies & Snapshots',
    guideDepsBody: 'Detect and install missing npm / Python / MCP dependencies after pulling on a new machine. Snapshots are created automatically before every pull or confirmed deletion.',
    globalConvsTitle: 'Non-Project (Global) Conversations',
    globalConvsHint: 'Local-only by default. Check items to sync (including subagent trajectories); items pushed by other devices are pulled automatically.',
    globalConvSearchPh: 'Filter global conversations by title or ID...',
    batchSelectAllGlobal: 'Select Visible',
    batchDeselectAllGlobal: 'Deselect Visible',
    noGlobalConvs: 'No non-project (global) conversations found.',
    viewDiffBtn: 'View Diff',
    diffPendingHint: 'Click to inspect changes ›',
    diffTitlePending: 'Pending Local Changes',
    diffLoading: 'Computing file diffs...',
    diffEmpty: 'No file content differences found (metadata/mtime only).',
    diffBinary: 'Binary file — text diff unavailable',
    diffTruncated: 'Diff output truncated to the first 300 lines.',
  },
};

const ROUTE_TO_ACTION = {
  '/api/state': 'state',
  '/api/configure': 'configure',
  '/api/batch-actions': 'batch_actions',
  '/api/toggle-item': 'toggle_item',
  '/api/toggle-items-batch': 'toggle_items_batch',
  '/api/resolve-item': 'resolve_item',
  '/api/bind-project': 'bind_project',
  '/api/unbind-project': 'unbind_project',
  '/api/toggle-project': 'toggle_project',
  '/api/toggle-global-conversation': 'toggle_global_conversation',
  '/api/toggle-global-conversations-batch': 'toggle_global_conversations_batch',
  '/api/delete-remote-global-conversation': 'delete_remote_global_conversation',
  '/api/cancel-remote-conv-delete': 'cancel_remote_conv_delete',
  '/api/sync-now': 'sync_now',
  '/api/sync-progress': 'sync_progress',
  '/api/clear-progress': 'clear_progress',
  '/api/delete-remote-item': 'delete_remote_item',
  '/api/cancel-remote-delete': 'cancel_remote_delete',
  '/api/remove-device': 'remove_device',
  '/api/cancel-device-removal': 'cancel_device_removal',
  '/api/auto-sync-tick': 'auto_sync_tick',
  '/api/create-private-git-repo': 'create_private_git_repo',
  '/api/toggle-secret-file': 'toggle_secret_file',
  '/api/toggle-secret-env': 'toggle_secret_env',
  '/api/add-secret-file': 'add_secret_file',
  '/api/remove-secret-file': 'remove_secret_file',
  '/api/add-secret-env': 'add_secret_env',
  '/api/set-secrets-passphrase': 'set_secrets_passphrase',
  '/api/deps-check': 'deps_check',
  '/api/deps-install': 'deps_install',
  '/api/rollback': 'rollback',
  '/api/diff-item': 'diff_item',
  '/api/diff-pending': 'diff_pending',
};

let currentState = null;
const collapsedSections = new Set();

function activeLang() {
  const pref = currentState?.config?.uiLanguage || 'auto';
  if (pref === 'zh' || pref === 'en') return pref;
  return (navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
}

function t(key, ...args) {
  const dict = I18N[activeLang()] || I18N.en;
  const val = dict[key];
  return typeof val === 'function' ? val(...args) : (val ?? key);
}

function applyStaticI18n() {
  const lang = activeLang();
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  document.getElementById('langToggleBtn').textContent = lang === 'zh' ? 'EN' : '中文';

  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const k = el.dataset.i18n;
    if (k === 'collapse') {
      const target = el.dataset.collapseTarget;
      el.textContent = collapsedSections.has(target) ? t('expand') : t('collapse');
      return;
    }
    const dict = I18N[lang] || I18N.en;
    if (typeof dict[k] === 'string') el.textContent = dict[k];
  });
  document.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
    const dict = I18N[lang] || I18N.en;
    const k = el.dataset.i18nPlaceholder;
    if (typeof dict[k] === 'string') el.placeholder = dict[k];
  });
}

const IS_MCP_APP = typeof window.__AGY_MCP_APP_CALL__ === 'function';
let rpcChain = Promise.resolve();
let pendingOps = [];
let flushTimer = null;
let mutationEpoch = 0;
let inFlightMutations = 0;
let lastToggleToast = '';

function isRateLimitError(err) {
  return /too many|rate.?limit/i.test(String(err?.message || err || ''));
}

async function rawApiCall(url, body = null) {
  if (IS_MCP_APP || typeof window.__AGY_MCP_APP_CALL__ === 'function') {
    const action = ROUTE_TO_ACTION[url] || 'state';
    const data = await window.__AGY_MCP_APP_CALL__(action, body || {});
    if (!data || data.ok === false) {
      throw new Error(data?.error || 'Request failed');
    }
    return data;
  }
  const fetcher = window.sidecar?.fetch || fetch;
  const opts = body === null
    ? { method: 'GET' }
    : { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } };
  const res = await fetcher(url, opts);
  const data = await res.json();
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

async function api(url, body = null) {
  const exec = async () => {
    const delays = [1400, 2800];
    for (let attempt = 0; ; attempt++) {
      try {
        return await rawApiCall(url, body);
      } catch (err) {
        if (!isRateLimitError(err) || attempt >= delays.length) {
          throw err;
        }
        await new Promise((r) => setTimeout(r, delays[attempt]));
      }
    }
  };
  const task = rpcChain.then(exec, exec);
  rpcChain = task.catch(() => {});
  return task;
}

function updateSwitchLabelNear(inputEl, checked) {
  const lbl = inputEl?.closest?.('.switch-wrap')?.querySelector('.switch-label');
  if (lbl) lbl.textContent = checked ? t('participateSync') : t('localOnlySwitch');
}

function queueConfigOp(action, payload, toastMsg = '') {
  mutationEpoch += 1;
  pendingOps.push({ action, payload });
  if (toastMsg) lastToggleToast = toastMsg;
  clearTimeout(flushTimer);
  flushTimer = setTimeout(flushPendingOps, 350);
}

async function flushPendingOps() {
  if (!pendingOps.length) return;
  const ops = pendingOps.splice(0, pendingOps.length);
  const sentEpoch = mutationEpoch;
  const toastMsg = lastToggleToast;
  lastToggleToast = '';
  inFlightMutations += 1;
  try {
    const next = await api('/api/batch-actions', { ops });
    if (mutationEpoch === sentEpoch && pendingOps.length === 0) {
      renderState(next);
      if (toastMsg) showToast(toastMsg);
    }
  } catch (e) {
    showToast(e.message);
    if (currentState && pendingOps.length === 0 && mutationEpoch === sentEpoch) {
      renderState(currentState);
    }
  } finally {
    inFlightMutations = Math.max(0, inFlightMutations - 1);
  }
}

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add('hidden'), 3200);
}

function showBanner(html, type = 'warn') {
  const cls = type === 'danger' ? 'danger' : (type === 'ok' ? 'ok' : '');
  document.getElementById('bannerArea').innerHTML = `<div class="alert-card ${cls}">${html}</div>`;
}

function clearBanner() {
  document.getElementById('bannerArea').innerHTML = '';
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function renderState(state) {
  currentState = state;
  applyStaticI18n();

  const cfg = state.config || {};
  const st = state.status || {};
  const rec = state.reconciliation || { counts: {}, items: [], pendingDeletions: [], pendingConflicts: [] };
  const lang = activeLang();
  const dict = I18N[lang] || I18N.en;

  document.getElementById('masterToggle').checked = Boolean(cfg.syncEnabled);
  document.getElementById('statusDot').classList.toggle('active', Boolean(cfg.syncEnabled));

  const badge = document.getElementById('deviceBadge');
  badge.textContent = `${cfg.os || 'os'} · ${cfg.deviceName || cfg.deviceId || ''}`;
  badge.className = `badge ${cfg.syncEnabled ? 'ok' : 'muted'}`;

  const modeLabel = cfg.transport === 'git-repo'
    ? t('modeGitRepo')
    : (cfg.transport === 'drive-folder' ? t('modeDriveFolder') : t('modeGdriveCli'));
  document.getElementById('syncSubtitle').textContent = cfg.syncEnabled
    ? t('subtitleOn', modeLabel)
    : t('subtitleOff');

  const pendingCnt = st.pendingLocalChangesCount ?? 0;
  document.getElementById('statPending').textContent = `${pendingCnt} ${t('unitItems')}`;
  const pendingCard = document.getElementById('statPendingCard');
  const pendingHint = document.getElementById('statPendingHint');
  if (pendingCard && pendingHint) {
    pendingCard.classList.toggle('clickable', pendingCnt > 0);
    pendingHint.textContent = t('diffPendingHint');
    pendingHint.classList.toggle('hidden', pendingCnt <= 0);
  }
  document.getElementById('statTracked').textContent = `${(st.trackedConfigFiles ?? 0) + (st.trackedMemoryFiles ?? 0)} ${t('unitFiles')}`;
  document.getElementById('statPull').textContent = st.lastPullAt || t('neverPulled');
  document.getElementById('statPush').textContent = st.lastPushAt || t('neverPushed');

  const modBox = document.getElementById('moduleSwitches');
  const mods = cfg.modules || {};
  const modKeys = ['config', 'plugins', 'agentsSkills', 'memories', 'conversations', 'globalConversations', 'secrets'];
  modBox.innerHTML = modKeys.map((mk) => {
    const [title, desc] = dict.modules[mk] || [mk, ''];
    const checked = mk === 'secrets' ? Boolean(mods[mk]) : mods[mk] !== false;
    return `
      <div class="row-item">
        <div class="row-main">
          <div class="row-title">${escapeHtml(title)}</div>
          <div class="row-sub">${escapeHtml(desc)}</div>
        </div>
        <div class="mod-actions">
          <button class="btn xs" type="button" data-mod-sync-dir="pull" data-mod-sync-name="${mk}">${escapeHtml(t('pullBtn'))}</button>
          <button class="btn xs" type="button" data-mod-sync-dir="push" data-mod-sync-name="${mk}">${escapeHtml(t('pushBtn'))}</button>
          <label class="switch-wrap">
            <input type="checkbox" data-module="${mk}" ${checked ? 'checked' : ''} />
            <span class="slider"></span>
          </label>
        </div>
      </div>
    `;
  }).join('');

  modBox.querySelectorAll('input[data-module]').forEach((input) => {
    input.addEventListener('change', () => {
      updateSwitchLabelNear(input, input.checked);
      queueConfigOp(
        'configure',
        { modules: { [input.dataset.module]: input.checked } },
        lang === 'zh' ? '模块开关已保存' : 'Module toggle saved',
      );
    });
  });

  modBox.querySelectorAll('button[data-mod-sync-dir]').forEach((btn) => {
    btn.addEventListener('click', () => {
      triggerSync({ direction: btn.dataset.modSyncDir, modules: [btn.dataset.modSyncName] });
    });
  });

  const autoSyncEl = document.getElementById('autoSyncToggle');
  if (autoSyncEl) autoSyncEl.checked = cfg.autoSyncEnabled !== false;

  const trSelect = document.getElementById('transportSelect');
  trSelect.value = ['git-repo', 'drive-folder', 'gdrive-cli'].includes(cfg.transport) ? cfg.transport : 'gdrive-cli';
  document.getElementById('intervalInput').value = cfg.pullIntervalMinutes || 30;
  document.getElementById('driveFolderInput').value = cfg.driveFolderPath || '';
  document.getElementById('gitRepoUrlInput').value = cfg.gitRepoUrl || '';
  document.getElementById('gitBranchInput').value = cfg.gitBranch || 'main';
  const proxyEl = document.getElementById('gitProxyInput');
  if (proxyEl) proxyEl.value = cfg.gitProxyUrl || '';
  document.getElementById('driveFolderRow').classList.toggle('hidden', trSelect.value !== 'drive-folder');
  document.getElementById('gitRepoPanel').classList.toggle('hidden', trSelect.value !== 'git-repo');

  const alertTotal = (rec.pendingDeletions?.length || 0) + (rec.pendingConflicts?.length || 0);
  const recBadge = document.getElementById('reconcileBadge');
  recBadge.textContent = String(alertTotal);
  recBadge.classList.toggle('hidden', alertTotal === 0);

  renderProgressCard(state.progress);
  if (state.progress?.running) {
    startProgressPolling();
  }
  renderDevices(state);
  renderReconcile(rec);
  renderProjects(state);
  renderGlobalConversations(state);
  renderSecrets(state);
  renderDepsAndSnapshots(state.dependencies || {}, state.snapshots || []);
}

function renderSecrets(state) {
  const sv = state.secretsView || { skillFiles: [], pluginFiles: [], envVars: [], enabled: false, hasPassphrase: false, remoteEncrypted: false, allowedCount: 0 };
  const zh = activeLang() === 'zh';

  const badge = document.getElementById('secretsBadge');
  if (badge) {
    const cnt = sv.allowedCount || 0;
    const needsPassAlert = (sv.enabled && sv.remoteEncrypted && !sv.hasPassphrase) ||
      Boolean(state.progress?.summary?.pull?.secrets?.needsPassphrase);
    badge.textContent = needsPassAlert && cnt === 0 ? '!' : String(cnt);
    badge.className = `pill-count ${needsPassAlert ? 'danger' : 'info'}`;
    badge.classList.toggle('hidden', !needsPassAlert && (!sv.enabled || cnt === 0));
  }

  const toggle = document.getElementById('secretsModuleToggle');
  if (toggle) toggle.checked = Boolean(sv.enabled);

  const encBadge = document.getElementById('secretsEncBadge');
  if (encBadge) {
    if (sv.hasPassphrase) {
      encBadge.textContent = zh ? '已设口令 (PBKDF2 加密)' : 'Passphrase Set (Encrypted)';
      encBadge.className = 'badge ok';
    } else if (sv.remoteEncrypted) {
      encBadge.textContent = zh ? '云端已加密 · 需输入口令' : 'Remote Encrypted · Needs Passphrase';
      encBadge.className = 'badge warn';
    } else {
      encBadge.textContent = zh ? '未设口令 (直接同步)' : 'No Passphrase';
      encBadge.className = 'badge muted';
    }
  }

  const renderFileRows = (items, listId, badgeId) => {
    const el = document.getElementById(listId);
    const bEl = document.getElementById(badgeId);
    if (!el || !bEl) return;
    const allowedCnt = items.filter((x) => x.allowed).length;
    bEl.textContent = `${allowedCnt} / ${items.length}`;
    el.innerHTML = !items.length
      ? `<div class="empty-box">${escapeHtml(t('noMatch'))}</div>`
      : items.map((it) => {
          const keysSub = it.keyNames?.length ? ` · keys: ${it.keyNames.join(', ')}` : '';
          const statusBadge = it.exists
            ? `<span class="badge ok">${zh ? '本机存在' : 'Local'}</span>`
            : `<span class="badge warn">${zh ? '仅云端' : 'Cloud Only'}</span>`;
          const rmBtn = it.custom
            ? `<button class="btn sm danger-outline" data-rm-secret-file="${escapeHtml(it.fileId)}">×</button>`
            : '';
          return `
            <div class="row-item">
              <div class="row-main">
                <div class="row-title">
                  <span>${escapeHtml(it.fileId)}</span>
                  ${statusBadge}
                  ${it.inRemote ? `<span class="badge muted">${zh ? '已上云' : 'In Cloud'}</span>` : ''}
                </div>
                <div class="row-sub">${escapeHtml(it.localPath || it.fileId)}${escapeHtml(keysSub)}</div>
              </div>
              <div class="row-actions">
                ${rmBtn}
                <label class="switch-wrap">
                  <span class="switch-label">${escapeHtml(it.allowed ? t('participateSync') : t('localOnlySwitch'))}</span>
                  <input type="checkbox" data-secret-file-toggle="${escapeHtml(it.fileId)}" ${it.allowed ? 'checked' : ''} />
                  <span class="slider"></span>
                </label>
              </div>
            </div>
          `;
        }).join('');

    el.querySelectorAll('input[data-secret-file-toggle]').forEach((inp) => {
      inp.addEventListener('change', () => {
        updateSwitchLabelNear(inp, inp.checked);
        queueConfigOp(
          'toggle_secret_file',
          { fileId: inp.dataset.secretFileToggle, allowed: inp.checked },
          inp.checked ? t('participateSync') : t('localOnlySwitch'),
        );
      });
    });

    el.querySelectorAll('button[data-rm-secret-file]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          const next = await api('/api/remove-secret-file', { fileId: btn.dataset.rmSecretFile });
          renderState(next);
        } catch (e) {
          showToast(e.message);
        }
      });
    });
  };

  renderFileRows(sv.skillFiles || [], 'skillSecretsList', 'skillSecretsCountBadge');
  renderFileRows(sv.pluginFiles || [], 'pluginSecretsList', 'pluginSecretsCountBadge');

  const envEl = document.getElementById('envSecretsList');
  const envBadge = document.getElementById('envSecretsCountBadge');
  if (envEl && envBadge) {
    const envs = sv.envVars || [];
    const allowedCnt = envs.filter((x) => x.allowed).length;
    envBadge.textContent = `${allowedCnt} / ${envs.length}`;
    envEl.innerHTML = !envs.length
      ? `<div class="empty-box">${escapeHtml(t('noMatch'))}</div>`
      : envs.map((ev) => `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">
                <span>${escapeHtml(ev.name)}</span>
                ${ev.hasLocalValue
                  ? `<span class="badge ok">${zh ? `本机已配置 (${ev.valueLength} 字符)` : `Configured (${ev.valueLength} chars)`}</span>`
                  : `<span class="badge muted">${zh ? '本机未配置' : 'Not Set Locally'}</span>`}
                ${ev.inRemote ? `<span class="badge muted">${zh ? '已上云' : 'In Cloud'}</span>` : ''}
              </div>
            </div>
            <label class="switch-wrap">
              <span class="switch-label">${escapeHtml(ev.allowed ? t('participateSync') : t('localOnlySwitch'))}</span>
              <input type="checkbox" data-secret-env-toggle="${escapeHtml(ev.name)}" ${ev.allowed ? 'checked' : ''} />
              <span class="slider"></span>
            </label>
          </div>
        `).join('');

    envEl.querySelectorAll('input[data-secret-env-toggle]').forEach((inp) => {
      inp.addEventListener('change', () => {
        updateSwitchLabelNear(inp, inp.checked);
        queueConfigOp(
          'toggle_secret_env',
          { name: inp.dataset.secretEnvToggle, allowed: inp.checked },
          inp.checked ? t('participateSync') : t('localOnlySwitch'),
        );
      });
    });
  }
}

function closeModal() {
  document.getElementById('modalBackdrop')?.classList.add('hidden');
}

function openModal({ title, body, buttons }) {
  const backdrop = document.getElementById('modalBackdrop');
  const titleEl = document.getElementById('modalTitle');
  const bodyEl = document.getElementById('modalBody');
  const actionsEl = document.getElementById('modalActions');
  if (!backdrop || !titleEl || !bodyEl || !actionsEl) return;

  titleEl.textContent = title || '';
  bodyEl.textContent = body || '';
  actionsEl.innerHTML = '';
  for (const cfg of buttons || []) {
    const b = document.createElement('button');
    b.className = `btn ${cfg.cls || ''}`.trim();
    b.textContent = cfg.label;
    b.addEventListener('click', async () => {
      closeModal();
      if (cfg.onClick) await cfg.onClick();
    });
    actionsEl.appendChild(b);
  }
  backdrop.classList.remove('hidden');
}

document.getElementById('modalBackdrop')?.addEventListener('click', (e) => {
  if (e.target?.id === 'modalBackdrop') closeModal();
});

function closeDiffModal() {
  document.getElementById('diffModalBackdrop')?.classList.add('hidden');
}

document.getElementById('diffModalCloseBtn')?.addEventListener('click', closeDiffModal);
document.getElementById('diffModalBackdrop')?.addEventListener('click', (e) => {
  if (e.target?.id === 'diffModalBackdrop') closeDiffModal();
});

document.getElementById('statPendingCard')?.addEventListener('click', () => {
  const cnt = currentState?.status?.pendingLocalChangesCount ?? 0;
  if (cnt > 0) {
    openDiffModal({ mode: 'pending', title: t('diffTitlePending'), isConflict: false });
  }
});

async function openDiffModal({ mode, itemKey = '', title = '', isConflict = false }) {
  const backdrop = document.getElementById('diffModalBackdrop');
  const titleEl = document.getElementById('diffModalTitle');
  const countsEl = document.getElementById('diffModalCounts');
  const fileListEl = document.getElementById('diffFileList');
  const codeEl = document.getElementById('diffCodeArea');
  const actionsEl = document.getElementById('diffModalActions');
  if (!backdrop || !titleEl || !countsEl || !fileListEl || !codeEl || !actionsEl) return;

  const zh = activeLang() === 'zh';
  titleEl.textContent = title || (mode === 'pending' ? t('diffTitlePending') : itemKey);
  countsEl.innerHTML = '';
  fileListEl.innerHTML = '';
  codeEl.innerHTML = `<div class="diff-line meta">${escapeHtml(t('diffLoading'))}</div>`;
  actionsEl.innerHTML = '';
  backdrop.classList.remove('hidden');

  const closeBtn = document.createElement('button');
  closeBtn.className = 'btn';
  closeBtn.textContent = zh ? '关闭' : 'Close';
  closeBtn.addEventListener('click', closeDiffModal);

  if (isConflict && itemKey) {
    const keepBtn = document.createElement('button');
    keepBtn.className = 'btn';
    keepBtn.textContent = t('keepLocal');
    keepBtn.addEventListener('click', async () => {
      try {
        const next = await api('/api/resolve-item', { kind: 'conflict', itemKey, action: 'keep_local' });
        closeDiffModal();
        renderState(next);
        showToast(zh ? '已保留本机' : 'Kept local');
      } catch (e) { showToast(e.message); }
    });
    const remBtn = document.createElement('button');
    remBtn.className = 'btn primary';
    remBtn.textContent = t('useRemote');
    remBtn.addEventListener('click', async () => {
      try {
        const next = await api('/api/resolve-item', { kind: 'conflict', itemKey, action: 'use_remote' });
        closeDiffModal();
        renderState(next);
        showToast(zh ? '已采用云端' : 'Applied cloud');
      } catch (e) { showToast(e.message); }
    });
    actionsEl.appendChild(keepBtn);
    actionsEl.appendChild(remBtn);
  }
  actionsEl.appendChild(closeBtn);

  try {
    const res = mode === 'pending'
      ? await api('/api/diff-pending', {})
      : await api('/api/diff-item', { itemKey });
    if (!res?.ok) {
      codeEl.innerHTML = `<div class="diff-line del">${escapeHtml(res?.error || 'Failed to load diff')}</div>`;
      return;
    }

    const c = res.counts || {};
    countsEl.innerHTML = [
      [`${zh ? '修改' : 'Modified'}: ${c.modified || 0}`, 'warn'],
      [`${zh ? '仅本机' : 'Local Only'}: ${c.localOnly || 0}`, 'ok'],
      [`${zh ? '仅云端' : 'Cloud Only'}: ${c.remoteOnly || 0}`, 'muted'],
    ].map(([lbl, cls]) => `<span class="badge ${cls}">${escapeHtml(lbl)}</span>`).join('');

    const files = res.files || [];
    if (!files.length) {
      codeEl.innerHTML = `<div class="diff-line meta">${escapeHtml(t('diffEmpty'))}</div>`;
      return;
    }

    const renderFile = (idx) => {
      fileListEl.querySelectorAll('.diff-file-btn').forEach((b, i) => b.classList.toggle('active', i === idx));
      const f = files[idx];
      if (!f) return;
      if (f.isBinary) {
        codeEl.innerHTML = `<div class="diff-line meta">${escapeHtml(t('diffBinary'))} (cloud: ${f.remoteSize} B, local: ${f.localSize} B)</div>`;
        return;
      }
      const linesHtml = (f.diffLines || []).map((ln) => {
        let cls = 'diff-line';
        if (ln.startsWith('@@')) cls += ' hunk';
        else if (ln.startsWith('+++') || ln.startsWith('---')) cls += ' meta';
        else if (ln.startsWith('+')) cls += ' add';
        else if (ln.startsWith('-')) cls += ' del';
        return `<div class="${cls}">${escapeHtml(ln || ' ')}</div>`;
      }).join('');
      const truncNote = f.truncated ? `<div class="diff-line meta">${escapeHtml(t('diffTruncated'))}</div>` : '';
      codeEl.innerHTML = (linesHtml || `<div class="diff-line meta">${escapeHtml(t('diffEmpty'))}</div>`) + truncNote;
    };

    const statusMap = {
      modified: [zh ? '有修改' : 'modified', 'warn'],
      local_only: [zh ? '仅本机' : 'local', 'ok'],
      remote_only: [zh ? '仅云端' : 'cloud', 'muted'],
    };

    fileListEl.innerHTML = files.map((f, idx) => {
      const [sLbl, sCls] = statusMap[f.status] || [f.status, 'muted'];
      const statTxt = f.isBinary ? 'bin' : `+${f.addedLines || 0}/-${f.removedLines || 0}`;
      return `
        <button type="button" class="diff-file-btn" data-diff-idx="${idx}">
          <span class="diff-file-name">${escapeHtml(f.path)}</span>
          <span class="diff-file-meta">
            <span class="badge ${sCls}">${escapeHtml(sLbl)}</span>
            <span class="badge muted">${escapeHtml(statTxt)}</span>
          </span>
        </button>
      `;
    }).join('');

    fileListEl.querySelectorAll('.diff-file-btn').forEach((btn) => {
      btn.addEventListener('click', () => renderFile(Number(btn.dataset.diffIdx)));
    });
    renderFile(0);
  } catch (e) {
    codeEl.innerHTML = `<div class="diff-line del">${escapeHtml(e.message)}</div>`;
  }
}

function renderDevices(state) {
  const listEl = document.getElementById('devicesList');
  const badgeEl = document.getElementById('devicesCountBadge');
  if (!listEl || !badgeEl) return;
  const devices = state.devices || [];
  badgeEl.textContent = String(devices.length);
  const zh = activeLang() === 'zh';

  listEl.innerHTML = !devices.length
    ? `<div class="empty-box">${zh ? '暂无已连接设备记录' : 'No connected devices recorded yet.'}</div>`
    : devices.map((d) => {
        const curBadge = d.isCurrent ? `<span class="badge ok">${escapeHtml(t('currentDeviceBadge'))}</span>` : '';
        const remBadge = d.pendingRemoval ? `<span class="badge warn">${escapeHtml(t('pendingRemoveBadge'))}</span>` : '';
        const actionBtn = d.isCurrent
          ? ''
          : (d.pendingRemoval
              ? `<button class="btn sm" data-cancel-device="${escapeHtml(d.deviceId)}">${escapeHtml(t('undoBtn'))}</button>`
              : `<button class="btn sm danger-outline" data-remove-device="${escapeHtml(d.deviceId)}" data-device-name="${escapeHtml(d.deviceName)}">${escapeHtml(t('removeDeviceBtn'))}</button>`);
        return `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">
                <span>${escapeHtml(d.deviceName || d.deviceId)}</span>
                <span class="badge muted">${escapeHtml(d.os || 'unknown')}</span>
                ${curBadge}
                ${remBadge}
              </div>
              <div class="row-sub">${escapeHtml(d.deviceId)} · ${zh ? `共享项目 ${d.projectCount || 0}` : `${d.projectCount || 0} project(s)`}${d.updatedAt ? ` · ${escapeHtml(d.updatedAt)}` : ''}</div>
            </div>
            <div class="row-actions">${actionBtn}</div>
          </div>
        `;
      }).join('');

  listEl.querySelectorAll('button[data-remove-device]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const devId = btn.dataset.removeDevice;
      const devName = btn.dataset.deviceName || devId;
      openModal({
        title: zh ? `从云端移除设备「${devName}」？` : `Remove device "${devName}" from cloud?`,
        body: zh
          ? '将从云端设备列表中清除该机器（不会删除那台机器本地的任何文件，纯后台模式下会立即同步到云端）。'
          : 'This removes the device record from cloud metadata (does not delete local files on that machine).',
        buttons: [
          { label: zh ? '取消' : 'Cancel' },
          {
            label: zh ? '确认从云端移除' : 'Remove Device',
            cls: 'danger',
            onClick: async () => {
              try {
                const next = await api('/api/remove-device', { deviceId: devId });
                renderState(next);
                if (next.syncStarted) {
                  renderProgressCard(next.progress);
                  startProgressPolling();
                }
                showToast(zh ? '已提交设备移除' : 'Device removal queued');
              } catch (e) {
                showToast(e.message);
              }
            },
          },
        ],
      });
    });
  });

  listEl.querySelectorAll('button[data-cancel-device]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        const next = await api('/api/cancel-device-removal', { deviceId: btn.dataset.cancelDevice });
        renderState(next);
        showToast(zh ? '已撤销设备移除' : 'Canceled device removal');
      } catch (e) {
        showToast(e.message);
      }
    });
  });
}

const SYNC_STAGES = [
  { key: 'connect_remote', zh: '连接云端', en: 'Connect' },
  { key: 'pull_download', zh: '拉取下载', en: 'Download' },
  { key: 'apply_pull', zh: '应用合并', en: 'Merge' },
  { key: 'pack_push', zh: '打包变更', en: 'Pack' },
  { key: 'upload_push', zh: '上传完成', en: 'Upload' },
];

let syncProgressTimer = null;

function stopProgressPolling() {
  if (syncProgressTimer) {
    clearTimeout(syncProgressTimer);
    syncProgressTimer = null;
  }
}

function renderProgressCard(progress) {
  const area = document.getElementById('syncProgressArea');
  const syncBtn = document.getElementById('syncNowBtn');
  if (!area) return;

  if (!progress || (!progress.running && (!progress.stage || progress.stage === 'idle'))) {
    area.innerHTML = '';
    area.classList.add('hidden');
    if (syncBtn) {
      syncBtn.disabled = false;
      syncBtn.textContent = t('syncNow');
    }
    return;
  }

  const zh = activeLang() === 'zh';
  const isRunning = Boolean(progress.running);
  const isError = progress.stage === 'error' || Boolean(progress.error);
  const isDone = !isRunning && progress.stage === 'done' && !isError;
  const pct = Math.max(0, Math.min(100, Number(progress.percent || 0)));

  if (syncBtn) {
    syncBtn.disabled = isRunning;
    syncBtn.textContent = isRunning ? t('syncing') : t('syncNow');
  }

  const stageIdxMap = new Map(SYNC_STAGES.map((s, i) => [s.key, i]));
  const curIdx = isDone ? SYNC_STAGES.length : (stageIdxMap.get(progress.stage) ?? 0);

  const tr = progress.transport || currentState?.config?.transport || '';
  const targetLabel = tr === 'git-repo'
    ? (zh ? '私有 Git 仓库' : 'Private Git Repo')
    : 'Google Drive';
  let title = zh ? `正在执行 ${targetLabel} 双向同步...` : `Syncing with ${targetLabel}...`;
  if (isDone) title = zh ? `${targetLabel} 双向同步已完成` : `${targetLabel} sync completed`;
  else if (isError) title = zh ? '同步失败' : 'Sync failed';

  const cardCls = `progress-card${isDone ? ' done' : ''}${isError ? ' error' : ''}`;
  const fillCls = `progress-fill${isRunning ? ' running' : ''}${isError ? ' error' : ''}`;
  const detailText = progress.error || progress.detail || '';

  area.classList.remove('hidden');
  area.innerHTML = `
    <div class="${cardCls}">
      <div class="progress-header">
        <div class="progress-title">${escapeHtml(title)}</div>
        <div class="progress-meta">
          <span class="progress-pct">${pct}%</span>
          ${!isRunning ? `<button id="dismissProgressBtn" class="progress-close" title="Close">×</button>` : ''}
        </div>
      </div>
      <div class="progress-track">
        <div class="${fillCls}" style="width: ${pct}%;"></div>
      </div>
      <div class="progress-stages">
        ${SYNC_STAGES.map((st, idx) => {
          let cls = 'progress-stage';
          if (isDone || idx < curIdx) cls += ' done';
          else if (idx === curIdx) cls += isError ? ' error' : ' active';
          return `<div class="${cls}">${escapeHtml(zh ? st.zh : st.en)}</div>`;
        }).join('')}
      </div>
      ${detailText ? `<div class="progress-detail">${escapeHtml(detailText)}</div>` : ''}
    </div>
  `;

  if (!isRunning) {
    document.getElementById('dismissProgressBtn')?.addEventListener('click', async () => {
      try {
        await api('/api/clear-progress', {});
      } catch {}
      renderProgressCard(null);
    });
  }
}

function startProgressPolling() {
  if (syncProgressTimer) return;
  const baseDelay = IS_MCP_APP ? 3000 : 1200;
  const tick = async () => {
    if (!syncProgressTimer) return;
    if (pendingOps.length > 0 || inFlightMutations > 0) {
      syncProgressTimer = setTimeout(tick, baseDelay);
      return;
    }
    let nextDelay = baseDelay;
    try {
      const res = await api('/api/sync-progress');
      const prog = res?.progress;
      renderProgressCard(prog);
      if (!prog?.running) {
        stopProgressPolling();
        if (pendingOps.length === 0 && inFlightMutations === 0) {
          await loadAll();
        }
        const zh = activeLang() === 'zh';
        const secRes = prog?.summary?.pull?.secrets;
        if (prog?.error) {
          showToast(prog.error);
        } else if (secRes && (secRes.needsPassphrase || secRes.ok === false)) {
          const msg = zh
            ? '其余同步已完成，但加密密钥/环境变量解密失败：请到「密钥与环境变量」标签页填写或核对与另一台设备一致的同步口令后重新同步。'
            : 'Sync finished, but encrypted secrets failed to decrypt: check your sync passphrase in the Secrets & Env tab and re-sync.';
          showBanner(`<strong>${escapeHtml(msg)}</strong>`, 'danger');
          showToast(msg);
        } else if (prog?.stage === 'done') {
          showToast(zh ? '双向同步已完成' : 'Sync completed');
        }
        return;
      }
    } catch (err) {
      if (isRateLimitError(err)) nextDelay = 6000;
    }
    if (syncProgressTimer) {
      syncProgressTimer = setTimeout(tick, nextDelay);
    }
  };
  syncProgressTimer = setTimeout(tick, baseDelay);
}

function renderReconcile(rec) {
  const dict = I18N[activeLang()] || I18N.en;
  const zh = activeLang() === 'zh';

  const pendingRemArea = document.getElementById('pendingRemoteDeletesArea');
  if (pendingRemArea) {
    const prem = rec.pendingRemoteDeletes || [];
    pendingRemArea.innerHTML = prem.length === 0 ? '' : `
      <div class="alert-card">
        <strong>${zh ? `待同步提交的远端删除 (${prem.length} 项)` : `Queued Remote Deletions (${prem.length})`}</strong>
        <p class="hint">${zh ? '纯后台模式下会自动推送生效；若为 gdrive-cli 模式，将在下次同步推送时从云端移除。' : 'Auto-pushed in background mode, or committed to remote storage on next push.'}</p>
        <div class="items-list">
          ${prem.map((d) => `
            <div class="row-item">
              <div class="row-main">
                <div class="row-title">${escapeHtml(d.name)} <span class="badge warn">${escapeHtml(d.kind)}</span></div>
                <div class="row-sub">${escapeHtml(d.itemKey)}</div>
              </div>
              <button class="btn sm" data-cancel-remote-del="${escapeHtml(d.itemKey)}">${escapeHtml(t('undoBtn'))}</button>
            </div>
          `).join('')}
        </div>
      </div>
    `;
    pendingRemArea.querySelectorAll('button[data-cancel-remote-del]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          const next = await api('/api/cancel-remote-delete', { itemKey: btn.dataset.cancelRemoteDel });
          renderState(next);
          showToast(zh ? '已撤销远端删除' : 'Canceled remote delete');
        } catch (e) {
          showToast(e.message);
        }
      });
    });
  }

  const delArea = document.getElementById('pendingDeletionsArea');
  const dels = rec.pendingDeletions || [];
  delArea.innerHTML = dels.length === 0 ? '' : `
    <div class="alert-card danger">
      <strong>${escapeHtml(t('delAlertTitle', dels.length))}</strong>
      <p class="hint">${escapeHtml(t('delAlertHint'))}</p>
      <div class="items-list">
        ${dels.map((d) => `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">${escapeHtml(d.name)} <span class="badge danger">${escapeHtml(d.kind)}</span></div>
              <div class="row-sub">${escapeHtml(d.tombstone?.deletedBy || '')} · ${escapeHtml(d.tombstone?.deletedAt || '')}</div>
            </div>
            <div class="btn-group">
              <button class="btn" data-resolve="deletion" data-key="${escapeHtml(d.itemKey)}" data-action="keep_local">${escapeHtml(t('keepLocal'))}</button>
              <button class="btn danger" data-resolve="deletion" data-key="${escapeHtml(d.itemKey)}" data-action="delete">${escapeHtml(t('confirmDelete'))}</button>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;

  const confArea = document.getElementById('pendingConflictsArea');
  const confs = rec.pendingConflicts || [];
  confArea.innerHTML = confs.length === 0 ? '' : `
    <div class="alert-card">
      <strong>${escapeHtml(t('confAlertTitle', confs.length))}</strong>
      <p class="hint">${escapeHtml(t('confAlertHint'))}</p>
      <div class="items-list">
        ${confs.map((c) => `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">${escapeHtml(c.name)} <span class="badge warn">${escapeHtml(c.kind)}</span></div>
              <div class="row-sub">${escapeHtml(c.itemKey)}</div>
            </div>
            <div class="btn-group">
              <button class="btn" data-diff-item="${escapeHtml(c.itemKey)}" data-diff-title="${escapeHtml(c.name)}" data-diff-conflict="true">${escapeHtml(t('viewDiffBtn'))}</button>
              <button class="btn" data-resolve="conflict" data-key="${escapeHtml(c.itemKey)}" data-action="keep_local">${escapeHtml(t('keepLocal'))}</button>
              <button class="btn primary" data-resolve="conflict" data-key="${escapeHtml(c.itemKey)}" data-action="use_remote">${escapeHtml(t('useRemote'))}</button>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;

  document.querySelectorAll('button[data-diff-item]').forEach((btn) => {
    btn.addEventListener('click', () => {
      openDiffModal({
        mode: 'item',
        itemKey: btn.dataset.diffItem,
        title: btn.dataset.diffTitle || btn.dataset.diffItem,
        isConflict: btn.dataset.diffConflict === 'true',
      });
    });
  });

  document.querySelectorAll('button[data-resolve]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        const next = await api('/api/resolve-item', {
          kind: btn.dataset.resolve,
          itemKey: btn.dataset.key,
          action: btn.dataset.action,
        });
        renderState(next);
        showToast(activeLang() === 'zh' ? '已处理并更新状态' : 'Resolved');
      } catch (e) {
        showToast(e.message);
      }
    });
  });

  const c = rec.counts || {};
  document.getElementById('itemsSummary').innerHTML = [
    [dict.status.synced[0], c.synced || 0, 'ok'],
    [dict.status.local_only[0], c.local_only || 0, 'muted'],
    [dict.status.remote_only[0], c.remote_only || 0, 'warn'],
    [dict.status.conflict[0], c.conflict || 0, 'warn'],
    [dict.status.remote_deleted[0], c.remote_deleted || 0, 'danger'],
    [dict.status.excluded[0], c.excluded || 0, 'muted'],
  ].map(([lbl, n, cls]) => `<span class="badge ${cls}">${escapeHtml(lbl)}: ${n}</span>`).join('');

  const query = document.getElementById('itemSearch').value.trim().toLowerCase();
  const filtered = (rec.items || []).filter((it) => {
    if (query && !it.name.toLowerCase().includes(query) && !it.itemKey.toLowerCase().includes(query)) return false;
    return true;
  });

  const buckets = {
    plugins: filtered.filter((it) => it.kind === 'marketplace-plugin' || it.kind === 'custom-plugin'),
    rules: filtered.filter((it) => it.kind === 'rule'),
    skills: filtered.filter((it) => it.kind === 'config-skill' || it.kind === 'agents-skill'),
  };
  window.__AGY_SECTION_ITEMS__ = buckets;

  const renderSection = (sectionKey, listId, badgeId) => {
    const items = buckets[sectionKey] || [];
    const activeCnt = items.filter((it) => !it.excluded).length;
    document.getElementById(badgeId).textContent = `${activeCnt} / ${items.length}`;

    const listEl = document.getElementById(listId);
    listEl.classList.toggle('hidden', collapsedSections.has(sectionKey));
    listEl.innerHTML = items.length === 0
      ? `<div class="empty-box">${escapeHtml(t('noMatch'))}</div>`
      : items.map((it) => {
          const [label, cls] = dict.status[it.status] || [it.status, 'muted'];
          const canRemoteDel = ['synced', 'remote_only', 'conflict'].includes(it.status);
          const canDiff = it.kind !== 'marketplace-plugin' && ['conflict', 'local_only', 'remote_only'].includes(it.status);
          const diffBtn = canDiff
            ? `<button class="btn sm" data-diff-item="${escapeHtml(it.itemKey)}" data-diff-title="${escapeHtml(it.name)}" data-diff-conflict="${it.status === 'conflict' ? 'true' : 'false'}">${escapeHtml(t('viewDiffBtn'))}</button>`
            : '';
          const delBtn = canRemoteDel
            ? `<button class="btn sm danger-outline" data-remote-delete="${escapeHtml(it.itemKey)}" data-item-name="${escapeHtml(it.name)}" data-item-status="${escapeHtml(it.status)}" data-item-kind="${escapeHtml(it.kind)}">${escapeHtml(t('remoteDeleteBtn'))}</button>`
            : '';
          return `
            <div class="row-item">
              <div class="row-main">
                <div class="row-title">
                  <span>${escapeHtml(it.name)}</span>
                  <span class="badge muted">${escapeHtml(it.kind)}</span>
                  <span class="badge ${cls}">${escapeHtml(label)}</span>
                </div>
                <div class="row-sub">${escapeHtml(it.itemKey)}</div>
              </div>
              <div class="row-actions">
                ${diffBtn}
                ${delBtn}
                <label class="switch-wrap">
                  <span class="switch-label">${escapeHtml(it.excluded ? t('localOnlySwitch') : t('participateSync'))}</span>
                  <input type="checkbox" data-item-toggle="${escapeHtml(it.itemKey)}" ${it.excluded ? '' : 'checked'} />
                  <span class="slider"></span>
                </label>
              </div>
            </div>
          `;
        }).join('');

    listEl.querySelectorAll('button[data-diff-item]').forEach((btn) => {
      btn.addEventListener('click', () => {
        openDiffModal({
          mode: 'item',
          itemKey: btn.dataset.diffItem,
          title: btn.dataset.diffTitle || btn.dataset.diffItem,
          isConflict: btn.dataset.diffConflict === 'true',
        });
      });
    });

    listEl.querySelectorAll('button[data-remote-delete]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.dataset.remoteDelete;
        const name = btn.dataset.itemName || key;
        const status = btn.dataset.itemStatus || '';
        const kind = btn.dataset.itemKind || '';
        const onlyRemoteOption = status === 'remote_only' || kind === 'marketplace-plugin';

        const runRemoteDelete = async (deleteLocal) => {
          try {
            const next = await api('/api/delete-remote-item', { itemKey: key, deleteLocal });
            renderState(next);
            if (next.syncStarted) {
              renderProgressCard(next.progress);
              startProgressPolling();
            }
            showToast(zh ? '已提交远端删除' : 'Remote deletion queued');
          } catch (e) {
            showToast(e.message);
          }
        };

        const buttons = [{ label: zh ? '取消' : 'Cancel' }];
        if (onlyRemoteOption) {
          buttons.push({
            label: zh ? '从云端删除' : 'Delete from Cloud',
            cls: 'danger',
            onClick: () => runRemoteDelete(false),
          });
        } else {
          buttons.push({
            label: zh ? '仅删云端（保留本机）' : 'Cloud Only (Keep Local)',
            cls: 'primary',
            onClick: () => runRemoteDelete(false),
          });
          buttons.push({
            label: zh ? '云端与本机双删（先建快照）' : 'Delete Cloud & Local',
            cls: 'danger',
            onClick: () => runRemoteDelete(true),
          });
        }

        openModal({
          title: zh ? `远端删除「${name}」？` : `Delete "${name}" from cloud?`,
          body: onlyRemoteOption
            ? (zh ? '将从云端清单和同步包中移除该条目，其他已同步设备会收到确认提示。' : 'Removes this item from cloud metadata and bundles; other devices will be prompted.')
            : (zh ? '可选择仅从云端移除（本机自动设为“仅本机”保留），或先自动建快照再同时删除本机与云端。其他设备均需确认后才会删除。' : 'Choose whether to remove only from cloud (keeping local as local-only) or delete both cloud and local after creating a snapshot.'),
          buttons,
        });
      });
    });

    listEl.querySelectorAll('input[data-item-toggle]').forEach((inp) => {
      inp.addEventListener('change', () => {
        updateSwitchLabelNear(inp, inp.checked);
        queueConfigOp(
          'toggle_item',
          { itemKey: inp.dataset.itemToggle, excluded: !inp.checked },
          inp.checked ? t('participateSync') : t('localOnlySwitch'),
        );
      });
    });
  };

  renderSection('plugins', 'pluginsItemsList', 'pluginsCountBadge');
  renderSection('rules', 'rulesItemsList', 'rulesCountBadge');
  renderSection('skills', 'skillsItemsList', 'skillsCountBadge');
}

function renderProjects(state) {
  const dict = I18N[activeLang()] || I18N.en;
  const pv = state.projectsView || { gitProjects: [], nonGitProjects: [], knownProjectRoots: [], counts: {} };
  const gitList = pv.gitProjects || [];
  const nonGitList = pv.nonGitProjects || [];
  const roots = pv.knownProjectRoots || [];
  const counts = pv.counts || {};

  document.getElementById('gitCounts').innerHTML = [
    [`Git: ${counts.gitTotal ?? gitList.length}`, 'muted'],
    [`${activeLang() === 'zh' ? '双端共有' : 'Shared'}: ${counts.gitShared ?? 0}`, counts.gitShared > 0 ? 'ok' : 'muted'],
    [`${dict.status.excluded[0]}: ${counts.excludedCount ?? 0}`, counts.excludedCount > 0 ? 'warn' : 'muted'],
  ].map(([lbl, cls]) => `<span class="badge ${cls}">${escapeHtml(lbl)}</span>`).join('');

  document.getElementById('projectRootsChips').innerHTML = roots.map((r) => `
    <span class="badge muted">${escapeHtml(r)} <button type="button" data-rm-root="${escapeHtml(r)}" style="border:none;background:none;color:inherit;cursor:pointer;padding:0 2px;">×</button></span>
  `).join('');
  document.querySelectorAll('button[data-rm-root]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        const next = await api('/api/remove-project-root', { localPath: btn.dataset.rmRoot });
        renderState(next);
      } catch (e) {
        showToast(e.message);
      }
    });
  });

  const gitEl = document.getElementById('gitProjectsList');
  gitEl.innerHTML = !gitList.length
    ? `<div class="empty-box">${escapeHtml(t('noGitProjects'))}</div>`
    : gitList.map((g) => {
        const [stLabel, stCls] = g.excluded
          ? dict.status.excluded
          : (dict.projStatus[g.syncStatus] || dict.projStatus.local_only);
        const methodBadge = g.matchMethod === 'git_remote_subrepo'
          ? `<span class="badge muted">${activeLang() === 'zh' ? '子仓库' : 'subrepo'}</span>`
          : '';
        const convBadge = g.conversationCount > 0
          ? `<span class="badge muted">${g.conversationCount} ${activeLang() === 'zh' ? '对话' : 'chats'}</span>`
          : '';
        const remoteDev = g.devices?.length ? ` · ${g.devices.join(', ')}` : '';
        const subLine = g.localPath
          ? `${escapeHtml(g.localPath)}${escapeHtml(remoteDev)}`
          : `${activeLang() === 'zh' ? '尚未克隆到本机' : 'Not cloned locally'}${escapeHtml(remoteDev)}`;
        return `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">
                <span>${escapeHtml(g.repoName || g.canonicalId)}</span>
                <span class="badge ${stCls}">${escapeHtml(stLabel)}</span>
                ${methodBadge}
                ${convBadge}
              </div>
              ${g.gitRemote ? `<div class="row-sub"><code>${escapeHtml(g.gitRemote)}</code></div>` : ''}
              <div class="row-sub">${subLine}</div>
            </div>
            <div class="btn-group">
              ${g.gitRemote ? `<button class="btn" data-copy-remote="${escapeHtml(g.gitRemote)}">${escapeHtml(t('copyUrl'))}</button>` : ''}
              <label class="switch-wrap">
                <span class="switch-label">${escapeHtml(g.excluded ? t('localOnlySwitch') : t('participateSync'))}</span>
                <input type="checkbox" data-project-toggle="${escapeHtml(g.canonicalId)}" ${g.excluded ? '' : 'checked'} />
                <span class="slider"></span>
              </label>
            </div>
          </div>
        `;
      }).join('');

  gitEl.querySelectorAll('button[data-copy-remote]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(btn.dataset.copyRemote);
        showToast(t('copiedUrl'));
      } catch {
        showToast(btn.dataset.copyRemote);
      }
    });
  });

  const nonGitEl = document.getElementById('nonGitProjectsList');
  nonGitEl.innerHTML = !nonGitList.length
    ? `<div class="empty-box">${escapeHtml(t('noNonGitProjects'))}</div>`
    : nonGitList.map((p) => {
        const badgeHtml = p.excluded
          ? `<span class="badge muted">${escapeHtml(dict.status.excluded[0])}</span>`
          : (p.isBound
            ? `<span class="badge ok">${activeLang() === 'zh' ? '已绑定跨系统别名' : 'Bound'}</span>`
            : (p.requiresBinding
              ? `<span class="badge warn">${activeLang() === 'zh' ? '建议绑定跨系统别名' : 'Bind Suggested'}</span>`
              : `<span class="badge muted">${escapeHtml(p.matchMethod)}</span>`));
        const convBadge = p.conversationCount > 0
          ? `<span class="badge muted">${p.conversationCount} ${activeLang() === 'zh' ? '对话' : 'chats'}</span>`
          : '';
        const actionBtn = p.isBound
          ? `<button class="btn" data-unbind-cid="${escapeHtml(p.canonicalId)}">${escapeHtml(t('unbind'))}</button>`
          : (p.localPath ? `<button class="btn" data-fill-bind-path="${escapeHtml(p.localPath)}" data-fill-bind-cid="${escapeHtml(p.name || p.canonicalId)}">${escapeHtml(t('fillBind'))}</button>` : '');
        return `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">${escapeHtml(p.canonicalId)} ${badgeHtml} ${convBadge}</div>
              <div class="row-sub">${escapeHtml(p.localPath || '')}</div>
            </div>
            <div class="btn-group">
              ${actionBtn}
              <label class="switch-wrap">
                <span class="switch-label">${escapeHtml(p.excluded ? t('localOnlySwitch') : t('participateSync'))}</span>
                <input type="checkbox" data-project-toggle="${escapeHtml(p.canonicalId)}" ${p.excluded ? '' : 'checked'} />
                <span class="slider"></span>
              </label>
            </div>
          </div>
        `;
      }).join('');

  document.querySelectorAll('input[data-project-toggle]').forEach((inp) => {
    inp.addEventListener('change', () => {
      updateSwitchLabelNear(inp, inp.checked);
      queueConfigOp(
        'toggle_project',
        { canonicalProjectId: inp.dataset.projectToggle, excluded: !inp.checked },
        inp.checked ? t('participateSync') : t('localOnlySwitch'),
      );
    });
  });

  nonGitEl.querySelectorAll('button[data-fill-bind-path]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.getElementById('bindPathInput').value = btn.dataset.fillBindPath;
      document.getElementById('bindCidInput').value = btn.dataset.fillBindCid.replace(/[^a-zA-Z0-9._-]+/g, '-').toLowerCase();
      document.getElementById('bindCidInput').focus();
    });
  });

  nonGitEl.querySelectorAll('button[data-unbind-cid]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        const next = await api('/api/unbind-project', { canonicalProjectId: btn.dataset.unbindCid });
        renderState(next);
      } catch (e) {
        showToast(e.message);
      }
    });
  });
}

function renderGlobalConversations(state) {
  const dict = I18N[activeLang()] || I18N.en;
  const zh = activeLang() === 'zh';
  const listEl = document.getElementById('globalConvsList');
  const countsEl = document.getElementById('globalConvsCounts');
  if (!state || !state.globalConversationsView || typeof state.globalConversationsView !== 'object') {
    if (countsEl) {
      countsEl.innerHTML = `<span class="badge warn">${escapeHtml(zh ? '后端需重载' : 'Reload Required')}</span>`;
    }
    if (listEl) {
      listEl.innerHTML = `<div class="alert-card"><strong>${escapeHtml(zh ? '当前运行中的同步服务进程版本较旧，尚未提供无项目（全局）会话列表。' : 'Running sync backend process is outdated and does not provide globalConversationsView.')}</strong><div class="row-sub" style="margin-top:4px;">${escapeHtml(zh ? '请按 Ctrl+Shift+P 执行 Reload Window 或重启 Antigravity 后刷新。' : 'Run Reload Window or restart Antigravity, then refresh.')}</div></div>`;
    }
    return;
  }
  const gv = state.globalConversationsView;
  const counts = gv.counts || {};
  if (countsEl) {
    const chips = [
      [`${zh ? '总数' : 'Total'}: ${counts.total ?? 0}`, 'muted'],
      [`${zh ? '已选' : 'Selected'}: ${counts.selected ?? 0}`, (counts.selected || 0) > 0 ? 'ok' : 'muted'],
      [`${dict.status.synced[0]}: ${counts.synced ?? 0}`, (counts.synced || 0) > 0 ? 'ok' : 'muted'],
      [`${dict.status.remote_only[0]}: ${counts.remoteOnly ?? 0}`, (counts.remoteOnly || 0) > 0 ? 'warn' : 'muted'],
    ];
    if ((counts.localOnly || 0) > 0) {
      chips.push([`${dict.status.local_only[0]}: ${counts.localOnly}`, 'muted']);
    }
    countsEl.innerHTML = chips.map(([lbl, cls]) => `<span class="badge ${cls}">${escapeHtml(lbl)}</span>`).join('');
  }

  const premEl = document.getElementById('pendingRemoteConvDeletesArea');
  if (premEl) {
    const prem = gv.pendingRemoteDeletes || [];
    premEl.innerHTML = prem.length === 0 ? '' : `
      <div class="alert-card" style="margin-bottom: 10px;">
        <strong>${zh ? `待从云端移除的无项目会话 (${prem.length})` : `Queued Cloud Conversation Deletions (${prem.length})`}</strong>
        <div class="items-list">
          ${prem.map((d) => `
            <div class="row-item">
              <div class="row-main">
                <div class="row-title">${escapeHtml(d.title || (zh ? '(无标题)' : '(Untitled)'))}</div>
                <div class="row-sub">${escapeHtml(d.conversationId)}</div>
              </div>
              <button class="btn sm" data-cancel-conv-del="${escapeHtml(d.conversationId)}">${escapeHtml(t('undoBtn'))}</button>
            </div>
          `).join('')}
        </div>
      </div>
    `;
    premEl.querySelectorAll('button[data-cancel-conv-del]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          const next = await api('/api/cancel-remote-conv-delete', { conversationId: btn.dataset.cancelConvDel });
          renderState(next);
          showToast(zh ? '已撤销云端删除' : 'Canceled cloud deletion');
        } catch (e) {
          showToast(e.message);
        }
      });
    });
  }

  if (!listEl) return;
  const query = (document.getElementById('globalConvSearch')?.value || '').trim().toLowerCase();
  const filtered = (gv.conversations || []).filter((c) => {
    if (!query) return true;
    return (c.title || '').toLowerCase().includes(query) || (c.conversationId || '').toLowerCase().includes(query);
  });
  window.__AGY_GLOBAL_CONV_IDS__ = filtered.map((c) => c.conversationId);

  listEl.innerHTML = filtered.length === 0
    ? `<div class="empty-box">${escapeHtml(t('noGlobalConvs'))}</div>`
    : filtered.map((c) => {
        const [stLabel, stCls] = dict.status[c.syncStatus] || [c.syncStatus, 'muted'];
        const titleText = c.title || (zh ? '(无标题会话)' : '(Untitled)');
        const stepBadge = `<span class="badge muted">${c.stepCount || 0} ${zh ? '步' : 'steps'}</span>`;
        const subBadge = c.subagentCount > 0
          ? `<span class="badge muted">+${c.subagentCount} ${zh ? '子会话' : 'subagents'}</span>`
          : '';
        const timeStr = (c.lastModifiedTime || '').replace('T', ' ').replace(/\.\d+Z$/, 'Z');
        const subLine = `${timeStr ? `${timeStr} · ` : ''}${c.conversationId.slice(0, 8)}`;
        const delBtn = c.inRemote && !c.pendingRemoteDelete
          ? `<button class="btn sm danger-outline" data-remote-conv-del="${escapeHtml(c.conversationId)}" data-conv-title="${escapeHtml(titleText)}">${escapeHtml(t('remoteDeleteBtn'))}</button>`
          : '';
        return `
          <div class="row-item">
            <div class="row-main">
              <div class="row-title">
                <span>${escapeHtml(titleText)}</span>
                <span class="badge ${stCls}">${escapeHtml(stLabel)}</span>
                ${stepBadge}
                ${subBadge}
              </div>
              <div class="row-sub">${escapeHtml(subLine)}</div>
            </div>
            <div class="btn-group">
              ${delBtn}
              <label class="switch-wrap">
                <span class="switch-label">${escapeHtml(c.selected ? t('participateSync') : t('localOnlySwitch'))}</span>
                <input type="checkbox" data-global-conv-toggle="${escapeHtml(c.conversationId)}" ${c.selected ? 'checked' : ''} />
                <span class="slider"></span>
              </label>
            </div>
          </div>
        `;
      }).join('');

  listEl.querySelectorAll('input[data-global-conv-toggle]').forEach((inp) => {
    inp.addEventListener('change', () => {
      updateSwitchLabelNear(inp, inp.checked);
      queueConfigOp(
        'toggle_global_conversation',
        { conversationId: inp.dataset.globalConvToggle, selected: inp.checked },
        inp.checked ? t('participateSync') : t('localOnlySwitch'),
      );
    });
  });

  listEl.querySelectorAll('button[data-remote-conv-del]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cid = btn.dataset.remoteConvDel;
      const title = btn.dataset.convTitle || cid;
      openModal({
        title: zh ? `从云端删除「${title}」？` : `Delete "${title}" from cloud?`,
        body: zh
          ? '将从云端索引和同步仓库中移除该全局会话（含子会话），本机历史对话会完整保留，并自动取消勾选。'
          : 'Removes this global conversation (and its subagents) from cloud storage while keeping your local copy.',
        buttons: [
          { label: zh ? '取消' : 'Cancel' },
          {
            label: zh ? '从云端删除' : 'Delete from Cloud',
            cls: 'danger',
            onClick: async () => {
              try {
                const next = await api('/api/delete-remote-global-conversation', { conversationId: cid });
                renderState(next);
                if (next.syncStarted) {
                  renderProgressCard(next.progress);
                  startProgressPolling();
                }
                showToast(zh ? '已提交云端会话删除' : 'Cloud conversation deletion queued');
              } catch (e) {
                showToast(e.message);
              }
            },
          },
        ],
      });
    });
  });
}

function renderDepsAndSnapshots(deps, snapshots) {
  const missingCount = (deps.missingRuntimes?.length || 0) +
    (deps.missingMarketplacePlugins?.length || 0) +
    (deps.missingPackageDeps?.length || 0) +
    (deps.missingMcpExecutables?.length || 0) +
    (deps.pathRewritesNeeded?.length || 0);
  const badge = document.getElementById('depsBadge');
  badge.textContent = String(missingCount);
  badge.classList.toggle('hidden', missingCount === 0);

  const rt = deps.runtimes || {};
  document.getElementById('runtimesGrid').innerHTML = Object.entries(rt).map(([k, v]) =>
    `<span class="badge ${v ? 'ok' : 'muted'}">${escapeHtml(k)}: ${v ? 'OK' : '-'}</span>`
  ).join('');

  const parts = [];
  if (deps.missingRuntimes?.length) {
    parts.push(`<p><strong>Runtimes (${deps.missingRuntimes.length}):</strong> ${deps.missingRuntimes.map((r) => `${escapeHtml(r.runtime)} (<code>${escapeHtml(r.installHint || '')}</code>)`).join(', ')}</p>`);
  }
  if (deps.missingMarketplacePlugins?.length) {
    parts.push(`<p><strong>Marketplace (${deps.missingMarketplacePlugins.length}):</strong> ${deps.missingMarketplacePlugins.map((m) => escapeHtml(m.dir)).join(', ')}</p>`);
  }
  if (deps.missingPackageDeps?.length) {
    parts.push(`<p><strong>Packages (${deps.missingPackageDeps.length}):</strong> ${deps.missingPackageDeps.map((p) => `${escapeHtml(p.name)} (${escapeHtml(p.type)})`).join(', ')}</p>`);
  }
  if (deps.missingMcpExecutables?.length) {
    parts.push(`<p><strong>MCP Executables (${deps.missingMcpExecutables.length}):</strong> ${deps.missingMcpExecutables.map((m) => escapeHtml(m.server)).join(', ')}</p>`);
  }
  if (deps.pathRewritesNeeded?.length) {
    parts.push(`<p><strong>Cross-OS Path Rewrites (${deps.pathRewritesNeeded.length}):</strong> ${deps.pathRewritesNeeded.map((p) => escapeHtml(p)).join(', ')}</p>`);
  }
  if (!parts.length) {
    parts.push(`<p class="hint">${escapeHtml(t('depsHealthy'))}</p>`);
  }
  document.getElementById('depsDetail').innerHTML = parts.join('');

  const snapEl = document.getElementById('snapshotsList');
  snapEl.innerHTML = !snapshots.length
    ? `<div class="empty-box">${escapeHtml(t('noSnapshots'))}</div>`
    : snapshots.map((s) => `
      <div class="row-item">
        <div class="row-main">
          <div class="row-title">${escapeHtml(s.snapshotId)} <span class="badge muted">${s.fileCount ?? 0} ${escapeHtml(t('unitFiles'))}</span></div>
          <div class="row-sub">${escapeHtml(s.createdAt || '')}</div>
        </div>
        <button class="btn" data-rollback="${escapeHtml(s.snapshotId)}">${escapeHtml(t('rollbackBtn'))}</button>
      </div>
    `).join('');

  snapEl.querySelectorAll('button[data-rollback]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        const next = await api('/api/rollback', { snapshotId: btn.dataset.rollback });
        renderState(next);
        showToast(`Rolled back: ${btn.dataset.rollback}`);
      } catch (e) {
        showToast(e.message);
      }
    });
  });
}

document.querySelectorAll('.tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach((x) => x.classList.remove('active'));
    document.querySelectorAll('.panel').forEach((p) => p.classList.remove('active'));
    tab.classList.add('active');
    document.getElementById(`tab-${tab.dataset.tab}`).classList.add('active');
  });
});

document.getElementById('langToggleBtn').addEventListener('click', async () => {
  const nextLang = activeLang() === 'zh' ? 'en' : 'zh';
  try {
    const next = await api('/api/configure', { uiLanguage: nextLang });
    renderState(next);
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('masterToggle').addEventListener('change', (e) => {
  queueConfigOp('configure', { syncEnabled: e.target.checked });
});

document.getElementById('transportSelect').addEventListener('change', (e) => {
  document.getElementById('driveFolderRow').classList.toggle('hidden', e.target.value !== 'drive-folder');
  document.getElementById('gitRepoPanel').classList.toggle('hidden', e.target.value !== 'git-repo');
});

document.getElementById('createGhRepoBtn')?.addEventListener('click', async () => {
  const zh = activeLang() === 'zh';
  const btn = document.getElementById('createGhRepoBtn');
  btn.disabled = true;
  try {
    const next = await api('/api/create-private-git-repo', { repoName: 'agy-sync-data' });
    renderState(next);
    showToast(zh ? `已绑定私有仓库: ${next.actionResult?.repoUrl || ''}` : `Configured private repo: ${next.actionResult?.repoUrl || ''}`);
  } catch (e) {
    showToast(e.message);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('autoSyncToggle')?.addEventListener('change', (e) => {
  const zh = activeLang() === 'zh';
  queueConfigOp(
    'configure',
    { autoSyncEnabled: e.target.checked },
    e.target.checked
      ? (zh ? '已开启定时自动检查' : 'Scheduled auto-check enabled')
      : (zh ? '已关闭定时自动检查（零后台流量）' : 'Scheduled auto-check disabled (zero background traffic)'),
  );
});

document.getElementById('saveTransportBtn').addEventListener('click', async () => {
  try {
    const next = await api('/api/configure', {
      transport: document.getElementById('transportSelect').value,
      pullIntervalMinutes: Number(document.getElementById('intervalInput').value) || 30,
      driveFolderPath: document.getElementById('driveFolderInput').value.trim(),
      gitRepoUrl: document.getElementById('gitRepoUrlInput').value.trim(),
      gitBranch: document.getElementById('gitBranchInput').value.trim() || 'main',
      gitProxyUrl: document.getElementById('gitProxyInput')?.value.trim() || '',
    });
    renderState(next);
    showToast(activeLang() === 'zh' ? '连接设置已保存' : 'Saved');
  } catch (e) {
    showToast(e.message);
  }
});

async function triggerSync({ direction = 'both', modules = null, compact = false } = {}) {
  const btn = document.getElementById('syncNowBtn');
  btn.disabled = true;
  btn.textContent = t('syncing');
  clearBanner();
  const zh = activeLang() === 'zh';
  let keepDisabled = false;
  try {
    const payload = { direction };
    if (Array.isArray(modules) && modules.length > 0) payload.modules = modules;
    if (compact) payload.compact = true;
    const res = await api('/api/sync-now', payload);
    if (res.alreadyRunning) {
      keepDisabled = true;
      renderProgressCard(res.progress);
      startProgressPolling();
      showToast(zh ? '同步正在进行中...' : 'Sync is already running...');
      return;
    }

    if (res.started && (res.mode === 'git-repo' || res.mode === 'drive-folder')) {
      keepDisabled = true;
      renderProgressCard(res.progress);
      startProgressPolling();
      const dirLabel = direction === 'pull' ? (zh ? '拉取' : 'pull') : (direction === 'push' ? (zh ? '推送' : 'push') : (zh ? '双向同步' : 'sync'));
      const modLabel = (Array.isArray(modules) && modules.length > 0) ? ` (${modules.join(', ')})` : '';
      showToast(zh ? `已开始后台${dirLabel}${modLabel}` : `Started background ${dirLabel}${modLabel}`);
      return;
    }

    if (res.requiresBackgroundMode) {
      let sentToCurrent = false;
      try {
        if (typeof window.__AGY_MCP_APP_SEND_MESSAGE__ === 'function') {
          await window.__AGY_MCP_APP_SEND_MESSAGE__(res.prompt);
          sentToCurrent = true;
        } else if (window.sidecar?.conversationId && window.sidecar?.agent?.sendMessage) {
          await window.sidecar.agent.sendMessage(res.prompt);
          sentToCurrent = true;
        }
      } catch {}

      if (sentToCurrent) {
        showToast(zh ? '已发送到当前对话执行同步（未新建会话）' : 'Sent sync request to current conversation');
        return;
      }

      showBanner(
        `<div class="card-head" style="align-items:center;">
          <div style="min-width:0;flex:1;">
            <strong>${zh ? '当前为「官方 gdrive 插件」模式（左侧全局视图无绑定对话）' : 'Official gdrive plugin mode (no bound conversation in global view)'}</strong>
            <div class="row-sub" style="margin-top:4px;">${zh ? '可点击右侧「复制同步指令」在任意对话发送，或切换为「私有 Git 仓库」实现免装 Drive 桌面端、纯后台 0 会话一键同步：' : 'Copy the sync prompt to any chat, or switch to Private Git Repo for zero-chat background sync:'}</div>
          </div>
          <div class="btn-group">
            <button id="copySyncPromptBtn" class="btn">${zh ? '复制同步指令' : 'Copy Prompt'}</button>
            <button id="goToGitRepoBtn" class="btn primary">${zh ? '切换私有 Git 仓库' : 'Use Private Git Repo'}</button>
          </div>
        </div>`
      );
      document.getElementById('copySyncPromptBtn')?.addEventListener('click', async () => {
        try {
          await navigator.clipboard.writeText(res.prompt);
          showToast(zh ? '已复制同步指令' : 'Prompt copied');
        } catch {}
      });
      document.getElementById('goToGitRepoBtn')?.addEventListener('click', () => {
        document.querySelector('.tab[data-tab="overview"]')?.click();
        const sel = document.getElementById('transportSelect');
        if (sel) {
          sel.value = 'git-repo';
          sel.dispatchEvent(new Event('change'));
        }
        document.getElementById('transportCard')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
  } catch (e) {
    showToast(e.message);
  } finally {
    if (!keepDisabled) {
      btn.disabled = false;
      btn.textContent = t('syncNow');
    }
  }
}

document.getElementById('syncNowBtn').addEventListener('click', () => triggerSync({ direction: 'both' }));

document.querySelectorAll('[data-sync-dir]').forEach((btn) => {
  btn.addEventListener('click', () => {
    const rawMods = (btn.dataset.syncModules || '').split(',').map((s) => s.trim()).filter(Boolean);
    triggerSync({ direction: btn.dataset.syncDir, modules: rawMods });
  });
});

(function initGuideCards() {
  let collapsed = {};
  try {
    collapsed = JSON.parse(localStorage.getItem('agySyncCollapsedGuides') || '{}');
  } catch {}
  document.querySelectorAll('.guide-card[data-guide-id]').forEach((card) => {
    const id = card.dataset.guideId;
    if (collapsed[id]) card.classList.add('collapsed');
    card.querySelector('.guide-head')?.addEventListener('click', () => {
      card.classList.toggle('collapsed');
      collapsed[id] = card.classList.contains('collapsed');
      try {
        localStorage.setItem('agySyncCollapsedGuides', JSON.stringify(collapsed));
      } catch {}
    });
  });
})();

document.getElementById('refreshBtn').addEventListener('click', loadAll);

document.getElementById('secretsModuleToggle')?.addEventListener('change', (e) => {
  queueConfigOp(
    'configure',
    { modules: { secrets: e.target.checked } },
    activeLang() === 'zh' ? '已更新密钥同步开关' : 'Updated secrets sync toggle',
  );
});

document.getElementById('savePassphraseBtn')?.addEventListener('click', async () => {
  const val = document.getElementById('secretsPassphraseInput').value;
  if (!val) return showToast(activeLang() === 'zh' ? '请输入同步口令' : 'Passphrase required');
  try {
    const next = await api('/api/set-secrets-passphrase', { passphrase: val });
    document.getElementById('secretsPassphraseInput').value = '';
    renderState(next);
    showToast(activeLang() === 'zh' ? '同步口令已保存在本机' : 'Passphrase saved locally');
  } catch (err) {
    showToast(err.message);
  }
});

document.getElementById('clearPassphraseBtn')?.addEventListener('click', async () => {
  try {
    const next = await api('/api/set-secrets-passphrase', { passphrase: '' });
    document.getElementById('secretsPassphraseInput').value = '';
    renderState(next);
    showToast(activeLang() === 'zh' ? '已清除同步口令' : 'Passphrase cleared');
  } catch (err) {
    showToast(err.message);
  }
});

document.getElementById('addSecretFileBtn')?.addEventListener('click', async () => {
  const inp = document.getElementById('customSecretPathInput');
  const p = inp.value.trim();
  if (!p) return showToast(activeLang() === 'zh' ? '请输入文件路径' : 'Path required');
  try {
    const next = await api('/api/add-secret-file', { path: p });
    inp.value = '';
    renderState(next);
    showToast(activeLang() === 'zh' ? '已加入同步白名单' : 'Added to sync allowlist');
  } catch (err) {
    showToast(err.message);
  }
});

document.getElementById('addSecretEnvBtn')?.addEventListener('click', async () => {
  const inp = document.getElementById('customEnvNameInput');
  const name = inp.value.trim();
  if (!name) return showToast(activeLang() === 'zh' ? '请输入变量名' : 'Env name required');
  try {
    const next = await api('/api/add-secret-env', { name });
    inp.value = '';
    renderState(next);
    showToast(activeLang() === 'zh' ? '已添加环境变量' : 'Added environment variable');
  } catch (err) {
    showToast(err.message);
  }
});
document.getElementById('itemSearch').addEventListener('input', () => currentState && renderReconcile(currentState.reconciliation));
document.getElementById('globalConvSearch')?.addEventListener('input', () => currentState && renderGlobalConversations(currentState));

document.getElementById('selectAllGlobalConvsBtn')?.addEventListener('click', async () => {
  const ids = window.__AGY_GLOBAL_CONV_IDS__ || [];
  if (!ids.length) return;
  try {
    const next = await api('/api/toggle-global-conversations-batch', { conversationIds: ids, selected: true });
    renderState(next);
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('deselectAllGlobalConvsBtn')?.addEventListener('click', async () => {
  const ids = window.__AGY_GLOBAL_CONV_IDS__ || [];
  if (!ids.length) return;
  try {
    const next = await api('/api/toggle-global-conversations-batch', { conversationIds: ids, selected: false });
    renderState(next);
  } catch (e) {
    showToast(e.message);
  }
});

document.querySelectorAll('button[data-collapse-target]').forEach((btn) => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.collapseTarget;
    if (collapsedSections.has(key)) {
      collapsedSections.delete(key);
    } else {
      collapsedSections.add(key);
    }
    applyStaticI18n();
    if (currentState) renderReconcile(currentState.reconciliation);
  });
});

document.querySelectorAll('button[data-batch-section]').forEach((btn) => {
  btn.addEventListener('click', async () => {
    const sec = btn.dataset.batchSection;
    const excluded = btn.dataset.batchExcluded === 'true';
    const items = (window.__AGY_SECTION_ITEMS__ && window.__AGY_SECTION_ITEMS__[sec]) || [];
    const keys = items.map((x) => x.itemKey);
    if (!keys.length) return;
    try {
      const next = await api('/api/toggle-items-batch', { itemKeys: keys, excluded });
      renderState(next);
    } catch (e) {
      showToast(e.message);
    }
  });
});

document.getElementById('addRootBtn').addEventListener('click', async () => {
  const lpath = document.getElementById('projectRootInput').value.trim();
  if (!lpath) return;
  try {
    const next = await api('/api/add-project-root', { localPath: lpath });
    renderState(next);
    document.getElementById('projectRootInput').value = '';
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('bindProjectBtn').addEventListener('click', async () => {
  const cid = document.getElementById('bindCidInput').value.trim();
  const lpath = document.getElementById('bindPathInput').value.trim();
  if (!lpath) return;
  try {
    const next = await api('/api/bind-project', { canonicalProjectId: cid, localPath: lpath });
    renderState(next);
    document.getElementById('bindCidInput').value = '';
    document.getElementById('bindPathInput').value = '';
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('checkDepsBtn').addEventListener('click', async () => {
  try {
    await api('/api/deps-check', {});
    await loadAll();
    showToast(activeLang() === 'zh' ? '依赖检测完成' : 'Dependency check complete');
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('installDepsBtn').addEventListener('click', async () => {
  const btn = document.getElementById('installDepsBtn');
  btn.disabled = true;
  try {
    const next = await api('/api/deps-install', {});
    renderState(next);
    showToast(activeLang() === 'zh' ? '缺失依赖处理完成' : 'Dependencies processed');
  } catch (e) {
    showToast(e.message);
  } finally {
    btn.disabled = false;
  }
});

async function loadAll() {
  try {
    const state = await api('/api/state');
    renderState(state);
  } catch (e) {
    showBanner(`${escapeHtml(e.message)}`, 'danger');
  }
}

function parseRgbLuminance(colorStr) {
  if (!colorStr) return null;
  const hex = colorStr.trim().match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (hex) {
    const h = hex[1].length === 3 ? hex[1].split('').map((c) => c + c).join('') : hex[1];
    const r = parseInt(h.slice(0, 2), 16);
    const g = parseInt(h.slice(2, 4), 16);
    const b = parseInt(h.slice(4, 6), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  }
  const rgb = colorStr.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
  if (rgb) {
    return (0.299 * Number(rgb[1]) + 0.587 * Number(rgb[2]) + 0.114 * Number(rgb[3])) / 255;
  }
  return null;
}

function syncHostTheme() {
  let bgResolved = '';
  const probe = document.createElement('div');
  probe.style.cssText = 'position:fixed;width:0;height:0;opacity:0;pointer-events:none;background:var(--background, var(--color-background-primary, transparent));';
  document.body.appendChild(probe);
  const probeBg = getComputedStyle(probe).backgroundColor;
  probe.remove();

  if (probeBg && probeBg !== 'rgba(0, 0, 0, 0)' && probeBg !== 'transparent') {
    bgResolved = probeBg;
  } else {
    bgResolved = getComputedStyle(document.body).backgroundColor;
  }

  const lum = parseRgbLuminance(bgResolved);
  const isLight = lum !== null
    ? lum > 0.55
    : window.matchMedia?.('(prefers-color-scheme: light)').matches;
  document.documentElement.dataset.syncTheme = isLight ? 'light' : 'dark';
}

window.__AGY_APPLY_THEME_HINT__ = (theme) => {
  if (theme === 'light' || theme === 'dark') {
    document.documentElement.dataset.syncTheme = theme;
  } else {
    syncHostTheme();
  }
};

window.__AGY_ON_TOOL_RESULT__ = (state) => {
  if (state && typeof state === 'object' && state.ok) {
    renderState(state);
  }
};

window.addEventListener('message', (event) => {
  if (event.data?.type === 'theme-change') {
    setTimeout(syncHostTheme, 0);
  }
});
window.matchMedia?.('(prefers-color-scheme: light)').addEventListener?.('change', syncHostTheme);

syncHostTheme();
if (window.__AGY_INITIAL_STATE__) {
  renderState(window.__AGY_INITIAL_STATE__);
} else {
  loadAll();
}
