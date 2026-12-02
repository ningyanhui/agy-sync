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
    transportTitle: 'Google Drive 传输与频率',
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
    snapshotsHint: '每次拉取或确认删除前自动备份，保留最近 10 份。',
    subtitleOn: (mode) => `多设备同步已开启 (${mode})`,
    subtitleOff: '多设备同步当前已关闭，打开右上角开关即可启用',
    modeDriveFolder: '本地 Drive 目录',
    modeGdriveCli: '官方 gdrive 插件',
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
      globalConversations: ['无项目全局对话', '不绑定工作区的通用对话（outside-of-project）'],
    },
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
    transportGdriveApi: 'Google Drive 直连 API (OAuth 2.0，脱离对话)',
    modeGdriveApi: 'Google Drive 直连 API',
    oauthTitle: 'Google Drive 直连授权 (OAuth 2.0)',
    saveOAuth: '保存凭据',
    importOAuthJson: '导入 credentials.json',
    startOAuth: '浏览器授权登录',
    logoutOAuth: '退出授权',
    oauthGuideSummary: '如何获取一次性的 Google OAuth Client ID？（多台设备共用同一组）',
    oauthGuideBody: '1. 在 Google Cloud Console 启用 Google Drive API；2. OAuth 同意屏幕选 External 并添加自己为测试用户；3. 创建凭据 → OAuth 客户端 ID → 应用类型选「桌面应用 (Desktop app)」，将 Client ID 与 Secret 填入上方并点击「浏览器授权登录」。',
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
    transportTitle: 'Google Drive Transport & Interval',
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
    snapshotsHint: 'Automatic backup before every pull or confirmed deletion (keeps last 10).',
    subtitleOn: (mode) => `Multi-device sync is ON (${mode})`,
    subtitleOff: 'Multi-device sync is OFF — toggle Master Sync to enable',
    modeDriveFolder: 'Local Drive Folder',
    modeGdriveCli: 'Official gdrive plugin',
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
      globalConversations: ['Global Conversations', 'Workspace-free conversations (outside-of-project)'],
    },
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
    transportGdriveApi: 'Direct Google Drive API (OAuth 2.0, Standalone)',
    modeGdriveApi: 'Direct Google Drive API',
    oauthTitle: 'Direct Google Drive OAuth 2.0',
    saveOAuth: 'Save Credentials',
    importOAuthJson: 'Import credentials.json',
    startOAuth: 'Sign in with Google',
    logoutOAuth: 'Sign Out',
    oauthGuideSummary: 'How to create a one-time Google OAuth Client ID (shared across all devices)',
    oauthGuideBody: '1. Enable Google Drive API in Google Cloud Console; 2. Set OAuth consent screen to External & add yourself as a Test User; 3. Create OAuth Client ID (Desktop app), paste Client ID & Secret above, and click Sign in with Google.',
  },
};

