import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

let SidecarApp;
let Response;
try {
  ({ SidecarApp, Response } = await import('sidecar_sdk'));
} catch {
  const sdkPath = path.join(os.homedir(), '.gemini', 'config', 'node_modules', 'sidecar_sdk', 'index.mjs');
  ({ SidecarApp, Response } = await import(pathToFileURL(sdkPath).href));
}

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = path.resolve(__dirname, '..', '..');
const RUN_PYTHON = path.join(PLUGIN_ROOT, 'scripts', 'run-python.mjs');
const BRIDGE_SCRIPT = path.join(PLUGIN_ROOT, 'scripts', 'panel_bridge.py');

const indexHtmlPath = path.join(__dirname, 'index.html');
const stylesCssPath = path.join(__dirname, 'styles.css');
const appJsPath = path.join(__dirname, 'app.js');
const logoPath = path.join(PLUGIN_ROOT, 'assets', 'logo.svg');

function callBridge(action, payload = {}) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [RUN_PYTHON, BRIDGE_SCRIPT, action], {
      cwd: PLUGIN_ROOT,
      windowsHide: true,
      env: { ...process.env, PLUGIN_ROOT },
    });

    let stdout = '';
    let stderr = '';
    const timeoutMs = action === 'sync_now' ? 120000 : 30000;
    const timer = setTimeout(() => {
      try { child.kill(); } catch {}
      resolve({ ok: false, error: `Bridge action '${action}' timed out.` });
    }, timeoutMs);

    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (d) => { stdout += d; });
    child.stderr.on('data', (d) => { stderr += d; });

    child.on('error', (err) => {
      clearTimeout(timer);
      resolve({ ok: false, error: err.message });
    });

    child.on('close', (code) => {
      clearTimeout(timer);
      const trimmed = stdout.trim();
      if (trimmed) {
        try {
          resolve(JSON.parse(trimmed));
          return;
        } catch {}
      }
      resolve({
        ok: false,
        error: stderr.trim() || `Bridge exited with code ${code}`,
      });
    });

    try {
      child.stdin.write(JSON.stringify(payload || {}));
      child.stdin.end();
    } catch {}
  });
}

const app = new SidecarApp();

app.page('/', () => fs.readFileSync(indexHtmlPath, 'utf-8'));

app.api('/styles.css', () => new Response(fs.readFileSync(stylesCssPath, 'utf-8'), {
  status: 200,
  headers: { 'Content-Type': 'text/css; charset=utf-8', 'Cache-Control': 'no-store' },
}), 'GET');

app.api('/app.js', () => new Response(fs.readFileSync(appJsPath, 'utf-8'), {
  status: 200,
  headers: { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-store' },
}), 'GET');

app.api('/logo.svg', () => new Response(
  fs.existsSync(logoPath) ? fs.readFileSync(logoPath, 'utf-8') : '',
  { status: 200, headers: { 'Content-Type': 'image/svg+xml; charset=utf-8' } }
), 'GET');

const READ_ONLY_ACTIONS = new Set(['state', 'sync_progress', 'deps_check', 'diff_item', 'diff_pending']);
let writeChain = Promise.resolve();

function queuedBridge(action, payload = {}) {
  if (READ_ONLY_ACTIONS.has(action)) {
    return callBridge(action, payload);
  }
  const next = writeChain.then(() => callBridge(action, payload), () => callBridge(action, payload));
  writeChain = next.catch(() => {});
  return next;
}

for (const [route, action] of [
  ['/api/state', 'state'],
  ['/api/configure', 'configure'],
  ['/api/batch-actions', 'batch_actions'],
  ['/api/toggle-item', 'toggle_item'],
  ['/api/toggle-items-batch', 'toggle_items_batch'],
  ['/api/resolve-item', 'resolve_item'],
  ['/api/bind-project', 'bind_project'],
  ['/api/unbind-project', 'unbind_project'],
  ['/api/toggle-project', 'toggle_project'],
  ['/api/toggle-global-conversation', 'toggle_global_conversation'],
  ['/api/toggle-global-conversations-batch', 'toggle_global_conversations_batch'],
  ['/api/delete-remote-global-conversation', 'delete_remote_global_conversation'],
  ['/api/cancel-remote-conv-delete', 'cancel_remote_conv_delete'],
  ['/api/add-project-root', 'add_project_root'],
  ['/api/remove-project-root', 'remove_project_root'],
  ['/api/sync-now', 'sync_now'],
  ['/api/sync-progress', 'sync_progress'],
  ['/api/clear-progress', 'clear_progress'],
  ['/api/delete-remote-item', 'delete_remote_item'],
  ['/api/cancel-remote-delete', 'cancel_remote_delete'],
  ['/api/remove-device', 'remove_device'],
  ['/api/cancel-device-removal', 'cancel_device_removal'],
  ['/api/auto-sync-tick', 'auto_sync_tick'],
  ['/api/create-private-git-repo', 'create_private_git_repo'],
  ['/api/toggle-secret-file', 'toggle_secret_file'],
  ['/api/toggle-secret-env', 'toggle_secret_env'],
  ['/api/add-secret-file', 'add_secret_file'],
  ['/api/remove-secret-file', 'remove_secret_file'],
  ['/api/add-secret-env', 'add_secret_env'],
  ['/api/set-secrets-passphrase', 'set_secrets_passphrase'],
  ['/api/deps-check', 'deps_check'],
  ['/api/deps-install', 'deps_install'],
  ['/api/rollback', 'rollback'],
  ['/api/diff-item', 'diff_item'],
  ['/api/diff-pending', 'diff_pending'],
]) {
  app.api(route, async (data = {}) => await queuedBridge(action, data), 'POST');
  if (route === '/api/state' || route === '/api/deps-check' || route === '/api/sync-progress') {
    app.api(route, async (data = {}) => await queuedBridge(action, data), 'GET');
  }
}

setTimeout(() => { callBridge('auto_sync_tick', {}).catch(() => {}); }, 5000);
setInterval(() => { callBridge('auto_sync_tick', {}).catch(() => {}); }, 60000);

app.run();
