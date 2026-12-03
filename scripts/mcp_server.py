"""Pure Python stdlib MCP stdio server (newline-delimited JSON-RPC 2.0) for agy-sync."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

# Ensure scripts/ is on sys.path when executed directly
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync import __version__  # noqa: E402
from agy_sync.bundle_sync import (  # noqa: E402
    apply_pull,
    mark_pushed,
    plan_pull,
    prepare_push,
    scan_local_state,
)
from agy_sync.config_store import load_sync_config, save_sync_config  # noqa: E402
from agy_sync.deps_provisioner import check_dependencies, install_dependencies  # noqa: E402
from agy_sync.paths import SyncPaths, resolve_remote_cache_dir  # noqa: E402
from agy_sync.project_matcher import (  # noqa: E402
    discover_local_projects,
    ensure_local_antigravity_project,
    inspect_local_project,
    preferred_project_id_from_summaries,
)
from agy_sync.reconcile import (  # noqa: E402
    reconcile_inventory,
    resolve_item_conflict,
    resolve_remote_deletion,
    toggle_item_exclusion,
)
from agy_sync.snapshots import list_snapshots, rollback_snapshot  # noqa: E402
from panel_bridge import dispatch as panel_dispatch  # noqa: E402

PANEL_URI = "ui://agy-sync/panel.html"
PLUGIN_ROOT = SCRIPTS_DIR.parent

TOOLS: list[dict[str, Any]] = [
    {
        "name": "agy_sync_status",
        "description": "Inspect agy-sync toggle state, device ID, Google Drive transport settings, pending local file changes, discovered projects, and rollback snapshots.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "agy_sync_configure",
        "description": "Enable/disable multi-device sync, toggle sync modules, set transport (gdrive-cli or drive-folder), driveRootFolderId, pullIntervalMinutes, or ignorePatterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "syncEnabled": {"type": "boolean"},
                "autoSyncEnabled": {"type": "boolean"},
                "transport": {"type": "string", "enum": ["gdrive-cli", "git-repo", "drive-folder"]},
                "driveFolderPath": {"type": "string"},
                "gitRepoUrl": {"type": "string"},
                "gitBranch": {"type": "string"},
                "gitProxyUrl": {"type": "string"},
                "driveRootFolderId": {"type": "string"},
                "driveRootName": {"type": "string"},
                "gdriveAccount": {"type": "string"},
                "pullIntervalMinutes": {"type": "integer", "minimum": 1},
                "uiLanguage": {"type": "string", "enum": ["auto", "zh", "en"]},
                "modules": {"type": "object"},
                "ignorePatterns": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_bind_project",
        "description": "Bind a local directory path to a canonicalProjectId (useful for non-Git folders across Windows and macOS), or list all discovered local projects when localPath is omitted.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canonicalProjectId": {"type": "string"},
                "localPath": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_prepare_push",
        "description": "Build staged sync bundles (config, plugins, skills, memories, and eligible conversations) in PLUGIN_DATA/staging/push and return the exact Google Drive upload plan (or sync directly if drive-folder transport is configured).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "includeConversations": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_mark_pushed",
        "description": "Record uploaded Google Drive file/folder IDs and update lastPushAt + lastSyncedHashes after gdrive uploads complete.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "driveRootFolderId": {"type": "string"},
                "remoteFileIds": {"type": "object"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_plan_pull",
        "description": "Inspect downloaded sync-meta.json and conversations-index.json to compute the shared-project intersection and list which bundles and conversations should be downloaded from Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "remoteMetaPath": {"type": "string"},
                "remoteConvIndexPath": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_apply_pull",
        "description": "Preview (dryRun=true) or apply downloaded sync bundles with automatic snapshot backup, 3-way merge, conflict preservation (.sync-conflict-*), URI rewriting, and optional missing dependency auto-installation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stagingDir": {"type": "string"},
                "dryRun": {"type": "boolean"},
                "autoInstallDeps": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_check_dependencies",
        "description": "Audit local plugins, MCP servers, runtimes, and skills for missing dependencies, missing Marketplace plugins, or foreign-OS command paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifestPath": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_install_dependencies",
        "description": "Auto-install ONLY missing Node/Python/MCP dependencies, rewrite foreign-OS paths in custom plugin configs, and report missing Marketplace plugins or system runtimes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifestPath": {"type": "string"},
                "dryRun": {"type": "boolean"},
                "allowInstallScripts": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_list_snapshots",
        "description": "List available pre-sync local snapshots created before pull operations.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "agy_sync_rollback",
        "description": "Roll back local configuration and conversation summary DB to a specific pre-sync snapshotId.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshotId": {"type": "string"},
            },
            "required": ["snapshotId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_reconcile",
        "description": "Reconcile local Skills, Plugins, and Rules against remote sync-meta.json, classifying synced, local_only, remote_only, conflict, remote_deleted (tombstones), and excluded items.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "agy_sync_toggle_item",
        "description": "Toggle whether an individual Skill, Plugin, or Rule participates in sync or stays local-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "itemKey": {"type": "string"},
                "excluded": {"type": "boolean"},
            },
            "required": ["itemKey", "excluded"],
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_resolve_item",
        "description": "Resolve a pending remote deletion (action='delete' or 'keep_local') or same-name conflict (action='keep_local' or 'use_remote') for a Skill, Plugin, or Rule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "itemKey": {"type": "string"},
                "kind": {"type": "string", "enum": ["deletion", "conflict"]},
                "action": {"type": "string"},
            },
            "required": ["itemKey", "kind", "action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "agy_sync_panel",
        "description": "Open the Antigravity Sync visual control panel (switches, Skills/Plugins reconciliation, project bindings, dependency installer, and snapshots).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "_meta": {
            "ui": {"resourceUri": PANEL_URI, "visibility": ["model", "app"]},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "global", "title": "Antigravity Sync"},
                ]
            },
        },
    },
    {
        "name": "agy_sync_panel_action",
        "description": "Internal UI action bridge for Antigravity Sync panel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string"},
                "payload": {"type": "object"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
]


def _load_manifest_if_given(paths: SyncPaths, cfg: dict[str, Any], manifest_path: str | None) -> dict[str, Any] | None:
    if manifest_path:
        cand = Path(manifest_path).expanduser()
    else:
        pull_dir = resolve_remote_cache_dir(paths, cfg)
        cand = pull_dir / "sync-meta.json"
        if not cand.exists() and pull_dir != paths.staging_pull_dir:
            cand = paths.staging_pull_dir / "sync-meta.json"
    if not cand.exists():
        return None
    data = json.loads(cand.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "dependenciesManifest" in data:
        return data["dependenciesManifest"]
    return data if isinstance(data, dict) else None


def handle_tool_call(name: str, args: dict[str, Any], paths: SyncPaths | None = None) -> dict[str, Any]:
    paths = paths or SyncPaths.discover()
    cfg = load_sync_config(paths)

    if name == "agy_sync_status":
        state = scan_local_state(paths, cfg)
        state["snapshotsCount"] = len(list_snapshots(paths))
        state["pluginDataDir"] = str(paths.plugin_data_dir)
        state["driveRootFolderId"] = cfg.get("driveRootFolderId", "")
        state["driveFolderPath"] = cfg.get("driveFolderPath", "")
        state["gitRepoUrl"] = cfg.get("gitRepoUrl", "")
        state["gitBranch"] = cfg.get("gitBranch", "main")
        return state

    if name == "agy_sync_configure":
        for key in ("syncEnabled", "autoSyncEnabled", "transport", "driveFolderPath", "gitRepoUrl", "gitBranch", "gitProxyUrl", "driveRootFolderId", "driveRootName", "gdriveAccount", "pullIntervalMinutes", "uiLanguage", "ignorePatterns"):
            if key in args and args[key] is not None:
                cfg[key] = args[key]
        if "modules" in args and isinstance(args["modules"], dict):
            mods = dict(cfg.get("modules") or {})
            for mk, mv in args["modules"].items():
                mods[mk] = bool(mv)
            cfg["modules"] = mods
        save_sync_config(paths, cfg)
        return {"ok": True, "config": cfg}

    if name == "agy_sync_bind_project":
        local_path = (args.get("localPath") or "").strip()
        cid = (args.get("canonicalProjectId") or "").strip()
        if not local_path:
            return {"ok": True, "projects": list(discover_local_projects(paths, cfg).values()), "bindings": cfg.get("projectBindings", {})}
        p = Path(local_path).expanduser()
        if not p.exists() or not p.is_dir():
            return {"ok": False, "error": f"Directory does not exist: {local_path}"}
        if not cid:
            cid = inspect_local_project(p)["canonicalId"]
        bindings = dict(cfg.get("projectBindings") or {})
        bindings[cid] = str(p)
        cfg["projectBindings"] = bindings
        save_sync_config(paths, cfg)
        reg = ensure_local_antigravity_project(
            paths,
            p,
            preferred_project_id=preferred_project_id_from_summaries(paths, p),
            os_name=cfg.get("os"),
        )
        return {"ok": True, "canonicalProjectId": cid, "localPath": str(p), "bindings": bindings, "registeredProject": reg}

    if name == "agy_sync_prepare_push":
        return prepare_push(paths, cfg, include_conversations=args.get("includeConversations"))

    if name == "agy_sync_mark_pushed":
        return mark_pushed(
            paths,
            cfg,
            drive_root_folder_id=str(args.get("driveRootFolderId") or ""),
            remote_file_ids=args.get("remoteFileIds"),
        )

    if name == "agy_sync_plan_pull":
        return plan_pull(paths, cfg, args.get("remoteMetaPath"), args.get("remoteConvIndexPath"))

    if name == "agy_sync_apply_pull":
        return apply_pull(
            paths,
            cfg,
            staging_dir=args.get("stagingDir"),
            dry_run=bool(args.get("dryRun", False)),
            auto_install_deps=bool(args.get("autoInstallDeps", True)),
        )

    if name == "agy_sync_check_dependencies":
        manifest = _load_manifest_if_given(paths, cfg, args.get("manifestPath"))
        return check_dependencies(paths, manifest=manifest)

    if name == "agy_sync_install_dependencies":
        manifest = _load_manifest_if_given(paths, cfg, args.get("manifestPath"))
        return install_dependencies(
            paths,
            manifest=manifest,
            dry_run=bool(args.get("dryRun", False)),
            allow_install_scripts=bool(args.get("allowInstallScripts", False)),
        )

    if name == "agy_sync_list_snapshots":
        return {"ok": True, "snapshots": list_snapshots(paths)}

    if name == "agy_sync_rollback":
        return rollback_snapshot(paths, str(args.get("snapshotId") or ""))

    if name == "agy_sync_reconcile":
        return reconcile_inventory(paths, cfg)

    if name == "agy_sync_toggle_item":
        item_key = str(args.get("itemKey") or "")
        excluded = bool(args.get("excluded", False))
        if item_key.startswith("project:"):
            cid = item_key[len("project:"):]
            exc = list(cfg.get("excludedProjects") or [])
            if excluded and cid not in exc:
                exc.append(cid)
            elif not excluded and cid in exc:
                exc.remove(cid)
            cfg["excludedProjects"] = sorted(set(exc))
            save_sync_config(paths, cfg)
            return {"ok": True, "itemKey": item_key, "excluded": excluded, "excludedProjects": cfg["excludedProjects"]}
        return toggle_item_exclusion(paths, cfg, item_key, excluded)

    if name == "agy_sync_resolve_item":
        item_key = str(args.get("itemKey") or "")
        kind = str(args.get("kind") or "")
        action = str(args.get("action") or "")
        if kind == "deletion":
            return resolve_remote_deletion(paths, cfg, item_key, action)
        if kind == "conflict":
            return resolve_item_conflict(paths, cfg, item_key, action)
        return {"ok": False, "error": f"Unknown resolve kind: {kind}"}

    if name == "agy_sync_panel":
        return _dispatch_panel_fresh("state", {}, paths=paths)

    if name == "agy_sync_panel_action":
        action = str(args.get("action") or "state")
        payload = args.get("payload") if isinstance(args.get("payload"), dict) else {}
        return _dispatch_panel_fresh(action, payload, paths=paths)

    return {"ok": False, "error": f"Unknown tool: {name}"}


_NO_WINDOW_KWARGS: dict[str, Any] = (
    {"creationflags": subprocess.CREATE_NO_WINDOW}
    if hasattr(subprocess, "CREATE_NO_WINDOW")
    else {}
)


def _dispatch_panel_fresh(action: str, payload: dict[str, Any], paths: SyncPaths) -> dict[str, Any]:
    bridge = SCRIPTS_DIR / "panel_bridge.py"
    if bridge.exists():
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PLUGIN_DATA"] = str(paths.plugin_data_dir)
        timeout = 120 if action == "sync_now" else 30
        try:
            res = subprocess.run(
                [sys.executable, str(bridge), action],
                input=json.dumps(payload or {}),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(PLUGIN_ROOT),
                env=env,
                timeout=timeout,
                check=False,
                **_NO_WINDOW_KWARGS,
            )
            out = (res.stdout or "").strip()
            if out:
                return json.loads(out)
        except Exception:
            pass
    return panel_dispatch(action, payload, paths=paths)


def _build_mcp_app_html() -> str:
    ui_dir = PLUGIN_ROOT / "sidecars" / "sync-panel"
    html = (ui_dir / "index.html").read_text(encoding="utf-8")
    css = (ui_dir / "styles.css").read_text(encoding="utf-8")
    js = (ui_dir / "app.js").read_text(encoding="utf-8")
    logo_path = PLUGIN_ROOT / "assets" / "logo.svg"
    logo_uri = ""
    if logo_path.exists():
        b64 = base64.b64encode(logo_path.read_bytes()).decode("ascii")
        logo_uri = f"data:image/svg+xml;base64,{b64}"

    bridge_js = r"""
