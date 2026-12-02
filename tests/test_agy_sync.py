"""Isolated unit and integration tests for agy-sync (never touches real ~/.gemini)."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync.bundle_sync import apply_pull, mark_pushed, plan_pull, prepare_push  # noqa: E402
from agy_sync.config_store import load_sync_config, save_sync_config  # noqa: E402
from agy_sync.deps_provisioner import check_dependencies, install_dependencies  # noqa: E402
from agy_sync.gdrive_api import (  # noqa: E402
    GDriveApiClient,
    clear_oauth_tokens,
    load_oauth_store,
    oauth_status,
    run_direct_gdrive_sync,
    save_oauth_client,
    save_oauth_store,
)
from agy_sync.merge_engine import (  # noqa: E402
    apply_file_with_conflict_check,
    extract_portable_config,
    merge_json_dicts,
    merge_portable_into_local_config,
)
from agy_sync.paths import SyncPaths, file_uri_to_path, is_safe_tar_member, path_to_file_uri, safe_join  # noqa: E402
from agy_sync.project_matcher import build_projects_view, compute_shared_projects, normalize_git_remote  # noqa: E402
from agy_sync.reconcile import (  # noqa: E402
    reconcile_inventory,
    resolve_remote_deletion,
    toggle_item_exclusion,
)
from agy_sync.secrets_filter import is_excluded  # noqa: E402
from agy_sync.snapshots import create_snapshot, rollback_snapshot  # noqa: E402
from panel_bridge import _trigger_sync_conversation, dispatch as panel_dispatch  # noqa: E402
from session_start_hook import evaluate_session_start  # noqa: E402


def _init_summaries_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE conversation_summaries (
            conversation_id TEXT PRIMARY KEY,
            title TEXT NOT NULL DEFAULT "",
            preview TEXT NOT NULL DEFAULT "",
            step_count INTEGER NOT NULL DEFAULT 0,
            last_modified_time TEXT NOT NULL,
            workspace_uris TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT "",
            source TEXT NOT NULL DEFAULT "",
            project_id TEXT NOT NULL DEFAULT "",
            agent_name TEXT NOT NULL DEFAULT "",
            parent_conversation_id TEXT NOT NULL DEFAULT "",
            nesting_depth INTEGER NOT NULL DEFAULT 0,
            battle_id TEXT NOT NULL DEFAULT "",
            winning_conversation_id TEXT NOT NULL DEFAULT "",
            not_fully_idle NUMERIC NOT NULL DEFAULT 0,
            killed NUMERIC NOT NULL DEFAULT 0,
            last_user_input_time TEXT NOT NULL DEFAULT "",
            last_user_input_step_index INTEGER NOT NULL DEFAULT -1,
            app_data_dir TEXT NOT NULL DEFAULT "antigravity",
            raw_summary BLOB,
            group_id TEXT NOT NULL DEFAULT ""
        )
        """
    )
    conn.execute(
        "CREATE TABLE conversation_parents (conversation_id TEXT PRIMARY KEY, parent_id TEXT NOT NULL) WITHOUT ROWID"
    )
    conn.commit()
    conn.close()


def _init_conv_db(db_path: Path, steps_count: int = 3) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE steps (idx INTEGER PRIMARY KEY, step_type INTEGER NOT NULL DEFAULT 0)")
    for i in range(steps_count):
        conn.execute("INSERT INTO steps (idx, step_type) VALUES (?, 1)", (i,))
    conn.commit()
    conn.close()


