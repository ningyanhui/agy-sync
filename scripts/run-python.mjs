#!/usr/bin/env node
import { spawnSync, spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = dirname(__dirname);

function probePython(cmd, baseArgs = []) {
  try {
    const res = spawnSync(cmd, [...baseArgs, '--version'], {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
      timeout: 3000
    });
    if (res.status === 0) {
      const out = `${res.stdout || ''} ${res.stderr || ''}`.trim();
      if (/Python\s+3\.\d+/i.test(out)) {
        return { cmd, baseArgs };
      }
    }
  } catch {
    // Ignore probe errors
  }
  return null;
}

function resolvePython() {
  const override = (process.env.AGY_SYNC_PYTHON || '').trim();
  if (override) {
    const hit = probePython(override, []);
    if (hit) return hit;
  }

  const candidates = process.platform === 'win32'
    ? [
        ['python', []],
        ['py', ['-3']],
        ['python3', []],
        [join(process.env.ProgramData || 'C:\\ProgramData', 'miniforge3', 'python.exe'), []],
        [join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python312', 'python.exe'), []],
        [join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python311', 'python.exe'), []]
      ]
    : [
        ['python3', []],
        ['/opt/homebrew/bin/python3', []],
        ['/usr/local/bin/python3', []],
        ['/usr/bin/python3', []],
        ['python', []]
      ];

  for (const [cmd, baseArgs] of candidates) {
    if (!cmd) continue;
    if (cmd.includes('/') || cmd.includes('\\')) {
      if (!existsSync(cmd)) continue;
    }
    const hit = probePython(cmd, baseArgs);
    if (hit) return hit;
  }
  return null;
}

const args = process.argv.slice(2);
if (args.length === 0) {
  process.stderr.write('Usage: run-python.mjs <script.py> [args...]\n');
  process.exit(2);
}

const py = resolvePython();
if (!py) {
  process.stderr.write(
    JSON.stringify({
      ok: false,
      error: 'Python 3 runtime not found. Install Python 3 or set AGY_SYNC_PYTHON.'
    }) + '\n'
  );
  process.exit(1);
}

const child = spawn(py.cmd, [...py.baseArgs, ...args], {
  stdio: 'inherit',
  windowsHide: true,
  env: {
    ...process.env,
    PYTHONUTF8: '1',
    PYTHONUNBUFFERED: '1',
    PLUGIN_ROOT: process.env.PLUGIN_ROOT || PLUGIN_ROOT
  }
});

child.on('error', (err) => {
  process.stderr.write(`Failed to launch Python: ${err.message}\n`);
  process.exit(1);
});

child.on('exit', (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code ?? 0);
});