(function() {
  if (window.parent === window) return;
  let seq = 1;
  const pending = new Map();
  function post(msg) { window.parent.postMessage(msg, '*'); }
  function req(method, params) {
    const id = seq++;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      post({ jsonrpc: '2.0', id, method, params });
    });
  }
  window.addEventListener('message', (ev) => {
    const m = ev.data;
    if (!m || m.jsonrpc !== '2.0') return;
    if (m.id !== undefined && !m.method && pending.has(m.id)) {
      const p = pending.get(m.id);
      pending.delete(m.id);
      if (m.error) p.reject(new Error(m.error.message || 'RPC error'));
      else p.resolve(m.result);
      return;
    }
    if (m.id !== undefined && m.method === 'ping') {
      post({ jsonrpc: '2.0', id: m.id, result: {} });
      return;
    }
    if (m.method === 'ui/notifications/host-context-changed') {
      const ctx = m.params || {};
      if (ctx.styles && ctx.styles.variables) {
        for (const [k, v] of Object.entries(ctx.styles.variables)) {
          document.documentElement.style.setProperty(k, String(v));
        }
      }
      if (window.__AGY_APPLY_THEME_HINT__) window.__AGY_APPLY_THEME_HINT__(ctx.theme);
    } else if (m.method === 'ui/notifications/tool-result') {
      const sc = m.params && m.params.structuredContent;
      if (sc) {
        window.__AGY_INITIAL_STATE__ = sc;
        if (window.__AGY_ON_TOOL_RESULT__) window.__AGY_ON_TOOL_RESULT__(sc);
      }
    }
  });
  window.__AGY_MCP_APP_CALL__ = async (action, payload) => {
    const res = await req('tools/call', {
      name: 'agy_sync_panel_action',
      arguments: { action, payload: payload || {} }
    });
    if (res && res.structuredContent) return res.structuredContent;
    const txt = res && res.content && res.content[0] && res.content[0].text;
    return txt ? JSON.parse(txt) : { ok: false, error: 'Empty response' };
  };
  req('ui/initialize', {
    appInfo: { name: 'Antigravity Sync', version: '__AGY_SYNC_VERSION__' },
    appCapabilities: {},
    protocolVersion: '2026-01-26'
  }).then((initRes) => {
    const caps = (initRes && initRes.hostCapabilities) || {};
    if (caps.message) {
      window.__AGY_MCP_APP_SEND_MESSAGE__ = (text) => req('ui/message', {
        role: 'user',
        content: [{ type: 'text', text }]
      });
    }
    const ctx = initRes && initRes.hostContext;
    if (ctx && ctx.styles && ctx.styles.variables) {
      for (const [k, v] of Object.entries(ctx.styles.variables)) {
        document.documentElement.style.setProperty(k, String(v));
      }
    }
    if (ctx && window.__AGY_APPLY_THEME_HINT__) window.__AGY_APPLY_THEME_HINT__(ctx.theme);
    post({ jsonrpc: '2.0', method: 'ui/notifications/initialized', params: {} });
  }).catch(() => {});
})();
"""
    bridge_js = bridge_js.replace("__AGY_SYNC_VERSION__", __version__)
    html = html.replace('<script src="/preload.js"></script>', f"<style>\n{css}\n</style>")
    html = html.replace('<link rel="stylesheet" href="/styles.css" />', "")
    if logo_uri:
        html = html.replace('src="/logo.svg"', f'src="{logo_uri}"')
    html = html.replace(
        '<script src="/app.js"></script>',
        f"<script>\n{bridge_js}\n</script>\n<script>\n{js}\n</script>",
    )
    return html


def _write_msg(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            _write_msg({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue

        has_id = "id" in msg and msg["id"] is not None
        req_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if not has_id:
            continue

        if method == "initialize":
            req_ver = params.get("protocolVersion") or "2024-11-05"
            _write_msg({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": req_ver,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "agy-sync", "version": __version__},
                },
            })
        elif method == "ping":
            _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "resources/list":
            _write_msg({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "resources": [
                        {
                            "uri": PANEL_URI,
                            "name": "Antigravity Sync Panel",
                            "mimeType": "text/html;profile=mcp-app",
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                },
            })
        elif method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri == PANEL_URI:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "contents": [
                            {
                                "uri": PANEL_URI,
                                "mimeType": "text/html;profile=mcp-app",
                                "text": _build_mcp_app_html(),
                            }
                        ]
                    },
                })
            else:
                _write_msg({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource: {uri}"}})
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            try:
                res = handle_tool_call(tool_name, tool_args)
                summary_text = (
                    json.dumps({"ok": True, "panel": "Antigravity Sync", "syncEnabled": res.get("config", {}).get("syncEnabled")}, ensure_ascii=False)
                    if tool_name in ("agy_sync_panel", "agy_sync_panel_action")
                    else json.dumps(res, indent=2, ensure_ascii=False)
                )
                result_payload: dict[str, Any] = {
                    "content": [{"type": "text", "text": summary_text}],
                    "isError": False,
                }
                if tool_name in ("agy_sync_panel", "agy_sync_panel_action"):
                    result_payload["structuredContent"] = res
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": result_payload,
                })
            except Exception as exc:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc), "trace": traceback.format_exc()[-500:]})}],
                        "isError": True,
                    },
                })
        else:
            _write_msg({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