class TestAgySync(unittest.TestCase):
    def test_secrets_filter(self) -> None:
        self.assertTrue(is_excluded("agents/skills/anysearch/.env")[0])
        self.assertTrue(is_excluded("agents/skills/acme-internal/config.local.json")[0])
        self.assertTrue(is_excluded("config/plugins/gdrive/auth.json")[0])
        self.assertTrue(is_excluded("config/plugins/demo/node_modules/pkg/index.js")[0])
        self.assertTrue(is_excluded("config/plugins/demo/bin/tool.exe")[0])
        self.assertTrue(is_excluded("agents/skills/acme-internal/SKILL.md", ["agents/skills/acme-internal/**"])[0])

        self.assertFalse(is_excluded("agents/skills/anysearch/.env.example")[0])
        self.assertFalse(is_excluded("config/rules/AGENTS.md")[0])
        self.assertFalse(is_excluded("agents/skills/query-intent/scripts/token_usage.py")[0])

    def test_paths_and_project_matching(self) -> None:
        win_uri = path_to_file_uri(r"D:\Projects\笔记项目", "windows")
        self.assertEqual(win_uri, "file:///d%3A/Projects/%E7%AC%94%E8%AE%B0%E9%A1%B9%E7%9B%AE")
        self.assertEqual(file_uri_to_path(win_uri), "d:/Projects/笔记项目")

        mac_uri = path_to_file_uri("/Users/alex/code/my-app", "darwin")
        self.assertEqual(mac_uri, "file:///Users/alex/code/my-app")
        self.assertEqual(file_uri_to_path(mac_uri), "/Users/alex/code/my-app")

        self.assertEqual(
            normalize_git_remote("git@github.com:ExampleUser/MyRepo.git"),
            normalize_git_remote("https://github.com/exampleuser/myrepo.git"),
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertIsNone(safe_join(root, "../../evil.txt"))
            self.assertIsNone(safe_join(root, "/etc/passwd"))
            self.assertIsNotNone(safe_join(root, "sub/ok.txt"))
            import tarfile as _tf
            ti_bad = _tf.TarInfo(name="files/../../evil.txt")
            ti_good = _tf.TarInfo(name="files/config/rules/AGENTS.md")
            self.assertFalse(is_safe_tar_member(ti_bad))
            self.assertTrue(is_safe_tar_member(ti_good))

        shared = compute_shared_projects(
            {"git:github.com/a/shared": {}, "local:win-only": {}},
            {"mac-1": {"projects": ["git:github.com/a/shared", "local:mac-only"]}},
            "win-1",
        )
        self.assertEqual(shared, {"git:github.com/a/shared"})

    def test_merge_engine_and_conflict_copy(self) -> None:
        raw = {
            "userSettings": {
                "themeMode": "dark",
                "remoteControlHostname": "WORK-PC-01",
                "globalPermissionGrants": ["cmd:ls"],
            },
            "plugins": {
                "mempalace": {"enabled": True},
                "gdrive": {"installedFrom": {"id": "official/gdrive"}},
            },
        }
        portable = extract_portable_config(raw)
        self.assertIn("themeMode", portable["userSettings"])
        self.assertNotIn("remoteControlHostname", portable["userSettings"])
        self.assertNotIn("globalPermissionGrants", portable["userSettings"])

        local_target = {
            "userSettings": {"themeMode": "light", "remoteControlHostname": "HOME-MAC"},
            "plugins": {"mempalace": {"enabled": False}},
        }
        merged, changes = merge_portable_into_local_config(local_target, portable)
        self.assertEqual(merged["userSettings"]["themeMode"], "dark")
        self.assertEqual(merged["userSettings"]["remoteControlHostname"], "HOME-MAC")
        self.assertTrue(merged["plugins"]["mempalace"]["enabled"])
        self.assertIn("userSettings.themeMode", changes)

        m_dict, conflicts = merge_json_dicts(
            {"a": 1, "b": 2},
            {"a": 10, "b": 2, "localOnly": True},
            {"a": 20, "b": 3},
        )
        self.assertEqual(m_dict["b"], 3)
        self.assertTrue(m_dict["localOnly"])
        self.assertEqual(len(conflicts), 1)

        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "AGENTS.md"
            f.write_text("local edit", encoding="utf-8")
            os.utime(f, (1000, 1000))
            res = apply_file_with_conflict_check(f, b"remote newer edit", "oldbasehash", "mac-home", 2000.0)
            self.assertEqual(res["action"], "conflict")
            self.assertEqual(f.read_text(encoding="utf-8"), "remote newer edit")
            self.assertTrue(Path(res["conflictCopy"]).exists())

    def test_snapshot_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=td)
            rule = paths.config_dir / "rules" / "AGENTS.md"
            rule.parent.mkdir(parents=True, exist_ok=True)
            rule.write_text("original rule", encoding="utf-8")

            snap_id = create_snapshot(paths, "test", [rule])
            rule.write_text("broken rule", encoding="utf-8")
            res = rollback_snapshot(paths, snap_id)
            self.assertTrue(res["ok"])
            self.assertEqual(rule.read_text(encoding="utf-8"), "original rule")

    def test_end_to_end_cross_os_sync_and_project_filter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_home = root / "win_home"
            mac_home = root / "mac_home"
            drive_dir = root / "google_drive"

            # Shared project & company-only project on Windows
            win_shared_proj = root / "win_projects" / "shared-app"
            win_company_proj = root / "win_projects" / "company-secret"
            win_shared_proj.mkdir(parents=True)
            win_company_proj.mkdir(parents=True)

            mac_shared_proj = root / "mac_projects" / "shared-app"
            mac_shared_proj.mkdir(parents=True)

            win_paths = SyncPaths.discover(home_dir=win_home)
            mac_paths = SyncPaths.discover(home_dir=mac_home)

            # Populate Windows config, custom plugin, secret, and conversations
            (win_paths.config_dir / "rules").mkdir(parents=True)
            (win_paths.config_dir / "rules" / "AGENTS.md").write_text("shared rule", encoding="utf-8")
            (win_paths.agents_dir / "skills" / "my-skill").mkdir(parents=True)
            (win_paths.agents_dir / "skills" / "my-skill" / "SKILL.md").write_text("# skill", encoding="utf-8")
            (win_paths.agents_dir / "skills" / "my-skill" / ".env").write_text("SECRET=123", encoding="utf-8")

            custom_p = win_paths.config_dir / "plugins" / "my-custom"
            custom_p.mkdir(parents=True)
            (win_paths.config_dir / "plugins" / "gdrive").mkdir(parents=True)
            (custom_p / "plugin.json").write_text('{"name": "my-custom"}', encoding="utf-8")
            (custom_p / "package.json").write_text('{"name": "my-custom", "version": "1.0.0", "dependencies": {"zod": "^3.23.0"}}', encoding="utf-8")
            (custom_p / "mcp_config.json").write_text(
                json.dumps({"mcpServers": {"demo": {"command": r"C:\Program Files\nodejs\node.exe", "args": ["./srv.js"]}}}),
                encoding="utf-8",
            )

            win_paths.config_json_path.write_text(
                json.dumps({
                    "userSettings": {"themeMode": "dark", "remoteControlHostname": "CORP-WIN"},
                    "plugins": {"gdrive": {"installedFrom": {"id": "antigravity-plugins-official/plugin/gdrive"}}},
                }),
                encoding="utf-8",
            )

            _init_summaries_db(win_paths.conversation_summaries_db)
            _init_conv_db(win_paths.conversations_dir / "conv-shared.db", 5)
            _init_conv_db(win_paths.conversations_dir / "conv-company.db", 4)
            _init_conv_db(win_paths.conversations_dir / "conv-global.db", 2)
            (win_paths.brain_dir / "conv-shared").mkdir(parents=True)
            (win_paths.brain_dir / "conv-shared" / "notes.md").write_text("brain note", encoding="utf-8")

            conn = sqlite3.connect(str(win_paths.conversation_summaries_db))
            conn.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id) VALUES (?, ?, ?, ?, ?, ?)",
                ("conv-shared", "Shared", 5, "2026-12-02T10:00:00Z", json.dumps([path_to_file_uri(win_shared_proj, "windows")]), "p1"),
            )
            conn.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id) VALUES (?, ?, ?, ?, ?, ?)",
                ("conv-company", "Company", 4, "2026-12-02T10:00:00Z", json.dumps([path_to_file_uri(win_company_proj, "windows")]), "p2"),
            )
            conn.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id) VALUES (?, ?, ?, ?, ?, ?)",
                ("conv-global", "Global", 2, "2026-12-02T10:00:00Z", "", "outside-of-project"),
            )
            conn.commit()
            conn.close()

            win_cfg = load_sync_config(win_paths)
            win_cfg["os"] = "windows"
            win_cfg["syncEnabled"] = True
            win_cfg["transport"] = "drive-folder"
            win_cfg["driveFolderPath"] = str(drive_dir)
            win_cfg["projectBindings"] = {
                "shared-app": str(win_shared_proj),
                "company-secret": str(win_company_proj),
            }
            save_sync_config(win_paths, win_cfg)

            push_res = prepare_push(win_paths, win_cfg)
            self.assertTrue(push_res["ok"])
            self.assertEqual(push_res["conversations"]["totalIndexed"], 3)

            # Pull onto simulated macOS home
            _init_summaries_db(mac_paths.conversation_summaries_db)
            mac_paths.config_dir.mkdir(parents=True, exist_ok=True)
            mac_paths.config_json_path.write_text(
                json.dumps({"userSettings": {"themeMode": "light", "remoteControlHostname": "HOME-MAC"}}),
                encoding="utf-8",
            )
            mac_cfg = load_sync_config(mac_paths)
            mac_cfg["os"] = "darwin"
            mac_cfg["syncEnabled"] = True
            mac_cfg["transport"] = "drive-folder"
            mac_cfg["driveFolderPath"] = str(drive_dir)
            mac_cfg["projectBindings"] = {"shared-app": str(mac_shared_proj)}
            save_sync_config(mac_paths, mac_cfg)

            plan = plan_pull(mac_paths, mac_cfg)
            self.assertTrue(plan["ok"])
            self.assertIn("company-secret", plan["skippedRemoteOnlyProjects"])
            self.assertEqual(len(plan["conversationsToDownload"]), 2)  # conv-shared + conv-global

            pull_res = apply_pull(mac_paths, mac_cfg, dry_run=False, auto_install_deps=False)
            self.assertTrue(pull_res["ok"])
            self.assertEqual((mac_paths.config_dir / "rules" / "AGENTS.md").read_text(encoding="utf-8"), "shared rule")
            self.assertFalse((mac_paths.agents_dir / "skills" / "my-skill" / ".env").exists())
            self.assertTrue((mac_paths.conversations_dir / "conv-shared.db").exists())
            self.assertTrue((mac_paths.conversations_dir / "conv-global.db").exists())
            self.assertFalse((mac_paths.conversations_dir / "conv-company.db").exists())
            self.assertTrue((mac_paths.brain_dir / "conv-shared" / "notes.md").exists())

            # Check machine-local hostname preserved and workspace_uris rewritten
            mac_cfg_json = json.loads(mac_paths.config_json_path.read_text(encoding="utf-8"))
            self.assertEqual(mac_cfg_json["userSettings"]["themeMode"], "dark")
            self.assertEqual(mac_cfg_json["userSettings"]["remoteControlHostname"], "HOME-MAC")

            mconn = sqlite3.connect(str(mac_paths.conversation_summaries_db))
            ws_row = mconn.execute("SELECT workspace_uris FROM conversation_summaries WHERE conversation_id='conv-shared'").fetchone()
            mconn.close()
            self.assertIn(mac_shared_proj.name, ws_row[0])

            # Check dependency audit detects missing node_modules, missing gdrive Marketplace plugin, and foreign path
            dep_audit = pull_res["dependencies"]
            self.assertFalse(dep_audit["ok"])
            self.assertTrue(any(m["dir"] == "gdrive" for m in dep_audit["missingMarketplacePlugins"]))
            self.assertTrue(any(p["name"] == "my-custom" and p["type"] == "npm" for p in dep_audit["missingPackageDeps"]))

            dep_dry = install_dependencies(mac_paths, dry_run=True)
            self.assertTrue(any(a["target"] == "my-custom" and a["status"] == "would_run" for a in dep_dry["actions"]))

    def test_mcp_server_and_hook_subprocesses(self) -> None:
        # Test hook disabled -> {}
        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=td)
            self.assertEqual(evaluate_session_start(paths), {})
            cfg = load_sync_config(paths)
            cfg["syncEnabled"] = True
            save_sync_config(paths, cfg)
            hook_out = evaluate_session_start(paths)
            self.assertIn("injectSteps", hook_out)

        # Test real MCP server process via node scripts/run-python.mjs scripts/mcp_server.py
        reqs = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "agy_sync_status", "arguments": {}}}),
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "resources/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": "ui://agy-sync/panel.html"}}),
        ]) + "\n"
        proc = subprocess.run(
            ["node", str(REPO_ROOT / "scripts" / "run-python.mjs"), str(REPO_ROOT / "scripts" / "mcp_server.py")],
            input=reqs,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "agy-sync")
        self.assertEqual(len(lines[1]["result"]["tools"]), 16)
        self.assertFalse(lines[2]["result"]["isError"])
        self.assertEqual(lines[3]["result"]["resources"][0]["uri"], "ui://agy-sync/panel.html")
        panel_html = lines[4]["result"]["contents"][0]["text"]
        self.assertIn("--sync-primary", panel_html)
        self.assertIn("__AGY_MCP_APP_CALL__", panel_html)

    def test_reconciliation_item_toggle_and_tombstone_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_home = root / "win_home"
            mac_home = root / "mac_home"
            drive_dir = root / "drive"

            win_paths = SyncPaths.discover(home_dir=win_home)
            mac_paths = SyncPaths.discover(home_dir=mac_home)

            # PC A (Windows) has skill-a and skill-shared
            for sname, content in [("skill-a", "A v1"), ("skill-shared", "shared win")]:
                p = win_paths.agents_dir / "skills" / sname
                p.mkdir(parents=True, exist_ok=True)
                (p / "SKILL.md").write_text(content, encoding="utf-8")

            # PC B (macOS) has skill-b and skill-shared (different content)
            for sname, content in [("skill-b", "B mac"), ("skill-shared", "shared mac")]:
                p = mac_paths.agents_dir / "skills" / sname
                p.mkdir(parents=True, exist_ok=True)
                (p / "SKILL.md").write_text(content, encoding="utf-8")

            win_cfg = load_sync_config(win_paths)
            win_cfg.update({"os": "windows", "syncEnabled": True, "transport": "drive-folder", "driveFolderPath": str(drive_dir)})
            save_sync_config(win_paths, win_cfg)
            prepare_push(win_paths, win_cfg)

            mac_cfg = load_sync_config(mac_paths)
            mac_cfg.update({"os": "darwin", "syncEnabled": True, "transport": "drive-folder", "driveFolderPath": str(drive_dir)})
            save_sync_config(mac_paths, mac_cfg)

            # Reconcile BEFORE pull: skill-b=local_only, skill-a=remote_only, skill-shared=conflict
            rec = reconcile_inventory(mac_paths, mac_cfg)
            by_key = {x["itemKey"]: x["status"] for x in rec["items"]}
            self.assertEqual(by_key["agents-skill:skill-b"], "local_only")
            self.assertEqual(by_key["agents-skill:skill-a"], "remote_only")
            self.assertEqual(by_key["agents-skill:skill-shared"], "conflict")

            # Toggle skill-b excluded -> stays local only and not pushed
            toggle_item_exclusion(mac_paths, mac_cfg, "agents-skill:skill-b", True)
            apply_pull(mac_paths, mac_cfg, dry_run=False, auto_install_deps=False)
            self.assertTrue((mac_paths.agents_dir / "skills" / "skill-a" / "SKILL.md").exists())
            self.assertTrue((mac_paths.agents_dir / "skills" / "skill-b" / "SKILL.md").exists())

            # Now PC A deletes skill-a and pushes -> creates tombstone
            import shutil as _shutil
            _shutil.rmtree(win_paths.agents_dir / "skills" / "skill-a")
            prepare_push(win_paths, load_sync_config(win_paths))

            # PC B pulls -> MUST NOT auto-delete skill-a, should surface in pendingDeletions
            pull2 = apply_pull(mac_paths, load_sync_config(mac_paths), dry_run=False, auto_install_deps=False)
            self.assertTrue((mac_paths.agents_dir / "skills" / "skill-a" / "SKILL.md").exists())
            pending_keys = [x["itemKey"] for x in pull2["reconciliation"]["pendingDeletions"]]
            self.assertIn("agents-skill:skill-a", pending_keys)

            # Confirm deletion -> creates snapshot and removes skill-a; rollback restores it
            del_res = resolve_remote_deletion(mac_paths, load_sync_config(mac_paths), "agents-skill:skill-a", "delete")
            self.assertTrue(del_res["ok"])
            self.assertFalse((mac_paths.agents_dir / "skills" / "skill-a" / "SKILL.md").exists())
            rb = rollback_snapshot(mac_paths, del_res["snapshotId"])
            self.assertTrue(rb["ok"])
            self.assertTrue((mac_paths.agents_dir / "skills" / "skill-a" / "SKILL.md").exists())

            # Panel bridge smoke
            st = panel_dispatch("state", {}, paths=mac_paths)
            self.assertTrue(st["ok"])
            self.assertIn("reconciliation", st)
            self.assertIn("projectsView", st)

    def test_projects_view_subrepos_and_remote_git_projects(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_home = root / "win_home"
            parent_dir = root / "personal_root"
            sub_repo = parent_dir / "demo-web-app"
            sub_repo.mkdir(parents=True)
            subprocess.run(["git", "-C", str(sub_repo), "init"], capture_output=True, check=True)
            subprocess.run(
                ["git", "-C", str(sub_repo), "remote", "add", "origin", "https://github.com/example-user/demo-web-app.git"],
                capture_output=True,
                check=True,
            )

            win_paths = SyncPaths.discover(home_dir=win_home)
            _init_summaries_db(win_paths.conversation_summaries_db)
            conn = sqlite3.connect(str(win_paths.conversation_summaries_db))
            conn.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id) VALUES (?, ?, ?, ?, ?, ?)",
                ("c1", "T1", 1, "2026-12-02T10:00:00Z", json.dumps([path_to_file_uri(parent_dir, "windows")]), "p1"),
            )
            conn.commit()
            conn.close()

            cfg = load_sync_config(win_paths)
            cfg["deviceId"] = "win-pc"
            remote_meta = {
                "devices": {
                    "mac-home": {
                        "deviceId": "mac-home",
                        "deviceName": "MacBook-Pro",
                        "projects": ["git:github.com/example-user/demo-web-app", "git:github.com/example-user/mac-only-repo"],
                        "projectDetails": {
                            "git:github.com/example-user/demo-web-app": {
                                "gitRemote": "git@github.com:example-user/demo-web-app.git",
                                "repoName": "example-user/demo-web-app",
                            },
                            "git:github.com/example-user/mac-only-repo": {
                                "gitRemote": "https://github.com/example-user/mac-only-repo.git",
                                "repoName": "example-user/mac-only-repo",
                            },
                        },
                    }
                }
            }
            pv = build_projects_view(win_paths, cfg, remote_meta=remote_meta)
            by_cid = {g["canonicalId"]: g for g in pv["gitProjects"]}
            self.assertIn("git:github.com/example-user/demo-web-app", by_cid)
            self.assertEqual(by_cid["git:github.com/example-user/demo-web-app"]["syncStatus"], "shared")
            self.assertIn("git:github.com/example-user/mac-only-repo", by_cid)
            self.assertEqual(by_cid["git:github.com/example-user/mac-only-repo"]["syncStatus"], "remote_only")
            self.assertEqual(by_cid["git:github.com/example-user/mac-only-repo"]["gitRemote"], "https://github.com/example-user/mac-only-repo.git")

            # Exclude demo-web-app via panel_dispatch("toggle_project")
            toggled = panel_dispatch(
                "toggle_project",
                {"canonicalProjectId": "git:github.com/example-user/demo-web-app", "excluded": True},
                paths=win_paths,
            )
            t_map = {g["canonicalId"]: g for g in toggled["projectsView"]["gitProjects"]}
            self.assertTrue(t_map["git:github.com/example-user/demo-web-app"]["excluded"])
            self.assertEqual(toggled["projectsView"]["counts"]["excludedCount"], 1)

            # Verify prepare_push omits excluded project from sync-meta.json and conversations-index.json
            _init_conv_db(win_paths.conversations_dir / "c1.db", 2)
            drive_dir = root / "drive_out"
            cfg2 = load_sync_config(win_paths)
            cfg2.update({"transport": "drive-folder", "driveFolderPath": str(drive_dir)})
            save_sync_config(win_paths, cfg2)
            prepare_push(win_paths, cfg2)
            pushed_meta = json.loads((drive_dir / "AntigravitySync" / "sync-meta.json").read_text(encoding="utf-8"))
            dev_key = pushed_meta["latestDeviceId"]
            self.assertNotIn("git:github.com/example-user/demo-web-app", pushed_meta["devices"][dev_key]["projects"])

    def test_sync_now_never_creates_conversation_in_gdrive_cli(self) -> None:
        import panel_bridge

        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=Path(td) / "home")
            cfg = load_sync_config(paths)
            cfg["transport"] = "gdrive-cli"
            save_sync_config(paths, cfg)
            res = panel_bridge.dispatch("sync_now", {}, paths=paths)
            self.assertTrue(res["ok"])
            self.assertTrue(res["requiresBackgroundMode"])
            self.assertEqual(res["mode"], "gdrive-cli")
            self.assertFalse(res.get("triggered", False))

    def test_oauth_store_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=td)
            self.assertFalse(oauth_status(paths)["configured"])
            save_oauth_client(paths, "123456789012345-abcdef.apps.googleusercontent.com", "GOCSPX-supersecret")
            st = oauth_status(paths)
            self.assertTrue(st["configured"])
            self.assertFalse(st["authorized"])
            self.assertNotIn("GOCSPX-supersecret", json.dumps(st))
            store = load_oauth_store(paths)
            store["refreshToken"] = "1//refresh"
            store["email"] = "user@example.com"
            save_oauth_store(paths, store)
            st2 = oauth_status(paths)
            self.assertTrue(st2["authorized"])
            self.assertEqual(st2["email"], "user@example.com")
            self.assertNotIn("1//refresh", json.dumps(st2))
            clear_oauth_tokens(paths)
            self.assertFalse(oauth_status(paths)["authorized"])

    def test_direct_gdrive_api_sync_end_to_end(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        import threading
        import urllib.parse

        files_db: dict[str, dict[str, Any]] = {}
        seq = {"n": 1}

        class MockDriveHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                if self.path == "/token":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"access_token":"tok-fresh","expires_in":3600}')
                    return
                if self.path.startswith("/drive/v3/files"):
                    meta = json.loads(raw.decode("utf-8"))
                    fid = f"id-{seq['n']}"
                    seq["n"] += 1
                    files_db[fid] = {
                        "id": fid,
                        "name": meta["name"],
                        "mimeType": meta.get("mimeType", "application/octet-stream"),
                        "parents": meta.get("parents", []),
                        "content": b"",
                    }
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"id": fid}).encode("utf-8"))
                    return
                if self.path.startswith("/upload/drive/v3/files"):
                    ctype = self.headers.get("Content-Type", "")
                    boundary = ctype.split("boundary=")[1].encode("ascii")
                    parts = raw.split(b"--" + boundary)
                    meta_part = parts[1].split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                    data_part = parts[2].split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                    meta = json.loads(meta_part.decode("utf-8"))
                    fid = f"id-{seq['n']}"
                    seq["n"] += 1
                    files_db[fid] = {
                        "id": fid,
                        "name": meta["name"],
                        "mimeType": "application/octet-stream",
                        "parents": meta.get("parents", []),
                        "content": data_part,
                    }
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"id": fid}).encode("utf-8"))
                    return
                self.send_response(404)
                self.end_headers()

            def do_PATCH(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                fid = self.path.split("/upload/drive/v3/files/")[1].split("?")[0]
                files_db[fid]["content"] = raw
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"id": fid}).encode("utf-8"))

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path.startswith("/drive/v3/files/"):
                    fid = parsed.path.split("/drive/v3/files/")[1]
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(files_db[fid]["content"])
                    return
                if parsed.path == "/drive/v3/files":
                    qs = urllib.parse.parse_qs(parsed.query)
                    q = (qs.get("q") or [""])[0]
                    matched = []
                    for f in files_db.values():
                        if "in parents" in q:
                            pid = q.split("'")[1]
                            if pid not in f.get("parents", []):
                                continue
                        if "name = '" in q:
                            nm = q.split("name = '")[1].split("'")[0]
                            if f["name"] != nm:
                                continue
                        matched.append({"id": f["id"], "name": f["name"], "mimeType": f["mimeType"]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"files": matched}).encode("utf-8"))
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args: object) -> None:
                pass

        srv = HTTPServer(("127.0.0.1", 0), MockDriveHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                win_paths = SyncPaths.discover(home_dir=root / "win")
                mac_paths = SyncPaths.discover(home_dir=root / "mac")

                for p in (win_paths, mac_paths):
                    save_oauth_client(p, "cid-1", "csec-1")
                    st = load_oauth_store(p)
                    st["refreshToken"] = "ref-1"
                    save_oauth_store(p, st)

                (win_paths.config_dir / "rules").mkdir(parents=True)
                (win_paths.config_dir / "rules" / "AGENTS.md").write_text("direct sync rule", encoding="utf-8")

                win_cfg = load_sync_config(win_paths)
                win_cfg.update({"os": "windows", "syncEnabled": True, "transport": "gdrive-api"})
                save_sync_config(win_paths, win_cfg)
                win_client = GDriveApiClient(win_paths, api_base=base, upload_base=base, token_url=f"{base}/token")
                res1 = run_direct_gdrive_sync(win_paths, win_cfg, client=win_client)
                self.assertTrue(res1["ok"])
                self.assertGreaterEqual(res1["push"]["uploadedCount"], 2)

                mac_cfg = load_sync_config(mac_paths)
                mac_cfg.update({"os": "darwin", "syncEnabled": True, "transport": "gdrive-api"})
                save_sync_config(mac_paths, mac_cfg)
                mac_client = GDriveApiClient(mac_paths, api_base=base, upload_base=base, token_url=f"{base}/token")
                res2 = run_direct_gdrive_sync(mac_paths, mac_cfg, client=mac_client)
                self.assertTrue(res2["ok"])
                self.assertEqual((mac_paths.config_dir / "rules" / "AGENTS.md").read_text(encoding="utf-8"), "direct sync rule")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_progress_tracking_and_single_flight_lock(self) -> None:
        from agy_sync.progress import clear_progress, read_progress, update_progress
        import panel_bridge

        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=Path(td) / "home")
            p0 = read_progress(paths)
            self.assertFalse(p0["running"])
            self.assertEqual(p0["stage"], "idle")

            p1 = update_progress(
                paths,
                running=True,
                transport="gdrive-api",
                stage="pull_download",
                percent=35,
                detail="Downloading bundles...",
                started_at="2026-12-02T00:00:00Z",
            )
            self.assertTrue(p1["running"])
            self.assertEqual(p1["percent"], 35)

            # Single-flight lock: sync_now while running must return alreadyRunning=True
            res_lock = panel_bridge.dispatch("sync_now", {}, paths=paths)
            self.assertTrue(res_lock["ok"])
            self.assertTrue(res_lock["alreadyRunning"])
            self.assertEqual(res_lock["progress"]["stage"], "pull_download")

            # sync_progress & clear_progress actions
            res_prog = panel_bridge.dispatch("sync_progress", {}, paths=paths)
            self.assertTrue(res_prog["progress"]["running"])

            # Stale lock auto-expiry when updatedAt is old
            update_progress(
                paths,
                running=True,
                stage="connect_remote",
                percent=10,
                started_at="2020-01-01T00:00:00Z",
            )
            # Force updatedAt into the past
            prog_file = paths.plugin_data_dir / "sync-progress.json"
            data = json.loads(prog_file.read_text(encoding="utf-8"))
            data["updatedAt"] = "2020-01-01T00:00:00Z"
            prog_file.write_text(json.dumps(data), encoding="utf-8")

            expired = read_progress(paths, stale_seconds=60)
            self.assertFalse(expired["running"])
            self.assertEqual(expired["stage"], "error")

            cleared = clear_progress(paths)
            self.assertFalse(cleared["running"])
            self.assertEqual(cleared["stage"], "idle")


    def test_zero_dependency_packages_not_flagged_missing(self) -> None:
        from agy_sync.deps_provisioner import check_dependencies

        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=Path(td) / "home")

            # 1. Zero-dep npm plugin (no dependencies key) & zero-dep skill (empty dependencies: {})
            p_zero = paths.config_dir / "plugins" / "zero-plugin"
            p_zero.mkdir(parents=True)
            (p_zero / "package.json").write_text('{"name": "zero-plugin", "version": "1.0.0"}', encoding="utf-8")

            s_zero = paths.agents_dir / "skills" / "zero-skill"
            s_zero.mkdir(parents=True)
            (s_zero / "package.json").write_text('{"name": "zero-skill", "dependencies": {}}', encoding="utf-8")

            # 2. Comment-only requirements.txt and zero-dep pyproject.toml
            s_py_zero = paths.agents_dir / "skills" / "py-zero"
            s_py_zero.mkdir(parents=True)
            (s_py_zero / "requirements.txt").write_text("# pure stdlib\n\n", encoding="utf-8")
            (s_py_zero / "pyproject.toml").write_text('[project]\nname = "py-zero"\ndependencies = []\n', encoding="utf-8")

            # 3. Genuine npm dependency plugin (without node_modules -> flagged, with node_modules -> ok)
            p_real = paths.config_dir / "plugins" / "real-plugin"
            p_real.mkdir(parents=True)
            (p_real / "package.json").write_text(
                '{"name": "real-plugin", "dependencies": {"lodash": "^4.17.21"}}',
                encoding="utf-8",
            )

            audit1 = check_dependencies(paths)
            flagged = {(d["name"], d["type"]) for d in audit1["missingPackageDeps"]}
            self.assertEqual(flagged, {("real-plugin", "npm")})

            # Legacy manifest (only hasPackageJson=True, no hasNpmDeps) must still skip zero-dep local package.json
            legacy_manifest = {
                "marketplacePlugins": [],
                "packages": [
                    {"kind": "custom-plugin", "name": "zero-plugin", "hasPackageJson": True},
                    {"kind": "custom-plugin", "name": "real-plugin", "hasPackageJson": True},
                ],
                "globalMcps": {},
            }
            audit_legacy = check_dependencies(paths, manifest=legacy_manifest)
            self.assertEqual(
                [(d["name"], d["type"]) for d in audit_legacy["missingPackageDeps"]],
                [("real-plugin", "npm")],
            )

            # Create node_modules for real-plugin -> no missing package deps
            (p_real / "node_modules").mkdir()
            audit2 = check_dependencies(paths)
            self.assertEqual(audit2["missingPackageDeps"], [])


    def test_three_machine_sync_remote_delete_and_device_removal(self) -> None:
        import tarfile
        from agy_sync.progress import read_progress, update_progress
        from agy_sync.reconcile import (
            list_connected_devices,
            queue_remote_device_removal,
            queue_remote_item_delete,
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            drive_dir = root / "drive"
            paths_a = SyncPaths.discover(home_dir=root / "home_a")
            paths_b = SyncPaths.discover(home_dir=root / "home_b")
            paths_c = SyncPaths.discover(home_dir=root / "home_c")

            for p, name in [(paths_a, "pc-a"), (paths_b, "pc-b"), (paths_c, "pc-c")]:
                cfg = load_sync_config(p)
                cfg.update({"deviceId": name, "deviceName": name, "syncEnabled": True, "transport": "drive-folder", "driveFolderPath": str(drive_dir)})
                save_sync_config(p, cfg)

            # Device A creates skill-shared and pushes
            skill_a = paths_a.agents_dir / "skills" / "skill-shared"
            skill_a.mkdir(parents=True)
            (skill_a / "SKILL.md").write_text("# shared v1", encoding="utf-8")
            prepare_push(paths_a, load_sync_config(paths_a))

            # Device B pulls, then excludes skill-shared locally and pushes -> must NOT erase skill-shared from cloud bundle!
            apply_pull(paths_b, load_sync_config(paths_b), dry_run=False, auto_install_deps=False)
            toggle_item_exclusion(paths_b, load_sync_config(paths_b), "agents-skill:skill-shared", True)
            prepare_push(paths_b, load_sync_config(paths_b))

            bundle_path = drive_dir / "AntigravitySync" / "config-bundle.tar.gz"
            with tarfile.open(bundle_path, "r:gz") as tar:
                self.assertIn("files/agents/skills/skill-shared/SKILL.md", tar.getnames())

            # Device C pulls -> receives skill-shared
            apply_pull(paths_c, load_sync_config(paths_c), dry_run=False, auto_install_deps=False)
            self.assertTrue((paths_c.agents_dir / "skills" / "skill-shared" / "SKILL.md").exists())

            # Device A queues remote delete (keep local=True, delete_local=False) and pushes
            res_del = queue_remote_item_delete(paths_a, load_sync_config(paths_a), "agents-skill:skill-shared", delete_local=False)
            self.assertTrue(res_del["ok"])
            self.assertTrue((paths_a.agents_dir / "skills" / "skill-shared" / "SKILL.md").exists())
            prepare_push(paths_a, load_sync_config(paths_a))

            # Device C pulls -> sees pendingDeletions, local file preserved
            pull_c2 = apply_pull(paths_c, load_sync_config(paths_c), dry_run=False, auto_install_deps=False)
            self.assertTrue(any(x["itemKey"] == "agents-skill:skill-shared" for x in pull_c2["reconciliation"]["pendingDeletions"]))
            self.assertTrue((paths_c.agents_dir / "skills" / "skill-shared" / "SKILL.md").exists())

            # Anti-resurrection: Device C pushes without dismissing tombstone -> must NOT resurrect skill-shared in cloud
            prepare_push(paths_c, load_sync_config(paths_c))
            meta_after_c = json.loads((drive_dir / "AntigravitySync" / "sync-meta.json").read_text(encoding="utf-8"))
            self.assertNotIn("agents-skill:skill-shared", meta_after_c["itemsManifest"])
            self.assertIn("agents-skill:skill-shared", meta_after_c["tombstones"])

            # Device A queues remote delete with delete_local=True on a rule -> snapshot + local removal
            (paths_a.config_dir / "rules").mkdir(parents=True, exist_ok=True)
            rule_f = paths_a.config_dir / "rules" / "temp.md"
            rule_f.write_text("temp rule", encoding="utf-8")
            res_del2 = queue_remote_item_delete(paths_a, load_sync_config(paths_a), "rule:temp.md", delete_local=True)
            self.assertTrue(res_del2["ok"])
            self.assertTrue(bool(res_del2["snapshotId"]))
            self.assertFalse(rule_f.exists())

            # Device A removes Device B from cloud devices
            devs_before = [d["deviceId"] for d in list_connected_devices(paths_a, load_sync_config(paths_a))]
            self.assertIn("pc-b", devs_before)
            queue_remote_device_removal(paths_a, load_sync_config(paths_a), "pc-b")
            prepare_push(paths_a, load_sync_config(paths_a))
            meta_final = json.loads((drive_dir / "AntigravitySync" / "sync-meta.json").read_text(encoding="utf-8"))
            self.assertNotIn("pc-b", meta_final["devices"])

            # Progress completion & alive PID protection
            update_progress(paths_a, running=True, stage="upload_push", percent=80, error="old err", pid=os.getpid())
            prog_file = paths_a.plugin_data_dir / "sync-progress.json"
            pdata = json.loads(prog_file.read_text(encoding="utf-8"))
            pdata["updatedAt"] = "2020-01-01T00:00:00Z"
            prog_file.write_text(json.dumps(pdata), encoding="utf-8")
            alive_prog = read_progress(paths_a, stale_seconds=1)
            self.assertTrue(alive_prog["running"])
            mark_pushed(paths_a, load_sync_config(paths_a))
            done_prog = read_progress(paths_a)
            self.assertFalse(done_prog["running"])
            self.assertEqual(done_prog["stage"], "done")
            self.assertEqual(done_prog["percent"], 100)
            self.assertIsNone(done_prog["error"])


if __name__ == "__main__":
    unittest.main()