const ROUTE_TO_ACTION = {
  '/api/state': 'state',
  '/api/configure': 'configure',
  '/api/toggle-item': 'toggle_item',
  '/api/toggle-items-batch': 'toggle_items_batch',
  '/api/resolve-item': 'resolve_item',
  '/api/bind-project': 'bind_project',
  '/api/unbind-project': 'unbind_project',
  '/api/toggle-project': 'toggle_project',
  '/api/sync-now': 'sync_now',
  '/api/sync-progress': 'sync_progress',
  '/api/clear-progress': 'clear_progress',
  '/api/delete-remote-item': 'delete_remote_item',
  '/api/cancel-remote-delete': 'cancel_remote_delete',
  '/api/remove-device': 'remove_device',
  '/api/cancel-device-removal': 'cancel_device_removal',
  '/api/auto-sync-tick': 'auto_sync_tick',
  '/api/sync-now': 'sync_now',
  '/api/oauth-save-client': 'oauth_save_client',
  '/api/oauth-start': 'oauth_start',
  '/api/oauth-logout': 'oauth_logout',
  '/api/deps-check': 'deps_check',
  '/api/deps-install': 'deps_install',
  '/api/rollback': 'rollback',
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

async function api(url, body = null) {
  if (typeof window.__AGY_MCP_APP_CALL__ === 'function') {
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

  const modeLabel = cfg.transport === 'drive-folder'
    ? t('modeDriveFolder')
    : (cfg.transport === 'gdrive-api' ? t('modeGdriveApi') : t('modeGdriveCli'));
  document.getElementById('syncSubtitle').textContent = cfg.syncEnabled
    ? t('subtitleOn', modeLabel)
    : t('subtitleOff');

  document.getElementById('statPending').textContent = `${st.pendingLocalChangesCount ?? 0} ${t('unitItems')}`;
  document.getElementById('statTracked').textContent = `${(st.trackedConfigFiles ?? 0) + (st.trackedMemoryFiles ?? 0)} ${t('unitFiles')}`;
  document.getElementById('statPull').textContent = st.lastPullAt || t('neverPulled');
  document.getElementById('statPush').textContent = st.lastPushAt || t('neverPushed');

  const modBox = document.getElementById('moduleSwitches');
  const mods = cfg.modules || {};
  const modKeys = ['config', 'plugins', 'agentsSkills', 'memories', 'conversations', 'globalConversations'];
  modBox.innerHTML = modKeys.map((mk) => {
    const [title, desc] = dict.modules[mk] || [mk, ''];
    return `
      <div class="row-item">
        <div class="row-main">
          <div class="row-title">${escapeHtml(title)}</div>
          <div class="row-sub">${escapeHtml(desc)}</div>
        </div>
        <label class="switch-wrap">
          <input type="checkbox" data-module="${mk}" ${mods[mk] !== false ? 'checked' : ''} />
          <span class="slider"></span>
        </label>
      </div>
    `;
  }).join('');

  modBox.querySelectorAll('input[data-module]').forEach((input) => {
    input.addEventListener('change', async () => {
      try {
        const next = await api('/api/configure', { modules: { [input.dataset.module]: input.checked } });
        renderState(next);
        showToast(lang === 'zh' ? '模块开关已保存' : 'Module toggle saved');
      } catch (e) {
        showToast(e.message);
      }
    });
  });

  const trSelect = document.getElementById('transportSelect');
  trSelect.value = cfg.transport || 'gdrive-cli';
  document.getElementById('intervalInput').value = cfg.pullIntervalMinutes || 30;
  document.getElementById('driveFolderInput').value = cfg.driveFolderPath || '';
  document.getElementById('driveFolderRow').classList.toggle('hidden', trSelect.value !== 'drive-folder');
  document.getElementById('gdriveApiPanel').classList.toggle('hidden', trSelect.value !== 'gdrive-api');

  const oa = state.oauth || {};
  const oaBadge = document.getElementById('oauthStatusBadge');
  if (oa.authorized) {
    oaBadge.textContent = lang === 'zh' ? '已授权' : 'Authorized';
    oaBadge.className = 'badge ok';
  } else if (oa.configured) {
    oaBadge.textContent = lang === 'zh' ? '待登录授权' : 'Needs Sign-In';
    oaBadge.className = 'badge warn';
  } else {
    oaBadge.textContent = lang === 'zh' ? '未配置' : 'Not Configured';
    oaBadge.className = 'badge muted';
  }
  document.getElementById('oauthEmailText').textContent = oa.email ? `${oa.email}` : (oa.clientIdPreview || '');
  document.getElementById('logoutOAuthBtn').classList.toggle('hidden', !oa.authorized);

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
  renderDepsAndSnapshots(state.dependencies || {}, state.snapshots || []);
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
    clearInterval(syncProgressTimer);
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

  let title = zh ? '正在执行 Google Drive 双向同步...' : 'Syncing with Google Drive...';
  if (isDone) title = zh ? 'Google Drive 双向同步已完成' : 'Google Drive sync completed';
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
  syncProgressTimer = setInterval(async () => {
    try {
      const res = await api('/api/sync-progress');
      const prog = res?.progress;
      renderProgressCard(prog);
      if (!prog?.running) {
        stopProgressPolling();
        await loadAll();
        const zh = activeLang() === 'zh';
        if (prog?.error) {
          showToast(prog.error);
        } else if (prog?.stage === 'done') {
          showToast(zh ? '双向同步已完成' : 'Sync completed');
        }
      }
    } catch {}
  }, 600);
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
        <p class="hint">${zh ? '纯后台模式下会自动推送生效；若为 gdrive-cli 模式，将在下次同步推送时从云端移除。' : 'Will be committed to Google Drive on next push.'}</p>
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
              <button class="btn" data-resolve="conflict" data-key="${escapeHtml(c.itemKey)}" data-action="keep_local">${escapeHtml(t('keepLocal'))}</button>
              <button class="btn primary" data-resolve="conflict" data-key="${escapeHtml(c.itemKey)}" data-action="use_remote">${escapeHtml(t('useRemote'))}</button>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;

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
      inp.addEventListener('change', async () => {
        try {
          const next = await api('/api/toggle-item', {
            itemKey: inp.dataset.itemToggle,
            excluded: !inp.checked,
          });
          renderState(next);
          showToast(inp.checked ? t('participateSync') : t('localOnlySwitch'));
        } catch (e) {
          showToast(e.message);
        }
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
  ].map(([lbl, cls]) => `<span class="badge ${cls}">${lbl}</span>`).join('');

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
    inp.addEventListener('change', async () => {
      try {
        const next = await api('/api/toggle-project', {
          canonicalProjectId: inp.dataset.projectToggle,
          excluded: !inp.checked,
        });
        renderState(next);
        showToast(inp.checked ? t('participateSync') : t('localOnlySwitch'));
      } catch (e) {
        showToast(e.message);
      }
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

function renderDepsAndSnapshots(deps, snapshots) {
  const missingCount = (deps.missingMarketplacePlugins?.length || 0) +
    (deps.missingPackageDeps?.length || 0) +
    (deps.missingMcpExecutables?.length || 0) +
    (deps.missingRuntimes?.length || 0);
  const badge = document.getElementById('depsBadge');
  badge.textContent = String(missingCount);
  badge.classList.toggle('hidden', missingCount === 0);

  const rt = deps.runtimes || {};
  document.getElementById('runtimesGrid').innerHTML = Object.entries(rt).map(([k, v]) =>
    `<span class="badge ${v ? 'ok' : 'muted'}">${escapeHtml(k)}: ${v ? 'OK' : '-'}</span>`
  ).join('');

  const parts = [];
  if (deps.missingMarketplacePlugins?.length) {
    parts.push(`<p><strong>Marketplace (${deps.missingMarketplacePlugins.length}):</strong> ${deps.missingMarketplacePlugins.map((m) => escapeHtml(m.dir)).join(', ')}</p>`);
  }
  if (deps.missingPackageDeps?.length) {
    parts.push(`<p><strong>Packages (${deps.missingPackageDeps.length}):</strong> ${deps.missingPackageDeps.map((p) => `${escapeHtml(p.name)} (${escapeHtml(p.type)})`).join(', ')}</p>`);
  }
  if (deps.missingMcpExecutables?.length) {
    parts.push(`<p><strong>MCP Executables (${deps.missingMcpExecutables.length}):</strong> ${deps.missingMcpExecutables.map((m) => escapeHtml(m.server)).join(', ')}</p>`);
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

document.getElementById('masterToggle').addEventListener('change', async (e) => {
  try {
    const next = await api('/api/configure', { syncEnabled: e.target.checked });
    renderState(next);
  } catch (err) {
    showToast(err.message);
  }
});

document.getElementById('transportSelect').addEventListener('change', (e) => {
  document.getElementById('driveFolderRow').classList.toggle('hidden', e.target.value !== 'drive-folder');
  document.getElementById('gdriveApiPanel').classList.toggle('hidden', e.target.value !== 'gdrive-api');
});

function setOAuthInlineMsg(html, type = 'warn') {
  const el = document.getElementById('oauthInlineMsg');
  if (!el) return;
  if (!html) {
    el.innerHTML = '';
    return;
  }
  const cls = type === 'danger' ? 'danger' : (type === 'ok' ? 'ok' : '');
  el.innerHTML = `<div class="alert-card ${cls}" style="margin-bottom:0;">${html}</div>`;
}

document.getElementById('saveOAuthBtn').addEventListener('click', async () => {
  const clientId = document.getElementById('oauthClientIdInput').value.trim();
  const clientSecret = document.getElementById('oauthClientSecretInput').value.trim();
  if (!clientId) return showToast(activeLang() === 'zh' ? '请填写 Client ID' : 'Client ID required');
  try {
    const next = await api('/api/oauth-save-client', { clientId, clientSecret });
    document.getElementById('oauthClientSecretInput').value = '';
    setOAuthInlineMsg('');
    renderState(next);
    showToast(activeLang() === 'zh' ? 'OAuth 凭据已安全保存在本机' : 'OAuth credentials saved locally');
  } catch (e) {
    setOAuthInlineMsg(`<strong>${escapeHtml(e.message)}</strong>`, 'danger');
    showToast(e.message);
  }
});

let oauthPollTimer = null;
async function triggerOAuthStart() {
  const zh = activeLang() === 'zh';
  const inputId = document.getElementById('oauthClientIdInput').value.trim();
  const inputSecret = document.getElementById('oauthClientSecretInput').value.trim();

  try {
    if (inputId && (!currentState?.oauth?.configured || inputSecret)) {
      const saved = await api('/api/oauth-save-client', { clientId: inputId, clientSecret: inputSecret });
      document.getElementById('oauthClientSecretInput').value = '';
      renderState(saved);
    }

    if (!currentState?.oauth?.configured && !inputId) {
      const guide = document.getElementById('oauthGuideDetails');
      if (guide) guide.open = true;
      document.getElementById('oauthClientIdInput')?.focus();
      setOAuthInlineMsg(
        `<strong>${zh ? '请先提供一次性的 Google OAuth Client ID（无法跳过向 Google 注册应用直接登录）' : 'Please provide a one-time Google OAuth Client ID first'}</strong>
         <div class="row-sub" style="margin-top:4px;">
           ${zh
             ? '① <a href="https://console.cloud.google.com/apis/credentials" target="_blank">打开 Google Cloud Console 创建桌面端 OAuth 凭据</a> 并下载 JSON，点击上方「导入 credentials.json」即可自动填入并直接拉起浏览器登录；<br/>② 或将传输模式改为「Google Drive 桌面端本地目录」（完全免填）。'
             : '① <a href="https://console.cloud.google.com/apis/credentials" target="_blank">Create a Desktop OAuth client in Google Cloud Console</a>, download JSON, and click "Import credentials.json" above to auto-fill & launch login.<br/>② Or switch Transport Mode to Drive Folder (zero credentials needed).'}
         </div>`,
        'warn'
      );
      return;
    }

    const res = await api('/api/oauth-start', {});
    setOAuthInlineMsg(
      `<strong>${zh ? '请在打开的浏览器窗口中完成 Google 账号授权...' : 'Complete Google authorization in your browser...'}</strong>
       ${res.authUrl ? `<div class="row-sub" style="margin-top:4px;word-break:break-all;"><a href="${escapeHtml(res.authUrl)}" target="_blank">${escapeHtml(res.authUrl)}</a></div>` : ''}`,
      'ok'
    );
    clearInterval(oauthPollTimer);
    let tries = 0;
    oauthPollTimer = setInterval(async () => {
      tries += 1;
      try {
        const st = await api('/api/state');
        if (st.oauth?.authorized) {
          clearInterval(oauthPollTimer);
          setOAuthInlineMsg('');
          renderState(st);
          showToast(zh ? 'Google Drive 授权成功！' : 'Google Drive authorized!');
        }
      } catch {}
      if (tries >= 90) clearInterval(oauthPollTimer);
    }, 2000);
  } catch (e) {
    setOAuthInlineMsg(`<strong>${escapeHtml(e.message)}</strong>`, 'danger');
    showToast(e.message);
  }
}

document.getElementById('startOAuthBtn').addEventListener('click', triggerOAuthStart);

document.getElementById('importOAuthJsonBtn').addEventListener('click', () => {
  const inp = document.getElementById('oauthJsonFileInput');
  if (inp) {
    inp.value = '';
    inp.click();
  }
});

document.getElementById('oauthJsonFileInput').addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const zh = activeLang() === 'zh';
  try {
    const parsed = JSON.parse(await file.text());
    const cred = parsed.installed || parsed.web || parsed;
    const cid = String(cred.client_id || cred.clientId || '').trim();
    const csec = String(cred.client_secret || cred.clientSecret || '').trim();
    if (!cid) {
      throw new Error(zh ? '该 JSON 文件中未找到 client_id 字段' : 'client_id not found in selected JSON file');
    }
    document.getElementById('oauthClientIdInput').value = cid;
    const saved = await api('/api/oauth-save-client', { clientId: cid, clientSecret: csec });
    document.getElementById('oauthClientSecretInput').value = '';
    renderState(saved);
    showToast(zh ? '已导入凭据，正在拉起浏览器授权...' : 'Credentials imported, starting sign-in...');
    await triggerOAuthStart();
  } catch (err) {
    setOAuthInlineMsg(`<strong>${escapeHtml(err.message)}</strong>`, 'danger');
    showToast(err.message);
  }
});

document.getElementById('logoutOAuthBtn').addEventListener('click', async () => {
  try {
    const next = await api('/api/oauth-logout', {});
    renderState(next);
    showToast(activeLang() === 'zh' ? '已退出 Google Drive 授权' : 'Signed out');
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('saveTransportBtn').addEventListener('click', async () => {
  try {
    const next = await api('/api/configure', {
      transport: document.getElementById('transportSelect').value,
      pullIntervalMinutes: Number(document.getElementById('intervalInput').value) || 30,
      driveFolderPath: document.getElementById('driveFolderInput').value.trim(),
    });
    renderState(next);
    showToast(activeLang() === 'zh' ? '连接设置已保存' : 'Saved');
  } catch (e) {
    showToast(e.message);
  }
});

document.getElementById('syncNowBtn').addEventListener('click', async () => {
  const btn = document.getElementById('syncNowBtn');
  btn.disabled = true;
  btn.textContent = t('syncing');
  clearBanner();
  const zh = activeLang() === 'zh';
  try {
    const res = await api('/api/sync-now', {});
    if (res.alreadyRunning) {
      renderProgressCard(res.progress);
      startProgressPolling();
      showToast(zh ? '同步正在进行中...' : 'Sync is already running...');
      return;
    }

    if (res.started && (res.mode === 'gdrive-api' || res.mode === 'drive-folder')) {
      renderProgressCard(res.progress);
      startProgressPolling();
      showToast(zh ? '已开始后台双向同步' : 'Started background sync');
      return;
    }

    if (res.requiresBackgroundMode) {
      showBanner(
        `<div class="card-head" style="align-items:center;">
          <div style="min-width:0;flex:1;">
            <strong>${zh ? '当前为「官方 gdrive 插件」模式，已禁止自动新建同步会话' : 'Auto-creating sync conversations is disabled in gdrive-cli mode'}</strong>
            <div class="row-sub" style="margin-top:4px;">${zh ? '请在「总览与开关 → Google Drive 传输与频率」中切换为「Google Drive 直连 API」或「Google Drive 桌面端本地目录」，即可纯后台运行并显示实时进度条，完全无需会话。' : 'Switch Transport Mode to Direct Google Drive API or Drive Folder below for pure background sync with live progress bar and zero conversations.'}</div>
          </div>
          <button id="goToTransportBtn" class="btn primary">${zh ? '去设置直连模式' : 'Configure Direct Sync'}</button>
        </div>`
      );
      document.getElementById('goToTransportBtn')?.addEventListener('click', () => {
        document.querySelector('.tab[data-tab="overview"]')?.click();
        document.getElementById('transportCard')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
  } catch (e) {
    showToast(e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = t('syncNow');
  }
});

document.getElementById('refreshBtn').addEventListener('click', loadAll);
document.getElementById('itemSearch').addEventListener('input', () => currentState && renderReconcile(currentState.reconciliation));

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
