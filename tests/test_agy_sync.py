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
        self.assertTrue(is_excluded("mempalace/hook_state/antigravity_save_count_9ac6690c")[0])
        self.assertTrue(is_excluded("mempalace/hook_state/agy_sidecar_overview_cache.json")[0])
        self.assertTrue(is_excluded("mempalace/temp.lock")[0])

        self.assertFalse(is_excluded("agents/skills/anysearch/.env.example")[0])
        self.assertFalse(is_excluded("config/rules/AGENTS.md")[0])
        self.assertFalse(is_excluded("agents/skills/query-intent/scripts/token_usage.py")[0])
        self.assertFalse(is_excluded("mempalace/convos/sessions/demo.md")[0])
        self.assertFalse(is_excluded("mempalace/known_entities.json")[0])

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
            win_cfg["selectedGlobalConversations"] = ["conv-global"]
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
            encoding="utf-8",
            errors="replace",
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

    def test_progress_tracking_and_single_flight_lock(self) -> None:
        from agy_sync.progress import _pid_is_alive, clear_progress, read_progress, update_progress
        import panel_bridge

        self.assertTrue(_pid_is_alive(os.getpid()))
        self.assertFalse(_pid_is_alive(99999999))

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


    def test_secrets_and_env_sync_encrypted_and_plain(self) -> None:
        from agy_sync.secrets_sync import (
            SECRETS_BUNDLE_FILENAME,
            apply_secrets_bundle,
            build_secrets_bundle,
            build_secrets_view,
            save_secrets_passphrase,
            toggle_secret_env,
            toggle_secret_file,
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_paths = SyncPaths.discover(home_dir=root / "win_home")
            mac_paths = SyncPaths.discover(home_dir=root / "mac_home")

            # Populate .env, config.local.json, and plugin_data/agy-powertools/ai-providers.json on Windows
            env_file = win_paths.agents_dir / "skills" / "anysearch-skill-3.1.1" / ".env"
            env_file.parent.mkdir(parents=True)
            env_file.write_text("ANYSEARCH_API_KEY=sk-any-secret-999\n", encoding="utf-8")

            loc_json = win_paths.agents_dir / "skills" / "cyberdata" / "config.local.json"
            loc_json.parent.mkdir(parents=True)
            loc_json.write_text('{"username":"alice","password":"pw-secret"}\n', encoding="utf-8")

            prov_json = win_paths.antigravity_dir / "plugin_data" / "agy-powertools" / "ai-providers.json"
            prov_json.parent.mkdir(parents=True)
            prov_json.write_text('{"providers":{"ark":{"apiKey":"ark-123"}}}\n', encoding="utf-8")

            win_cfg = load_sync_config(win_paths)
            self.assertFalse(win_cfg["modules"]["secrets"])

            # 1. Default OFF: must NOT include secrets-bundle.json even if files exist
            bundle_path = root / SECRETS_BUNDLE_FILENAME
            res_off = build_secrets_bundle(
                win_paths, win_cfg, bundle_path, env_override={"ARK_API_KEY": "ark-env-secret"}
            )
            self.assertFalse(res_off["included"])
            self.assertFalse(bundle_path.exists())

            # 2. View discovery lists candidates without exposing secret values
            view = build_secrets_view(win_paths, win_cfg, env_override={"ARK_API_KEY": "ark-env-secret"})
            view_str = json.dumps(view, ensure_ascii=False)
            self.assertNotIn("sk-any-secret-999", view_str)
            self.assertNotIn("ark-env-secret", view_str)
            self.assertTrue(any(f["fileId"] == "agents/skills/anysearch-skill-3.1.1/.env" for f in view["skillFiles"]))
            self.assertTrue(any(f["fileId"] == "plugin_data/agy-powertools/ai-providers.json" for f in view["pluginFiles"]))
            self.assertTrue(any(e["name"] == "ARK_API_KEY" for e in view["envVars"]))

            # 3. Opt-in plain sync: enable module and allow specific files + env var
            win_cfg["modules"]["secrets"] = True
            save_sync_config(win_paths, win_cfg)
            toggle_secret_file(win_paths, win_cfg, "agents/skills/anysearch-skill-3.1.1/.env", True)
            toggle_secret_file(win_paths, win_cfg, "plugin_data/agy-powertools/ai-providers.json", True)
            toggle_secret_env(win_paths, win_cfg, "ARK_API_KEY", True)

            res_plain = build_secrets_bundle(
                win_paths, load_sync_config(win_paths), bundle_path, env_override={"ARK_API_KEY": "ark-env-secret"}
            )
            self.assertTrue(res_plain["included"])
            self.assertFalse(res_plain["encrypted"])

            mac_cfg = load_sync_config(mac_paths)
            mac_cfg["modules"]["secrets"] = True
            save_sync_config(mac_paths, mac_cfg)
            app_plain = apply_secrets_bundle(
                mac_paths,
                load_sync_config(mac_paths),
                bundle_path,
                os_name_override="darwin",
                use_registry=False,
            )
            self.assertTrue(app_plain["ok"])
            self.assertEqual(
                (mac_paths.agents_dir / "skills" / "anysearch-skill-3.1.1" / ".env").read_text(encoding="utf-8"),
                "ANYSEARCH_API_KEY=sk-any-secret-999\n",
            )
            self.assertEqual(
                (mac_paths.antigravity_dir / "plugin_data" / "agy-powertools" / "ai-providers.json").read_text(encoding="utf-8"),
                '{"providers":{"ark":{"apiKey":"ark-123"}}}\n',
            )
            zshrc_txt = (mac_paths.home_dir / ".zshrc").read_text(encoding="utf-8")
            self.assertIn("export ARK_API_KEY='ark-env-secret'", zshrc_txt)

            # 4. Encrypted sync with passphrase
            save_secrets_passphrase(win_paths, "my-strong-pass")
            enc_bundle = root / "enc-secrets-bundle.json"
            res_enc = build_secrets_bundle(
                win_paths, load_sync_config(win_paths), enc_bundle, env_override={"ARK_API_KEY": "ark-env-secret"}
            )
            self.assertTrue(res_enc["encrypted"])
            raw_enc_txt = enc_bundle.read_text(encoding="utf-8")
            self.assertNotIn("sk-any-secret-999", raw_enc_txt)
            self.assertNotIn("ark-env-secret", raw_enc_txt)

            # Missing or wrong passphrase must report needsPassphrase=True
            res_no_pw = apply_secrets_bundle(
                mac_paths, load_sync_config(mac_paths), enc_bundle, os_name_override="darwin", use_registry=False
            )
            self.assertFalse(res_no_pw["ok"])
            self.assertTrue(res_no_pw["needsPassphrase"])

            save_secrets_passphrase(mac_paths, "wrong-pass")
            res_bad_pw = apply_secrets_bundle(
                mac_paths, load_sync_config(mac_paths), enc_bundle, os_name_override="darwin", use_registry=False
            )
            self.assertFalse(res_bad_pw["ok"])
            self.assertTrue(res_bad_pw["needsPassphrase"])

            # Right passphrase decrypts and succeeds
            save_secrets_passphrase(mac_paths, "my-strong-pass")
            res_ok_pw = apply_secrets_bundle(
                mac_paths, load_sync_config(mac_paths), enc_bundle, os_name_override="darwin", use_registry=False
            )
            self.assertTrue(res_ok_pw["ok"])
            self.assertTrue(res_ok_pw["encrypted"])
            os.environ.pop("ARK_API_KEY", None)


    def test_git_repo_transport_two_machines_end_to_end(self) -> None:
        from agy_sync.git_transport import run_git_repo_sync
        from agy_sync.reconcile import list_connected_devices
        from agy_sync.secrets_sync import build_secrets_view

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare_repo = root / "remote.git"
            bare_repo.mkdir()
            init_res = subprocess.run(["git", "init", "--bare", str(bare_repo)], capture_output=True, text=True, check=False)
            self.assertEqual(init_res.returncode, 0, msg=init_res.stderr)

            win_paths = SyncPaths.discover(home_dir=root / "win_home")
            mac_paths = SyncPaths.discover(home_dir=root / "mac_home")

            (win_paths.config_dir / "rules").mkdir(parents=True)
            (win_paths.config_dir / "rules" / "git-sync.md").write_text("git sync rule v1", encoding="utf-8")
            (win_paths.agents_dir / "skills" / "demo-skill").mkdir(parents=True)
            (win_paths.agents_dir / "skills" / "demo-skill" / "SKILL.md").write_text("# demo skill", encoding="utf-8")

            # Verify ~/.qbi/config.yaml discovery & YAML key extraction
            qbi_cfg = win_paths.home_dir / ".qbi" / "config.yaml"
            qbi_cfg.parent.mkdir(parents=True)
            qbi_cfg.write_text("server_domain: https://bi.example.com\napi_key: secret-123\n", encoding="utf-8")

            win_cfg = load_sync_config(win_paths)
            win_cfg.update({
                "deviceId": "pc-win",
                "deviceName": "CQ-WIN",
                "os": "windows",
                "syncEnabled": True,
                "transport": "git-repo",
                "gitRepoUrl": str(bare_repo),
                "gitBranch": "main",
            })
            save_sync_config(win_paths, win_cfg)

            sv = build_secrets_view(win_paths, win_cfg)
            qbi_item = [x for x in sv["pluginFiles"] if x["fileId"] == "home/.qbi/config.yaml"]
            self.assertEqual(len(qbi_item), 1)
            self.assertIn("api_key", qbi_item[0]["keyNames"])

            res1 = run_git_repo_sync(win_paths, win_cfg)
            self.assertTrue(res1["ok"])
            self.assertTrue(res1["push"]["pushed"])

            mac_cfg = load_sync_config(mac_paths)
            mac_cfg.update({
                "deviceId": "pc-mac",
                "deviceName": "HOME-MAC",
                "os": "darwin",
                "syncEnabled": True,
                "transport": "git-repo",
                "gitRepoUrl": str(bare_repo),
                "gitBranch": "main",
            })
            save_sync_config(mac_paths, mac_cfg)

            res2 = run_git_repo_sync(mac_paths, mac_cfg)
            self.assertTrue(res2["ok"])
            self.assertEqual((mac_paths.config_dir / "rules" / "git-sync.md").read_text(encoding="utf-8"), "git sync rule v1")
            self.assertEqual((mac_paths.agents_dir / "skills" / "demo-skill" / "SKILL.md").read_text(encoding="utf-8"), "# demo skill")

            devs_on_mac = {d["deviceId"] for d in list_connected_devices(mac_paths, load_sync_config(mac_paths))}
            self.assertEqual(devs_on_mac, {"pc-win", "pc-mac"})

            # Mac updates rule and pushes back -> Windows pulls cleanly with zero git conflicts
            (mac_paths.config_dir / "rules" / "git-sync.md").write_text("git sync rule v2", encoding="utf-8")
            res3 = run_git_repo_sync(mac_paths, load_sync_config(mac_paths))
            self.assertTrue(res3["ok"])

            # Simulate interrupted prior sync leaving dirty tracked & untracked files in Windows git mirror
            from agy_sync.git_transport import git_mirror_dir

            win_mirror = git_mirror_dir(win_paths)
            (win_mirror / "AntigravitySync" / "sync-meta.json").write_text("corrupted-partial-write", encoding="utf-8")
            (win_mirror / "AntigravitySync" / "stray-temp.txt").write_text("leftover", encoding="utf-8")

            res4 = run_git_repo_sync(win_paths, load_sync_config(win_paths))
            self.assertTrue(res4["ok"])
            self.assertEqual((win_paths.config_dir / "rules" / "git-sync.md").read_text(encoding="utf-8"), "git sync rule v2")
            self.assertFalse((win_mirror / "AntigravitySync" / "stray-temp.txt").exists())

    def test_custom_plugins_without_installed_from_sync_source_and_migrate_cleanly(self) -> None:
        from agy_sync.bundle_sync import apply_pull, prepare_push
        from agy_sync.reconcile import build_local_items_manifest, compute_local_tombstones

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_paths = SyncPaths.discover(home_dir=root / "win")
            mac_paths = SyncPaths.discover(home_dir=root / "mac")
            drive_dir = root / "drive"

            # Create a custom plugin whose directory name used to be in KNOWN_OFFICIAL_PLUGINS,
            # plus a genuine Marketplace plugin with installedFrom.id
            (win_paths.config_dir / "plugins" / "office-docx").mkdir(parents=True)
            (win_paths.config_dir / "plugins" / "office-docx" / "plugin.json").write_text(
                json.dumps({"name": "office-docx", "version": "1.0.0"}), encoding="utf-8"
            )
            (win_paths.config_dir / "plugins" / "gdrive").mkdir(parents=True)
            (win_paths.config_dir / "plugins" / "gdrive" / "plugin.json").write_text(
                json.dumps({"name": "gdrive", "version": "0.0.11"}), encoding="utf-8"
            )
            win_paths.config_json_path.write_text(
                json.dumps({
                    "plugins": {
                        "office-docx": {"enabled": True},
                        "gdrive": {
                            "installedFrom": {
                                "id": "antigravity-plugins-official/plugin/gdrive",
                                "marketplace": "antigravity-plugins-official",
                                "version": "0.0.11",
                            }
                        },
                    }
                }),
                encoding="utf-8",
            )

            win_cfg = load_sync_config(win_paths)
            win_cfg.update({
                "syncEnabled": True,
                "deviceId": "pc-win",
                "os": "windows",
                "transport": "drive-folder",
                "driveFolderPath": str(drive_dir),
                # Legacy knownSyncedItems had office-docx misclassified as marketplace-plugin
                "knownSyncedItems": {
                    "marketplace-plugin:office-docx": {
                        "kind": "marketplace-plugin",
                        "name": "office-docx",
                        "sha256": "legacy",
                    }
                },
            })
            save_sync_config(win_paths, win_cfg)

            local_items = build_local_items_manifest(win_paths, win_cfg)
            self.assertIn("custom-plugin:office-docx", local_items)
            self.assertNotIn("marketplace-plugin:office-docx", local_items)
            self.assertIn("marketplace-plugin:gdrive", local_items)

            # Reclassification must NOT emit a false tombstone
            tombstones = compute_local_tombstones(local_items, win_cfg)
            self.assertNotIn("marketplace-plugin:office-docx", tombstones)

            prepare_push(win_paths, win_cfg)

            mac_cfg = load_sync_config(mac_paths)
            mac_cfg.update({
                "syncEnabled": True,
                "deviceId": "pc-mac",
                "os": "macos",
                "transport": "drive-folder",
                "driveFolderPath": str(drive_dir),
            })
            save_sync_config(mac_paths, mac_cfg)
            apply_pull(mac_paths, mac_cfg, dry_run=False, auto_install_deps=False)

            # office-docx source files MUST be synced onto Mac; gdrive remains marketplace-only
            self.assertTrue((mac_paths.config_dir / "plugins" / "office-docx" / "plugin.json").exists())
            self.assertFalse((mac_paths.config_dir / "plugins" / "gdrive" / "plugin.json").exists())

    def test_conversation_transport_switch_index_merge_and_memories_preservation(self) -> None:
        import shutil
        import sqlite3
        import tarfile
        from agy_sync.bundle_sync import apply_pull, prepare_push
        from agy_sync.git_transport import git_mirror_dir, run_git_repo_sync

        def _create_conv_db(db_path: Path, text: str) -> None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE IF NOT EXISTS steps (id INTEGER PRIMARY KEY, body TEXT)")
            conn.execute("INSERT INTO steps (body) VALUES (?)", (text,))
            conn.commit()
            conn.close()

        def _init_summaries_db(db_path: Path, rows: list[tuple[str, str, str, str, int, str]]) -> None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                """CREATE TABLE IF NOT EXISTS conversation_summaries (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT,
                    project_id TEXT,
                    workspace_uris TEXT,
                    step_count INTEGER,
                    last_modified_time TEXT,
                    parent_conversation_id TEXT,
                    raw_summary BLOB
                )"""
            )
            for cid, title, pid, ws, steps, mtime in rows:
                conn.execute(
                    "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, '', ?)",
                    (cid, title, pid, ws, steps, mtime, b""),
                )
            conn.commit()
            conn.close()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare_remote = root / "remote.git"
            subprocess.run(["git", "init", "--bare", str(bare_remote)], check=True, capture_output=True)

            drive_dir = root / "drive"
            win_paths = SyncPaths.discover(home_dir=root / "win")
            mac_paths = SyncPaths.discover(home_dir=root / "mac")

            # Device A projects: one checked ('proj-keep'), one excluded ('proj-skip')
            proj_keep = root / "win_proj_keep"
            proj_skip = root / "win_proj_skip"
            proj_keep.mkdir()
            proj_skip.mkdir()

            cid_a_global = "11111111-1111-1111-1111-111111111111"
            cid_a_proj = "22222222-2222-2222-2222-222222222222"
            cid_a_excl = "33333333-3333-3333-3333-333333333333"
            _create_conv_db(win_paths.conversations_dir / f"{cid_a_global}.db", "global-a")
            _create_conv_db(win_paths.conversations_dir / f"{cid_a_proj}.db", "proj-keep")
            _create_conv_db(win_paths.conversations_dir / f"{cid_a_excl}.db", "proj-skip")
            _init_summaries_db(
                win_paths.conversation_summaries_db,
                [
                    (cid_a_global, "Global A", "outside-of-project", "", 5, "2026-12-02T10:00:00Z"),
                    (cid_a_proj, "Proj Keep", "proj-keep", json.dumps([proj_keep.as_uri()]), 8, "2026-12-02T11:00:00Z"),
                    (cid_a_excl, "Proj Skip", "proj-skip", json.dumps([proj_skip.as_uri()]), 3, "2026-12-02T11:30:00Z"),
                ],
            )
            mem_file = win_paths.home_dir / ".mempalace" / "notes.txt"
            mem_file.parent.mkdir(parents=True, exist_ok=True)
            mem_file.write_text("win memory v1", encoding="utf-8")

            win_cfg = load_sync_config(win_paths)
            win_cfg.update({
                "syncEnabled": True,
                "deviceId": "pc-win",
                "os": "windows",
                "transport": "drive-folder",
                "driveFolderPath": str(drive_dir),
                "projectBindings": {"proj-keep": str(proj_keep), "proj-skip": str(proj_skip)},
                "excludedProjects": ["proj-skip"],
                "selectedGlobalConversations": [cid_a_global],
            })
            save_sync_config(win_paths, win_cfg)
            prepare_push(win_paths, load_sync_config(win_paths))

            # Switch Device A from drive-folder to a brand-new git-repo
            win_cfg = load_sync_config(win_paths)
            win_cfg.update({
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(win_paths, win_cfg)
            res_a = run_git_repo_sync(win_paths, load_sync_config(win_paths))
            self.assertTrue(res_a["ok"])

            mirror_a = git_mirror_dir(win_paths) / "AntigravitySync"
            # Checked conversations MUST be backfilled in unpacked layout; excluded project MUST NOT be exported
            idx_a = json.loads((mirror_a / "conversations-index.json").read_text(encoding="utf-8"))
            self.assertEqual(set(idx_a["conversations"].keys()), {cid_a_global, cid_a_proj})
            self.assertTrue((mirror_a / "conversations" / "_global" / cid_a_global / "conv-meta.json").exists())
            self.assertTrue((mirror_a / "conversations" / "_global" / cid_a_global / "conversation.db.gz").exists())
            proj_dir_rel = idx_a["conversations"][cid_a_proj]["dirRel"]
            self.assertTrue((mirror_a / proj_dir_rel / "conv-meta.json").exists())
            self.assertNotIn(cid_a_excl, idx_a["conversations"])

            # Device B has 1 distinct global conversation, 0 local memory files, and NO local copy of proj-keep
            cid_b_global = "44444444-4444-4444-4444-444444444444"
            _create_conv_db(mac_paths.conversations_dir / f"{cid_b_global}.db", "global-b")
            _init_summaries_db(
                mac_paths.conversation_summaries_db,
                [(cid_b_global, "Global B", "outside-of-project", "", 4, "2026-12-02T12:00:00Z")],
            )
            mac_cfg = load_sync_config(mac_paths)
            mac_cfg.update({
                "syncEnabled": True,
                "deviceId": "pc-mac",
                "os": "macos",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
                "selectedGlobalConversations": [cid_b_global],
            })
            save_sync_config(mac_paths, mac_cfg)
            res_b = run_git_repo_sync(mac_paths, load_sync_config(mac_paths))
            self.assertTrue(res_b["ok"])

            # Device B imported Device A's global conv, skipped unbound proj-keep, and kept all 3 in index
            self.assertTrue((mac_paths.conversations_dir / f"{cid_a_global}.db").exists())
            self.assertFalse((mac_paths.conversations_dir / f"{cid_a_proj}.db").exists())
            mirror_b = git_mirror_dir(mac_paths) / "AntigravitySync"
            idx_b = json.loads((mirror_b / "conversations-index.json").read_text(encoding="utf-8"))
            self.assertEqual(set(idx_b["conversations"].keys()), {cid_a_global, cid_a_proj, cid_b_global})

            # Verify memories preservation when a device with 0 local memory files runs prepare_push
            self.assertTrue((mirror_b / "tree" / "mempalace" / "notes.txt").exists())
            mem_only_paths = SyncPaths.discover(home_dir=root / "mem_empty")
            mem_empty_cfg = load_sync_config(mem_only_paths)
            mem_empty_cfg.update({
                "syncEnabled": True,
                "deviceId": "pc-empty",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(mem_only_paths, mem_empty_cfg)
            res_empty = run_git_repo_sync(mem_only_paths, load_sync_config(mem_only_paths), direction="push", target_modules=["memories"])
            self.assertTrue(res_empty["ok"])
            self.assertTrue((git_mirror_dir(mem_only_paths) / "AntigravitySync" / "tree" / "mempalace" / "notes.txt").exists())

    def test_projects_view_deduplicates_manual_binding_and_git_subrepo(self) -> None:
        from agy_sync.project_matcher import build_projects_view

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = SyncPaths.discover(home_dir=root / "home")
            code_root = root / "CodeProject"
            repo_dir = code_root / "hui-bagua-oracle"
            repo_dir.mkdir(parents=True)
            subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(
                ["git", "remote", "add", "origin", "https://github.com/ningyanhui/hui-bagua-oracle.git"],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
            )

            cfg = load_sync_config(paths)
            cfg.update({
                "deviceId": "anan-win",
                "projectBindings": {"hui-bagua": str(repo_dir)},
                "knownProjectRoots": [str(code_root)],
            })
            save_sync_config(paths, cfg)

            remote_meta = {
                "devices": {
                    "cqtxningyh-cc": {
                        "deviceName": "cqtxningyh-cc",
                        "projects": ["hui-bagua", "git:github.com/ningyanhui/hui-bagua-oracle"],
                        "projectDetails": {
                            "hui-bagua": {
                                "canonicalId": "hui-bagua",
                                "repoName": "ningyanhui/hui-bagua-oracle",
                                "gitRemote": "https://github.com/ningyanhui/hui-bagua-oracle.git",
                                "matchMethod": "manual_binding",
                            },
                            "git:github.com/ningyanhui/hui-bagua-oracle": {
                                "canonicalId": "git:github.com/ningyanhui/hui-bagua-oracle",
                                "repoName": "ningyanhui/hui-bagua-oracle",
                                "gitRemote": "https://github.com/ningyanhui/hui-bagua-oracle.git",
                                "matchMethod": "git_remote_subrepo",
                            },
                        },
                    }
                }
            }

            view = build_projects_view(paths, cfg, remote_meta=remote_meta)
            self.assertEqual(len(view["gitProjects"]), 1)
            self.assertEqual(view["gitProjects"][0]["canonicalId"], "hui-bagua")
            self.assertEqual(view["gitProjects"][0]["syncStatus"], "shared")
            self.assertEqual(view["counts"]["gitTotal"], 1)
            self.assertEqual(view["counts"]["gitShared"], 1)

    def test_import_conversation_rewrites_protobuf_raw_summary_and_trajectory_metadata_uris(self) -> None:
        import sqlite3
        import tarfile
        from agy_sync.conv_sync import _encode_varint, import_conversation_archive

        def _pb_bytes(field: int, payload: bytes) -> bytes:
            return _encode_varint((field << 3) | 2) + _encode_varint(len(payload)) + payload

        def _pb_str(field: int, text: str) -> bytes:
            return _pb_bytes(field, text.encode("utf-8"))

        old_colon_uri = "file:///d:/%E4%B8%AA%E4%BA%BA/%E4%B8%AA%E4%BA%BA%E9%A1%B9%E7%9B%AE"
        old_encoded_uri = "file:///d%3A/%E4%B8%AA%E4%BA%BA/%E4%B8%AA%E4%BA%BA%E9%A1%B9%E7%9B%AE"
        traj_meta_pb = _pb_bytes(1, _pb_str(1, old_colon_uri)) + _pb_str(7, old_encoded_uri)
        raw_summary_pb = _pb_str(1, "Test Title") + _pb_bytes(9, _pb_str(1, old_colon_uri)) + _pb_bytes(17, traj_meta_pb)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = SyncPaths.discover(home_dir=root / "home")
            target_dir = root / "CodeProject" / "hui-bagua-oracle"
            target_dir.mkdir(parents=True)

            cid = "fe9c3e6c-8faf-4eb3-a287-f3f1a9abc31e"
            arc_path = root / f"{cid}.tar.gz"

            # Build source conversation.db with trajectory_metadata_blob
            src_conv_db = root / "src_conv.db"
            c_db = sqlite3.connect(str(src_conv_db))
            c_db.execute("CREATE TABLE trajectory_metadata_blob (id TEXT PRIMARY KEY, data BLOB)")
            c_db.execute("INSERT INTO trajectory_metadata_blob VALUES ('main', ?)", (traj_meta_pb,))
            c_db.commit()
            c_db.close()

            # Initialize destination conversation_summaries.db
            paths.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            s_db = sqlite3.connect(str(paths.conversation_summaries_db))
            s_db.execute(
                """CREATE TABLE conversation_summaries (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT,
                    project_id TEXT,
                    workspace_uris TEXT,
                    step_count INTEGER,
                    last_modified_time TEXT,
                    parent_conversation_id TEXT,
                    raw_summary BLOB
                )"""
            )
            s_db.commit()
            s_db.close()

            meta_obj = {
                "conversationId": cid,
                "canonicalProjectId": "hui-bagua",
                "fingerprint": "fp1",
                "row": {
                    "conversation_id": cid,
                    "title": "Test Title",
                    "project_id": "proj-uuid",
                    "workspace_uris": json.dumps([old_encoded_uri]),
                    "step_count": 10,
                    "last_modified_time": "2026-12-02T15:26:10Z",
                    "parent_conversation_id": "",
                    "raw_summary_hex": raw_summary_pb.hex(),
                },
            }
            meta_bytes = json.dumps(meta_obj).encode("utf-8")
            with tarfile.open(arc_path, "w:gz") as tar:
                import io

                ti = tarfile.TarInfo("conv-meta.json")
                ti.size = len(meta_bytes)
                tar.addfile(ti, io.BytesIO(meta_bytes))
                tar.add(src_conv_db, arcname="conversation.db")

            cfg = load_sync_config(paths)
            cfg.update({"os": "windows", "projectBindings": {"hui-bagua": str(target_dir)}})
            local_projects = {"hui-bagua": {"canonicalId": "hui-bagua", "localPath": str(target_dir)}}

            res1 = import_conversation_archive(paths, cfg, arc_path, local_projects)
            self.assertEqual(res1["action"], "imported")

            s_conn = sqlite3.connect(str(paths.conversation_summaries_db))
            row = s_conn.execute(
                "SELECT workspace_uris, raw_summary FROM conversation_summaries WHERE conversation_id = ?",
                (cid,),
            ).fetchone()
            self.assertIn("hui-bagua-oracle", row[0])
            self.assertNotIn(b"%E4%B8%AA%E4%BA%BA", row[1])
            self.assertIn(b"hui-bagua-oracle", row[1])

            c_conn = sqlite3.connect(str(paths.conversations_dir / f"{cid}.db"))
            blob = c_conn.execute("SELECT data FROM trajectory_metadata_blob WHERE id = 'main'").fetchone()[0]
            c_conn.close()
            self.assertNotIn(b"%E4%B8%AA%E4%BA%BA", blob)
            self.assertIn(b"hui-bagua-oracle", blob)

            # Simulate Antigravity reverting workspace_uris -> re-import must repair instead of returning unchanged
            s_conn.execute(
                "UPDATE conversation_summaries SET workspace_uris = ? WHERE conversation_id = ?",
                (json.dumps([old_encoded_uri]), cid),
            )
            s_conn.commit()
            s_conn.close()

            res2 = import_conversation_archive(paths, cfg, arc_path, local_projects)
            self.assertEqual(res2["action"], "imported")

    def test_security_and_edge_case_audit_regressions(self) -> None:
        from agy_sync.deps_provisioner import _rewrite_foreign_plugin_configs
        from agy_sync.paths import materialize_path_str
        from agy_sync.reconcile import item_key_to_local_path
        from agy_sync.secrets_sync import build_secrets_bundle, save_secrets_passphrase, toggle_secret_env
        from session_start_hook import _has_fast_local_changes

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_paths = SyncPaths.discover(home_dir=root / "win_home")
            mac_paths = SyncPaths.discover(home_dir=root / "mac_home")

            # 1. Encrypted secrets bundle must not be clobbered on missing or wrong passphrase
            win_cfg = load_sync_config(win_paths)
            win_cfg["modules"]["secrets"] = True
            save_sync_config(win_paths, win_cfg)
            toggle_secret_env(win_paths, win_cfg, "OPENAI_API_KEY", True)
            save_secrets_passphrase(win_paths, "correct-passphrase")

            bundle_path = root / "secrets-bundle.json"
            enc_res = build_secrets_bundle(
                win_paths,
                load_sync_config(win_paths),
                bundle_path,
                env_override={"OPENAI_API_KEY": "sk-secret-value"},
            )
            self.assertTrue(enc_res["included"])
            orig_bundle_bytes = bundle_path.read_bytes()

            save_secrets_passphrase(mac_paths, "")
            mac_cfg = load_sync_config(mac_paths)
            mac_cfg["modules"]["secrets"] = True
            save_sync_config(mac_paths, mac_cfg)
            no_pass = build_secrets_bundle(
                mac_paths,
                mac_cfg,
                root / "out-missing.json",
                prev_remote_bundle=bundle_path,
            )
            self.assertFalse(no_pass["included"])
            self.assertTrue(no_pass.get("needsPassphrase"))

            save_secrets_passphrase(mac_paths, "wrong-passphrase")
            bad_pass = build_secrets_bundle(
                mac_paths,
                mac_cfg,
                bundle_path,
                prev_remote_bundle=bundle_path,
            )
            self.assertFalse(bad_pass["included"])
            self.assertTrue(bad_pass.get("needsPassphrase"))
            self.assertEqual(bundle_path.read_bytes(), orig_bundle_bytes)

            # 2. Path traversal rejection & same-second snapshot uniqueness & temp file filter
            self.assertFalse(rollback_snapshot(win_paths, "../evil")["ok"])
            self.assertFalse(rollback_snapshot(win_paths, r"..\..\evil")["ok"])
            self.assertIsNone(item_key_to_local_path(win_paths, "agents-skill:../../evil"))
            self.assertIsNone(item_key_to_local_path(win_paths, "rule:/etc/passwd"))
            self.assertTrue(is_excluded("config/rules/AGENTS.md.1234.agy-sync.tmp")[0])

            rule_f = win_paths.config_dir / "rules" / "AGENTS.md"
            rule_f.parent.mkdir(parents=True, exist_ok=True)
            rule_f.write_text("v1", encoding="utf-8")
            s1 = create_snapshot(win_paths, "dup", [rule_f])
            s2 = create_snapshot(win_paths, "dup", [rule_f])
            self.assertNotEqual(s1, s2)

            # 3. _rewrite_foreign_plugin_configs rewrites non-marketplace mempalace & materialize_path_str handles /Users on macOS
            mp_dir = mac_paths.config_dir / "plugins" / "mempalace"
            mp_dir.mkdir(parents=True)
            (mp_dir / "mcp_config.json").write_text(
                json.dumps({"mcpServers": {"mp": {"command": r"C:\Users\alice\.venv\Scripts\python.exe", "args": ["/Users/alice/run.py"]}}}),
                encoding="utf-8",
            )
            rewritten = _rewrite_foreign_plugin_configs(mac_paths, "darwin", {"node": "/opt/homebrew/bin/node", "python": "/opt/homebrew/bin/python3"}, dry_run=False)
            self.assertEqual(len(rewritten), 1)
            rewritten_txt = (mp_dir / "mcp_config.json").read_text(encoding="utf-8")
            self.assertNotIn("alice", rewritten_txt)
            self.assertIn(mac_paths.home_dir.as_posix(), rewritten_txt)
            self.assertEqual(materialize_path_str("/Users/alice/bin/tool", "darwin", home_dir=Path("/Users/bob")), "/Users/bob/bin/tool")

            # 4. apply_pull module isolation (plugins=False, agentsSkills=False) & globalConversations snapshot
            drive_dir = root / "drive_iso"
            (win_paths.config_dir / "plugins" / "custom-p").mkdir(parents=True)
            (win_paths.config_dir / "plugins" / "custom-p" / "plugin.json").write_text('{"name":"custom-p"}', encoding="utf-8")
            (win_paths.agents_dir / "skills" / "sk1").mkdir(parents=True)
            (win_paths.agents_dir / "skills" / "sk1" / "SKILL.md").write_text("# sk1", encoding="utf-8")
            win_paths.config_json_path.write_text(
                json.dumps({"plugins": {"mkt-p": {"installedFrom": {"id": "official/mkt-p"}}}}),
                encoding="utf-8",
            )
            (win_paths.config_dir / "plugins" / "mkt-p").mkdir(parents=True)
            win_cfg2 = load_sync_config(win_paths)
            win_cfg2.update({"transport": "drive-folder", "driveFolderPath": str(drive_dir)})
            save_sync_config(win_paths, win_cfg2)
            push_iso = prepare_push(win_paths, win_cfg2)
            self.assertEqual(push_iso["transport"], "drive-folder")

            iso_paths = SyncPaths.discover(home_dir=root / "iso_home")
            _init_summaries_db(iso_paths.conversation_summaries_db)
            iso_cfg = load_sync_config(iso_paths)
            iso_cfg.update({
                "transport": "drive-folder",
                "driveFolderPath": str(drive_dir),
                "modules": {
                    "config": True,
                    "plugins": False,
                    "agentsSkills": False,
                    "memories": True,
                    "conversations": False,
                    "globalConversations": True,
                    "secrets": False,
                },
            })
            save_sync_config(iso_paths, iso_cfg)
            pull_iso = apply_pull(iso_paths, iso_cfg, dry_run=False, auto_install_deps=False)
            self.assertTrue(pull_iso["ok"])
            self.assertFalse((iso_paths.config_dir / "plugins" / "custom-p").exists())
            self.assertFalse((iso_paths.agents_dir / "skills" / "sk1").exists())
            self.assertTrue((iso_paths.plugins_dir if hasattr(iso_paths, "plugins_dir") else iso_paths.plugin_data_dir / "snapshots" / pull_iso["snapshotId"] / "conversation_summaries.db").exists())

            # 5. panel_bridge deps_check & state load remote dependenciesManifest from drive-folder cache
            st = panel_dispatch("state", {}, paths=iso_paths)
            self.assertTrue(any(m["dir"] == "mkt-p" for m in st["dependencies"]["missingMarketplacePlugins"]))
            dc = panel_dispatch("deps_check", {}, paths=iso_paths)
            self.assertTrue(any(m["dir"] == "mkt-p" for m in dc["dependencies"]["missingMarketplacePlugins"]))

            # 6. session_start_hook._has_fast_local_changes detects custom plugins and ignores excludedItems
            hook_paths = SyncPaths.discover(home_dir=root / "hook_home")
            hcfg = load_sync_config(hook_paths)
            hcfg["lastPushAt"] = "2020-01-01T00:00:00Z"
            hcfg["excludedItems"] = {"skills": ["agents-skill:ignored-sk"], "plugins": [], "rules": []}
            ign_sk = hook_paths.agents_dir / "skills" / "ignored-sk"
            ign_sk.mkdir(parents=True)
            (ign_sk / "SKILL.md").write_text("ignored", encoding="utf-8")
            self.assertFalse(_has_fast_local_changes(hook_paths, hcfg))

            p_new = hook_paths.config_dir / "plugins" / "my-plug"
            p_new.mkdir(parents=True)
            (p_new / "plugin.json").write_text("{}", encoding="utf-8")
            self.assertTrue(_has_fast_local_changes(hook_paths, hcfg))

    def test_v170_zero_loss_conv_auto_sync_toggle_directional_and_compact(self) -> None:
        import shutil
        import sqlite3
        from agy_sync.config_store import SyncPaths, load_sync_config, save_sync_config
        from agy_sync.git_transport import has_remote_git_changes, run_git_repo_sync
        from panel_bridge import dispatch as panel_dispatch
        from session_start_hook import evaluate_session_start

        if not shutil.which("git"):
            self.skipTest("git not available")

        def _mk_conv(db_path: Path, tag: str) -> None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE t (k TEXT)")
            conn.execute("INSERT INTO t VALUES (?)", (tag,))
            conn.commit()
            conn.close()

        def _mk_summaries(db_path: Path, rows: list[tuple[str, str, str, str, int, str]]) -> None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                "CREATE TABLE IF NOT EXISTS conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, project_id TEXT, workspace_uris TEXT, "
                "step_count INTEGER, last_modified_time TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            for cid_r, title, pid, ws, steps, mtime in rows:
                conn.execute(
                    "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, '', ?)",
                    (cid_r, title, pid, ws, steps, mtime, b""),
                )
            conn.commit()
            conn.close()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare_remote = root / "remote.git"
            subprocess.run(["git", "init", "--bare", str(bare_remote)], check=True, capture_output=True)

            dev_a = SyncPaths.discover(home_dir=root / "dev_a")
            dev_b = SyncPaths.discover(home_dir=root / "dev_b")

            # Seed Device A with a conversation containing brain/.system_generated/ and brain/scratch/
            cid = "99999999-1111-2222-3333-444444444444"
            _mk_conv(dev_a.conversations_dir / f"{cid}.db", "zero-loss")
            _mk_summaries(
                dev_a.conversation_summaries_db,
                [(cid, "Zero Loss Conv", "outside-of-project", "", 7, "2026-12-03T08:00:00Z")],
            )
            brain_cid = dev_a.brain_dir / cid
            (brain_cid / ".system_generated" / "logs").mkdir(parents=True, exist_ok=True)
            (brain_cid / ".system_generated" / "logs" / "transcript.jsonl").write_text('{"turn":1}\n', encoding="utf-8")
            (brain_cid / "scratch").mkdir(parents=True, exist_ok=True)
            (brain_cid / "scratch" / "helper.py").write_text("print('ok')\n", encoding="utf-8")
            (dev_a.home_dir / ".mempalace").mkdir(parents=True, exist_ok=True)
            (dev_a.home_dir / ".mempalace" / "mem.txt").write_text("mem-a", encoding="utf-8")
            (dev_a.config_dir / "rules").mkdir(parents=True, exist_ok=True)
            (dev_a.config_dir / "rules" / "r1.md").write_text("# Rule 1\n", encoding="utf-8")

            cfg_a = load_sync_config(dev_a)
            cfg_a.update({
                "syncEnabled": True,
                "autoSyncEnabled": True,
                "deviceId": "dev-a",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
                "selectedGlobalConversations": [cid],
            })
            save_sync_config(dev_a, cfg_a)
            res_a = run_git_repo_sync(dev_a, load_sync_config(dev_a))
            self.assertTrue(res_a["ok"])

            # Verify has_remote_git_changes is False right after sync on Dev A
            cfg_a_after = load_sync_config(dev_a)
            self.assertTrue(bool(cfg_a_after.get("lastRemoteCommit")))
            self.assertFalse(has_remote_git_changes(dev_a, cfg_a_after)[0])

            # Device B has autoSyncEnabled=False -> SessionStart & auto_sync_tick must skip
            _mk_summaries(dev_b.conversation_summaries_db, [])
            dev_b.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            conn_b = sqlite3.connect(str(dev_b.conversation_summaries_db))
            conn_b.execute(
                "CREATE TABLE IF NOT EXISTS conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, project_id TEXT, workspace_uris TEXT, "
                "step_count INTEGER, last_modified_time TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            conn_b.commit()
            conn_b.close()

            cfg_b = load_sync_config(dev_b)
            cfg_b.update({
                "syncEnabled": True,
                "autoSyncEnabled": False,
                "deviceId": "dev-b",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_b, cfg_b)
            self.assertTrue(has_remote_git_changes(dev_b, cfg_b)[0])
            hook_out = evaluate_session_start(dev_b)
            self.assertEqual(hook_out, {})
            tick_out = panel_dispatch("auto_sync_tick", {}, paths=dev_b)
            self.assertFalse(tick_out.get("triggered"))
            self.assertEqual(tick_out.get("reason"), "auto_sync_disabled")

            # Scoped pull of ONLY memories module on Device B -> pulls mem.txt, skips rules/conversations
            pull_mem = run_git_repo_sync(dev_b, load_sync_config(dev_b), direction="pull", target_modules=["memories"])
            self.assertTrue(pull_mem["ok"])
            self.assertEqual((dev_b.home_dir / ".mempalace" / "mem.txt").read_text(encoding="utf-8"), "mem-a")
            self.assertFalse((dev_b.config_dir / "rules" / "r1.md").exists())
            self.assertFalse((dev_b.conversations_dir / f"{cid}.db").exists())

            # Full pull on Device B -> imports conversation + brain/.system_generated/ + brain/scratch/
            pull_all = run_git_repo_sync(dev_b, load_sync_config(dev_b), direction="pull")
            self.assertTrue(pull_all["ok"])
            self.assertTrue((dev_b.conversations_dir / f"{cid}.db").exists())
            self.assertEqual((dev_b.brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl").read_text(encoding="utf-8"), '{"turn":1}\n')
            self.assertEqual((dev_b.brain_dir / cid / "scratch" / "helper.py").read_text(encoding="utf-8"), "print('ok')\n")

            # Compact history on Device A -> remote bare repo ends up with 1 squashed commit
            (dev_a.config_dir / "rules" / "r2.md").write_text("# Rule 2\n", encoding="utf-8")
            run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="push", target_modules=["config"])
            res_compact = run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="both", compact=True)
            self.assertTrue(res_compact["ok"])
            cnt = subprocess.run(
                ["git", "--git-dir", str(bare_remote), "rev-list", "--count", "refs/heads/main"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            ).stdout.strip()
            self.assertEqual(cnt, "1")

    def test_v180_snapshot_retention_proxy_and_chunked_push(self) -> None:
        import shutil
        import sqlite3
        from agy_sync.config_store import SyncPaths, load_sync_config, save_sync_config
        from agy_sync.git_transport import _resolve_effective_proxy, run_git_repo_sync
        from agy_sync.snapshots import MAX_SNAPSHOTS, list_snapshots

        self.assertEqual(MAX_SNAPSHOTS, 3)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = SyncPaths.discover(home_dir=root / "snap_home")
            rule = paths.config_dir / "rules" / "r.md"
            rule.parent.mkdir(parents=True, exist_ok=True)
            rule.write_text("v1", encoding="utf-8")
            for idx in range(5):
                create_snapshot(paths, f"s{idx}", [rule])
            snaps = list_snapshots(paths)
            self.assertEqual(len(snaps), 3)

            # Proxy resolution tests (local bare path stays empty; explicit & direct overrides work)
            self.assertEqual(_resolve_effective_proxy(str(root / "bare.git"), {"gitProxyUrl": "127.0.0.1:7897"}), "")
            self.assertEqual(_resolve_effective_proxy("https://github.com/a/b.git", {"gitProxyUrl": "127.0.0.1:7897"}), "http://127.0.0.1:7897")
            self.assertEqual(_resolve_effective_proxy("https://github.com/a/b.git", {"gitProxyUrl": "direct"}), "")

            if not shutil.which("git"):
                self.skipTest("git not available")

            # Chunked compact push test with 3 conversations split across multiple batches
            bare_remote = root / "chunked.git"
            subprocess.run(["git", "init", "--bare", str(bare_remote)], check=True, capture_output=True)

            dev_a = SyncPaths.discover(home_dir=root / "chunk_a")
            dev_b = SyncPaths.discover(home_dir=root / "chunk_b")
            (dev_a.config_dir / "rules").mkdir(parents=True, exist_ok=True)
            (dev_a.config_dir / "rules" / "base.md").write_text("# base", encoding="utf-8")

            cids = [
                "aaaaaaaa-1111-1111-1111-111111111111",
                "bbbbbbbb-2222-2222-2222-222222222222",
                "cccccccc-3333-3333-3333-333333333333",
            ]
            dev_a.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            conn_s = sqlite3.connect(str(dev_a.conversation_summaries_db))
            conn_s.execute(
                "CREATE TABLE IF NOT EXISTS conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, project_id TEXT, workspace_uris TEXT, "
                "step_count INTEGER, last_modified_time TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            for idx, cid in enumerate(cids):
                db_p = dev_a.conversations_dir / f"{cid}.db"
                db_p.parent.mkdir(parents=True, exist_ok=True)
                c_conn = sqlite3.connect(str(db_p))
                c_conn.execute("CREATE TABLE t (k TEXT)")
                c_conn.execute("INSERT INTO t VALUES (?)", (f"payload-{idx}-" + ("x" * 2048),))
                c_conn.commit()
                c_conn.close()
                conn_s.execute(
                    "INSERT INTO conversation_summaries VALUES (?, ?, 'outside-of-project', '', 3, '2026-12-03T10:00:00Z', '', ?)",
                    (cid, f"Conv {idx}", b""),
                )
            conn_s.commit()
            conn_s.close()

            cfg_a = load_sync_config(dev_a)
            cfg_a.update({
                "syncEnabled": True,
                "deviceId": "chunk-a",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
                "selectedGlobalConversations": cids,
            })
            save_sync_config(dev_a, cfg_a)
            res = run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="both", compact=True, batch_bytes=1200)
            self.assertTrue(res["ok"])

            cnt = int(
                subprocess.run(
                    ["git", "--git-dir", str(bare_remote), "rev-list", "--count", "refs/heads/main"],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                ).stdout.strip()
            )
            # Base commit + multiple conversation batch commits
            self.assertGreater(cnt, 1)

            dev_b.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            conn_b = sqlite3.connect(str(dev_b.conversation_summaries_db))
            conn_b.execute(
                "CREATE TABLE IF NOT EXISTS conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, project_id TEXT, workspace_uris TEXT, "
                "step_count INTEGER, last_modified_time TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            conn_b.commit()
            conn_b.close()

            cfg_b = load_sync_config(dev_b)
            cfg_b.update({
                "syncEnabled": True,
                "deviceId": "chunk-b",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_b, cfg_b)
            pull_res = run_git_repo_sync(dev_b, load_sync_config(dev_b), direction="pull")
            self.assertTrue(pull_res["ok"])
            for cid in cids:
                self.assertTrue((dev_b.conversations_dir / f"{cid}.db").exists())

    def test_v182_process_lock_and_safe_staging(self) -> None:
        import shutil
        from agy_sync.config_store import SyncPaths
        from agy_sync.git_transport import _stage_paths_safely
        from agy_sync.progress import is_sync_locked, sync_process_lock

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = SyncPaths.discover(home_dir=root / "lock_home")

            with sync_process_lock(paths) as acquired:
                self.assertTrue(acquired)
                # Re-entrant within same process
                with sync_process_lock(paths) as inner_acq:
                    self.assertTrue(inner_acq)

                # Different OS process sees the lock held
                probe = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        (
                            f"import sys; sys.path.insert(0, r'{REPO_ROOT / 'scripts'}'); "
                            f"from agy_sync.config_store import SyncPaths; "
                            f"from agy_sync.progress import is_sync_locked; "
                            f"p = SyncPaths.discover(home_dir=r'{paths.home_dir}'); "
                            f"print('LOCKED=' + str(is_sync_locked(p)))"
                        ),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=15,
                    check=True,
                )
                self.assertIn("LOCKED=True", probe.stdout)

            self.assertFalse(is_sync_locked(paths))

            if not shutil.which("git"):
                self.skipTest("git not available")

            repo = root / "stage_repo"
            repo.mkdir()
            subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
            (repo / "good.txt").write_text("hello", encoding="utf-8")
            warnings = _stage_paths_safely(repo, ["good.txt", "does/not/exist.txt"], chunk_size=40)
            self.assertEqual(len(warnings), 1)
            st = subprocess.run(
                ["git", "-C", str(repo), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            ).stdout
            self.assertIn("A  good.txt", st)

    def test_plugin_sync_cache_sidecar_and_runtime_deps(self) -> None:
        from agy_sync.deps_provisioner import _rewrite_foreign_plugin_configs, check_dependencies, install_dependencies

        # 1. secrets_filter must allow plugin source lib/cache/*.js while excluding runtime cache dirs
        self.assertFalse(is_excluded("config/plugins/agy-dart/context/lib/cache/profiles.js")[0])
        self.assertTrue(is_excluded("antigravity/cache/foo.bin")[0])
        self.assertTrue(is_excluded("gemini/cache/bar.json")[0])
        self.assertTrue(is_excluded("config/plugins/demo/.cache/item.json")[0])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = SyncPaths.discover(home_dir=root / "home")

            # 2. sidecars/*/sidecar.json path rewriting + local executable fallback in mcp_config.json
            mp_dir = paths.config_dir / "plugins" / "mempalace"
            (mp_dir / "sidecars" / "palace").mkdir(parents=True)
            (mp_dir / "sidecars" / "palace" / "sidecar.json").write_text(
                json.dumps({"command": r"C:\Program Files\nodejs\node.exe", "args": ["main.mjs"]}),
                encoding="utf-8",
            )
            fake_bin = paths.home_dir / ".local" / "bin" / "my-custom-mcp.exe"
            fake_bin.parent.mkdir(parents=True)
            fake_bin.write_text("stub", encoding="utf-8")
            (mp_dir / "mcp_config.json").write_text(
                json.dumps({"mcpServers": {"demo": {"command": r"D:\OtherUser\.local\bin\my-custom-mcp.exe"}}}),
                encoding="utf-8",
            )
            rewritten = _rewrite_foreign_plugin_configs(
                paths, "windows", {"node": r"C:\Node\node.exe", "python": r"C:\Py\python.exe"}, dry_run=False
            )
            self.assertEqual(len(rewritten), 2)
            sc_data = json.loads((mp_dir / "sidecars" / "palace" / "sidecar.json").read_text(encoding="utf-8"))
            self.assertEqual(sc_data["command"], r"C:\Node\node.exe")
            mcp_data = json.loads((mp_dir / "mcp_config.json").read_text(encoding="utf-8"))
            self.assertEqual(mcp_data["mcpServers"]["demo"]["command"], str(fake_bin))

            # 3. runtime/dependencies.json detection & dry-run npm-runtime install
            od_dir = paths.config_dir / "plugins" / "office-docx"
            (od_dir / "runtime").mkdir(parents=True)
            (od_dir / "runtime" / "dependencies.json").write_text(
                json.dumps({"packages": [{"name": "jsdom", "version": "28.1.0"}]}),
                encoding="utf-8",
            )
            audit = check_dependencies(paths)
            self.assertTrue(
                any(d["name"] == "office-docx" and d["type"] == "npm-runtime" for d in audit["missingPackageDeps"])
            )
            dry = install_dependencies(paths, dry_run=True)
            self.assertTrue(
                any(a["target"] == "office-docx" and "jsdom@28.1.0" in a.get("command", "") for a in dry["actions"])
            )

    def test_selective_global_conversations_whitelist_subagents_and_remote_delete(self) -> None:
        from agy_sync.conv_sync import build_global_conversations_view
        from agy_sync.git_transport import git_mirror_dir, run_git_repo_sync

        if not __import__("shutil").which("git"):
            self.skipTest("git not available")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare_remote = root / "global_conv.git"
            subprocess.run(["git", "init", "--bare", str(bare_remote)], check=True, capture_output=True)

            dev_a = SyncPaths.discover(home_dir=root / "dev_a")
            dev_b = SyncPaths.discover(home_dir=root / "dev_b")
            _init_summaries_db(dev_a.conversation_summaries_db)
            _init_summaries_db(dev_b.conversation_summaries_db)

            cid_root = "10000000-0000-0000-0000-000000000001"
            cid_sub = "10000000-0000-0000-0000-000000000002"
            cid_unselected = "20000000-0000-0000-0000-000000000003"
            for cid in (cid_root, cid_sub, cid_unselected):
                _init_conv_db(dev_a.conversations_dir / f"{cid}.db", 3)

            conn_a = sqlite3.connect(str(dev_a.conversation_summaries_db))
            conn_a.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id, parent_conversation_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid_root, "Keep Me Global", 6, "2026-12-03T10:00:00Z", "", "outside-of-project", ""),
            )
            conn_a.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id, parent_conversation_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid_sub, "Subagent", 2, "2026-12-03T10:01:00Z", "", "outside-of-project", cid_root),
            )
            conn_a.execute(
                "INSERT INTO conversation_summaries (conversation_id, title, step_count, last_modified_time, workspace_uris, project_id, parent_conversation_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid_unselected, "Local Only Test", 1, "2026-12-03T11:00:00Z", "", "outside-of-project", ""),
            )
            conn_a.commit()
            conn_a.close()

            cfg_a = load_sync_config(dev_a)
            cfg_a.update({
                "syncEnabled": True,
                "deviceId": "dev-a",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_a, cfg_a)

            # 1. Default whitelist: nothing checked -> nothing exported
            res_a0 = run_git_repo_sync(dev_a, load_sync_config(dev_a))
            self.assertTrue(res_a0["ok"])
            mirror_a = git_mirror_dir(dev_a) / "AntigravitySync"
            idx_a0 = json.loads((mirror_a / "conversations-index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx_a0["conversations"], {})

            # 2. Check root conversation via panel_dispatch -> exports root + subagent, skips unselected
            st_a = panel_dispatch("toggle_global_conversation", {"conversationId": cid_root, "selected": True}, paths=dev_a)
            gv_a = st_a["globalConversationsView"]
            self.assertEqual(gv_a["counts"]["total"], 2)  # only root conversations shown
            self.assertEqual(gv_a["counts"]["selected"], 1)
            row_root = next(c for c in gv_a["conversations"] if c["conversationId"] == cid_root)
            self.assertEqual(row_root["subagentCount"], 1)

            res_a1 = run_git_repo_sync(dev_a, load_sync_config(dev_a))
            self.assertTrue(res_a1["ok"])
            idx_a1 = json.loads((mirror_a / "conversations-index.json").read_text(encoding="utf-8"))
            self.assertEqual(set(idx_a1["conversations"].keys()), {cid_root, cid_sub})

            # 3. Device B pulls -> auto-imports root + subagent and adds cid_root to selectedGlobalConversations
            cfg_b = load_sync_config(dev_b)
            cfg_b.update({
                "syncEnabled": True,
                "deviceId": "dev-b",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_b, cfg_b)
            res_b1 = run_git_repo_sync(dev_b, load_sync_config(dev_b))
            self.assertTrue(res_b1["ok"])
            self.assertTrue((dev_b.conversations_dir / f"{cid_root}.db").exists())
            self.assertTrue((dev_b.conversations_dir / f"{cid_sub}.db").exists())
            self.assertFalse((dev_b.conversations_dir / f"{cid_unselected}.db").exists())
            self.assertIn(cid_root, load_sync_config(dev_b)["selectedGlobalConversations"])

            # 4. Uncheck on Device B -> added to excludedGlobalConversations, local DB kept, subsequent pull does not re-select
            panel_dispatch("toggle_global_conversation", {"conversationId": cid_root, "selected": False}, paths=dev_b)
            cfg_b2 = load_sync_config(dev_b)
            self.assertNotIn(cid_root, cfg_b2["selectedGlobalConversations"])
            self.assertIn(cid_root, cfg_b2["excludedGlobalConversations"])
            run_git_repo_sync(dev_b, cfg_b2)
            self.assertNotIn(cid_root, load_sync_config(dev_b)["selectedGlobalConversations"])

            # 5. Delete remote global conversation on Device A -> removes root & subagent from cloud, keeps local DB
            from unittest.mock import patch as _mock_patch
            with _mock_patch("panel_bridge._spawn_background_sync", return_value={"running": False}):
                panel_dispatch("delete_remote_global_conversation", {"conversationId": cid_root}, paths=dev_a)
            run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="push", target_modules=["globalConversations"])
            idx_a2 = json.loads((mirror_a / "conversations-index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx_a2["conversations"], {})
            self.assertFalse((mirror_a / "conversations" / "_global" / cid_root).exists())
            self.assertFalse((mirror_a / "conversations" / "_global" / cid_sub).exists())
            self.assertTrue((dev_a.conversations_dir / f"{cid_root}.db").exists())
            self.assertEqual(build_global_conversations_view(dev_a, load_sync_config(dev_a))["counts"]["synced"], 0)

    def test_diff_viewer_item_pending_and_git_tree_resolve(self) -> None:
        from agy_sync.bundle_sync import export_unpacked_tree_for_git
        from agy_sync.reconcile import diff_reconcile_item, resolve_item_conflict

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_paths = SyncPaths.discover(home_dir=root / "win_home")
            mac_paths = SyncPaths.discover(home_dir=root / "mac_home")

            # Device A pushes skill with SKILL.md, remote-only.txt, and icon.bin
            sk_a = win_paths.agents_dir / "skills" / "demo-skill"
            sk_a.mkdir(parents=True)
            (sk_a / "SKILL.md").write_text("# Demo\nline1\ncloud line\n", encoding="utf-8")
            (sk_a / "remote-only.txt").write_text("from cloud\n", encoding="utf-8")
            (sk_a / "icon.bin").write_bytes(b"\x00\x01\x02\x03")

            cfg_a = load_sync_config(win_paths)
            cfg_a.update({"deviceId": "dev-a", "transport": "git-repo"})
            save_sync_config(win_paths, cfg_a)
            sync_root = mac_paths.plugin_data_dir / "git-sync-repo" / "AntigravitySync"
            export_unpacked_tree_for_git(win_paths, cfg_a, sync_root)

            # Device B has modified SKILL.md, local-only.txt, and different icon.bin
            sk_b = mac_paths.agents_dir / "skills" / "demo-skill"
            sk_b.mkdir(parents=True)
            (sk_b / "SKILL.md").write_text("# Demo\nline1\nlocal line\n", encoding="utf-8")
            (sk_b / "local-only.txt").write_text("only local\n", encoding="utf-8")
            (sk_b / "icon.bin").write_bytes(b"\x00\x09\x09")

            cfg_b = load_sync_config(mac_paths)
            cfg_b.update({"deviceId": "dev-b", "transport": "git-repo"})
            save_sync_config(mac_paths, cfg_b)

            # 1. panel_dispatch diff_item & diff_pending
            item_diff = panel_dispatch("diff_item", {"itemKey": "agents-skill:demo-skill"}, paths=mac_paths)
            self.assertTrue(item_diff["ok"])
            self.assertEqual(item_diff["counts"], {"modified": 2, "localOnly": 1, "remoteOnly": 1, "total": 4})
            by_path = {f["path"]: f for f in item_diff["files"]}
            self.assertIn("-cloud line", by_path["SKILL.md"]["diffLines"])
            self.assertIn("+local line", by_path["SKILL.md"]["diffLines"])
            self.assertTrue(by_path["icon.bin"]["isBinary"])

            pend_diff = panel_dispatch("diff_pending", {}, paths=mac_paths)
            self.assertTrue(pend_diff["ok"])
            self.assertGreaterEqual(pend_diff["counts"]["total"], 3)

            # 2. resolve_item_conflict(..., "use_remote") works directly against unpacked git tree
            res_use = resolve_item_conflict(mac_paths, load_sync_config(mac_paths), "agents-skill:demo-skill", "use_remote")
            self.assertTrue(res_use["ok"])
            self.assertEqual((sk_b / "SKILL.md").read_text(encoding="utf-8"), "# Demo\nline1\ncloud line\n")
            self.assertTrue((sk_b / "remote-only.txt").exists())

    def test_v183_concurrent_peer_push_shallow_recovery(self) -> None:
        import shutil
        from agy_sync.git_transport import _commit_and_push_batch_with_recovery

        if not shutil.which("git"):
            self.skipTest("git not available")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare = root / "remote.git"
            subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(bare)], check=True, capture_output=True)

            # Seed initial commit from peer B
            peer_b = root / "peer_b"
            subprocess.run(["git", "clone", str(bare), str(peer_b)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(peer_b), "checkout", "-b", "main"], check=False, capture_output=True)
            (peer_b / "seed.txt").write_text("seed", encoding="utf-8")
            subprocess.run(["git", "-C", str(peer_b), "add", "-A"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(peer_b), "-c", "user.name=b", "-c", "user.email=b@x", "commit", "-m", "seed"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(peer_b), "push", "-u", "origin", "main"], check=True, capture_output=True)

            # Device A clones shallow (--depth 1) and also has an untracked dirty file in working tree
            dev_a = root / "dev_a"
            subprocess.run(["git", "clone", "--depth", "1", "--branch", "main", str(bare), str(dev_a)], check=True, capture_output=True)
            (dev_a / "untracked_other.txt").write_text("keep-me-dirty", encoding="utf-8")
            (dev_a / "batch_conv.txt").write_text("conv-from-a", encoding="utf-8")

            # Meanwhile peer B pushes a new commit so Device A hits `fetch first`!
            (peer_b / "peer_b_new.txt").write_text("from-anan", encoding="utf-8")
            subprocess.run(["git", "-C", str(peer_b), "add", "-A"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(peer_b), "-c", "user.name=b", "-c", "user.email=b@x", "commit", "-m", "peer-b-advance"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(peer_b), "push", "origin", "main"], check=True, capture_output=True)

            # _commit_and_push_batch_with_recovery must recover automatically and preserve BOTH files
            pushed = _commit_and_push_batch_with_recovery(
                dev_a,
                "main",
                str(bare),
                None,
                ["batch_conv.txt"],
                "batch-from-a",
            )
            self.assertTrue(pushed)
            self.assertEqual((dev_a / "untracked_other.txt").read_text(encoding="utf-8"), "keep-me-dirty")
            tree_files = subprocess.run(
                ["git", "--git-dir", str(bare), "ls-tree", "-r", "--name-only", "refs/heads/main"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            ).stdout.splitlines()
            self.assertIn("peer_b_new.txt", tree_files)
            self.assertIn("batch_conv.txt", tree_files)

    def test_v184_panel_batch_actions_and_cross_os_exec_basename(self) -> None:
        from agy_sync.deps_provisioner import _any_os_basename, _is_any_os_abs_path

        self.assertTrue(_is_any_os_abs_path(r"D:\OtherUser\.local\bin\my-custom-mcp.exe"))
        self.assertTrue(_is_any_os_abs_path("/usr/local/bin/tool"))
        self.assertFalse(_is_any_os_abs_path("npx"))
        self.assertEqual(_any_os_basename(r"D:\OtherUser\.local\bin\my-custom-mcp.exe"), "my-custom-mcp.exe")

        with tempfile.TemporaryDirectory() as td:
            paths = SyncPaths.discover(home_dir=Path(td) / "home")
            st = panel_dispatch(
                "batch_actions",
                {
                    "ops": [
                        {"action": "configure", "payload": {"autoSyncEnabled": False, "modules": {"memories": False}}},
                        {"action": "toggle_global_conversation", "payload": {"conversationId": "conv-1", "selected": True}},
                        {"action": "toggle_global_conversation", "payload": {"conversationId": "conv-2", "selected": True}},
                        {"action": "toggle_item", "payload": {"itemKey": "agents-skill:sk-a", "excluded": True}},
                        {"action": "toggle_project", "payload": {"canonicalProjectId": "git:demo", "excluded": True}},
                    ]
                },
                paths=paths,
            )
            self.assertTrue(st["ok"])
            self.assertEqual(st["actionResult"]["appliedCount"], 5)
            cfg = load_sync_config(paths)
            self.assertFalse(cfg["autoSyncEnabled"])
            self.assertFalse(cfg["modules"]["memories"])
            self.assertEqual(cfg["selectedGlobalConversations"], ["conv-1", "conv-2"])
            self.assertIn("agents-skill:sk-a", cfg["excludedItems"]["skills"])
            self.assertIn("git:demo", cfg["excludedProjects"])

    def test_synced_project_auto_registers_antigravity_project_and_remaps_existing_id(self) -> None:
        import sqlite3
        from agy_sync.conv_sync import _encode_varint, ensure_synced_projects_registered, import_conversation_dir
        from agy_sync.paths import path_to_file_uri
        from agy_sync.project_matcher import discover_local_projects

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Scenario A: Fresh target machine (no projects/*.json) imports synced Git project conv
            home_a = root / "home_a"
            proj_a = root / "repos" / "demo-oracle"
            proj_a.mkdir(parents=True)
            subprocess.run(["git", "init", "-b", "main", str(proj_a)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(proj_a), "remote", "add", "origin", "https://github.com/example/demo-oracle.git"], check=True, capture_output=True)

            paths_a = SyncPaths.discover(home_dir=home_a)
            cfg_a = load_sync_config(paths_a)
            cfg_a["projectBindings"] = {"demo-oracle": str(proj_a)}
            save_sync_config(paths_a, cfg_a)

            paths_a.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            sconn = sqlite3.connect(str(paths_a.conversation_summaries_db))
            sconn.execute(
                "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, title TEXT, step_count INTEGER, last_modified_time TEXT, workspace_uris TEXT, project_id TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            sconn.commit()
            sconn.close()

            remote_pid = "711c0516-1814-4167-95f8-d3a47853b5e4"
            local_pid_existing = "aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb"
            src_conv = root / "src_conv"
            src_conv.mkdir()
            conv_id = "11111111-2222-4333-8444-555555555555"

            def _pb_str(field_num: int, text: str) -> bytes:
                b = text.encode("utf-8")
                return _encode_varint((field_num << 3) | 2) + _encode_varint(len(b)) + b

            blob_bytes = _pb_str(1, path_to_file_uri(r"C:\OldMachine\demo-oracle", "windows")) + _pb_str(2, remote_pid)
            cdb = sqlite3.connect(str(src_conv / "conversation.db"))
            cdb.execute("CREATE TABLE trajectory_metadata_blob (id INTEGER PRIMARY KEY, data BLOB)")
            cdb.execute("INSERT INTO trajectory_metadata_blob (id, data) VALUES (1, ?)", (blob_bytes,))
            cdb.commit()
            cdb.close()

            meta_obj = {
                "conversationId": conv_id,
                "canonicalProjectId": "demo-oracle",
                "fingerprint": "fp-1",
                "row": {
                    "conversation_id": conv_id,
                    "title": "Demo Chat",
                    "step_count": 10,
                    "last_modified_time": "2026-12-03T10:00:00Z",
                    "workspace_uris": json.dumps([path_to_file_uri(r"C:\OldMachine\demo-oracle", "windows")]),
                    "project_id": remote_pid,
                    "parent_conversation_id": "",
                    "raw_summary_hex": blob_bytes.hex(),
                },
            }
            (src_conv / "conv-meta.json").write_text(json.dumps(meta_obj), encoding="utf-8")

            local_projs_a = discover_local_projects(paths_a, cfg_a)
            res_a = import_conversation_dir(paths_a, cfg_a, src_conv, local_projs_a)
            self.assertEqual(res_a["action"], "imported")
            self.assertTrue(res_a["projectCreated"])
            self.assertEqual(res_a["projectId"], remote_pid)

            reg_file = paths_a.projects_dir / f"{remote_pid}.json"
            self.assertTrue(reg_file.exists())
            reg_json = json.loads(reg_file.read_text(encoding="utf-8"))
            self.assertEqual(reg_json["id"], remote_pid)
            self.assertEqual(reg_json["name"], "demo-oracle")
            gf = reg_json["projectResources"]["resources"][0]["gitFolder"]
            self.assertEqual(gf["folderUri"], path_to_file_uri(proj_a, cfg_a.get("os")))
            self.assertEqual(gf["defaultBranch"], "main")
            self.assertTrue(reg_json["permissionGrants"]["v2Migrated"])

            # Scenario B: Target machine already has a registered project with a different UUID -> reuse & remap
            home_b = root / "home_b"
            paths_b = SyncPaths.discover(home_dir=home_b)
            cfg_b = load_sync_config(paths_b)
            cfg_b["projectBindings"] = {"demo-oracle": str(proj_a)}
            save_sync_config(paths_b, cfg_b)

            paths_b.projects_dir.mkdir(parents=True, exist_ok=True)
            (paths_b.projects_dir / f"{local_pid_existing}.json").write_text(
                json.dumps({
                    "id": local_pid_existing,
                    "name": "demo-oracle",
                    "projectResources": {"resources": [{"gitFolder": {"folderUri": path_to_file_uri(proj_a, cfg_b.get("os")), "defaultBranch": "main"}}]},
                    "permissionGrants": {"permissionGrants": {}, "v2Migrated": True},
                }),
                encoding="utf-8",
            )
            paths_b.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            sconn_b = sqlite3.connect(str(paths_b.conversation_summaries_db))
            sconn_b.execute(
                "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, title TEXT, step_count INTEGER, last_modified_time TEXT, workspace_uris TEXT, project_id TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            sconn_b.commit()
            sconn_b.close()

            local_projs_b = discover_local_projects(paths_b, cfg_b)
            res_b = import_conversation_dir(paths_b, cfg_b, src_conv, local_projs_b)
            self.assertEqual(res_b["action"], "imported")
            self.assertFalse(res_b["projectCreated"])
            self.assertEqual(res_b["projectId"], local_pid_existing)
            self.assertFalse((paths_b.projects_dir / f"{remote_pid}.json").exists())

            sconn_b = sqlite3.connect(str(paths_b.conversation_summaries_db))
            row_b = sconn_b.execute("SELECT project_id, raw_summary FROM conversation_summaries WHERE conversation_id = ?", (conv_id,)).fetchone()
            sconn_b.close()
            self.assertEqual(row_b[0], local_pid_existing)
            self.assertIn(local_pid_existing.encode("utf-8"), bytes(row_b[1]))
            self.assertNotIn(remote_pid.encode("utf-8"), bytes(row_b[1]))

            cdb_b = sqlite3.connect(str(paths_b.conversations_dir / f"{conv_id}.db"))
            blob_b = cdb_b.execute("SELECT data FROM trajectory_metadata_blob WHERE id = 1").fetchone()[0]
            cdb_b.close()
            self.assertIn(local_pid_existing.encode("utf-8"), bytes(blob_b))
            self.assertNotIn(remote_pid.encode("utf-8"), bytes(blob_b))

            # Scenario C & D: Non-Git folder + healing pre-existing orphaned conversations
            home_c = root / "home_c"
            non_git_dir = root / "notes-folder"
            non_git_dir.mkdir()
            paths_c = SyncPaths.discover(home_dir=home_c)
            cfg_c = load_sync_config(paths_c)
            cfg_c["projectBindings"] = {"notes": str(non_git_dir)}
            save_sync_config(paths_c, cfg_c)

            paths_c.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
            sconn_c = sqlite3.connect(str(paths_c.conversation_summaries_db))
            sconn_c.execute(
                "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, title TEXT, step_count INTEGER, last_modified_time TEXT, workspace_uris TEXT, project_id TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
            )
            sconn_c.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (conv_id, "Notes Chat", 5, "2026-12-03T10:00:00Z", json.dumps([path_to_file_uri(non_git_dir, cfg_c.get("os"))]), remote_pid, "", blob_bytes),
            )
            sconn_c.commit()
            sconn_c.close()

            local_projs_c = discover_local_projects(paths_c, cfg_c)
            healed = ensure_synced_projects_registered(paths_c, cfg_c, local_projs_c)
            self.assertEqual(len(healed), 1)
            self.assertTrue(healed[0]["created"])
            self.assertEqual(healed[0]["projectId"], remote_pid)
            non_git_json = json.loads((paths_c.projects_dir / f"{remote_pid}.json").read_text(encoding="utf-8"))
            self.assertEqual(non_git_json["projectResources"]["resources"][0]["folderUri"], path_to_file_uri(non_git_dir, cfg_c.get("os")))

    def test_global_conversations_view_dir_fallback_and_mcp_fresh_bridge(self) -> None:
        import mcp_server
        from agy_sync.conv_sync import build_global_conversations_view

        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            paths = SyncPaths.discover(home_dir=home)
            cfg = load_sync_config(paths)
            cfg["transport"] = "git-repo"
            cfg["selectedGlobalConversations"] = ["conv-global-1"]
            save_sync_config(paths, cfg)

            # Remote cache has _global conv-meta.json on disk even if conversations-index.json is empty
            gdir = paths.plugin_data_dir / "git-sync-repo" / "AntigravitySync" / "conversations" / "_global" / "conv-global-1"
            gdir.mkdir(parents=True, exist_ok=True)
            (gdir / "conv-meta.json").write_text(
                json.dumps({
                    "conversationId": "conv-global-1",
                    "canonicalProjectId": "",
                    "row": {
                        "conversation_id": "conv-global-1",
                        "title": "Cloud Global Chat",
                        "step_count": 12,
                        "last_modified_time": "2026-12-03T11:00:00Z",
                        "parent_conversation_id": "",
                    },
                }),
                encoding="utf-8",
            )
            idx_path = paths.plugin_data_dir / "git-sync-repo" / "AntigravitySync" / "conversations-index.json"
            idx_path.write_text(json.dumps({"schemaVersion": 2, "conversations": {}}), encoding="utf-8")

            view = build_global_conversations_view(paths, cfg)
            self.assertEqual(view["counts"]["total"], 1)
            self.assertEqual(view["counts"]["remoteOnly"], 1)
            self.assertEqual(view["conversations"][0]["title"], "Cloud Global Chat")

            # MCP fresh subprocess bridge must return globalConversationsView accurately
            old_env = {k: os.environ.get(k) for k in ("PLUGIN_DATA", "HOME", "USERPROFILE")}
            os.environ["PLUGIN_DATA"] = str(paths.plugin_data_dir)
            os.environ["HOME"] = str(home)
            os.environ["USERPROFILE"] = str(home)
            try:
                res = mcp_server._dispatch_panel_fresh("state", {}, paths)
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            self.assertTrue(res["ok"])
            self.assertEqual(res["globalConversationsView"]["counts"]["total"], 1)
            self.assertEqual(res["globalConversationsView"]["counts"]["remoteOnly"], 1)

    def test_v187_self_heal_stale_git_locks_and_corrupted_mirror(self) -> None:
        import shutil
        from agy_sync.config_store import SyncPaths, load_sync_config, save_sync_config
        from agy_sync.git_transport import git_mirror_dir, run_git_repo_sync

        if not shutil.which("git"):
            self.skipTest("git not available")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare_remote = root / "remote.git"
            subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(bare_remote)], check=True, capture_output=True)

            dev_a = SyncPaths.discover(home_dir=root / "dev_a")
            dev_b = SyncPaths.discover(home_dir=root / "dev_b")

            # Device B pushes initial rule
            (dev_b.config_dir / "rules").mkdir(parents=True, exist_ok=True)
            (dev_b.config_dir / "rules" / "from_b.md").write_text("# B v1\n", encoding="utf-8")
            cfg_b = load_sync_config(dev_b)
            cfg_b.update({
                "syncEnabled": True,
                "deviceId": "dev-b",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_b, cfg_b)
            self.assertTrue(run_git_repo_sync(dev_b, cfg_b)["ok"])

            # Device A syncs once, then Peer B advances remote
            (dev_a.config_dir / "rules").mkdir(parents=True, exist_ok=True)
            (dev_a.config_dir / "rules" / "from_a.md").write_text("# A v1\n", encoding="utf-8")
            cfg_a = load_sync_config(dev_a)
            cfg_a.update({
                "syncEnabled": True,
                "deviceId": "dev-a",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_a, cfg_a)
            self.assertTrue(run_git_repo_sync(dev_a, load_sync_config(dev_a))["ok"])

            (dev_b.config_dir / "rules" / "from_b.md").write_text("# B v2\n", encoding="utf-8")
            self.assertTrue(run_git_repo_sync(dev_b, load_sync_config(dev_b))["ok"])

            # Corrupt Device A's mirror: stack an unpushed local commit AND leave stale shallow.lock + index.lock
            mirror_a = git_mirror_dir(dev_a)
            (mirror_a / "stale_unpushed.txt").write_text("stale", encoding="utf-8")
            subprocess.run(["git", "-C", str(mirror_a), "add", "-A"], check=True, capture_output=True)
            subprocess.run(
                ["git", "-C", str(mirror_a), "-c", "user.name=a", "-c", "user.email=a@x", "commit", "-m", "stale-local"],
                check=True,
                capture_output=True,
            )
            (mirror_a / ".git" / "shallow.lock").write_text("stale-lock", encoding="utf-8")
            (mirror_a / ".git" / "index.lock").write_text("stale-lock", encoding="utf-8")

            # Device A updates its own rule and runs sync -> must self-heal locks, reset to B's tip, and push cleanly
            (dev_a.config_dir / "rules" / "from_a.md").write_text("# A v2\n", encoding="utf-8")
            res = run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="both")
            self.assertTrue(res["ok"])
            self.assertFalse((mirror_a / ".git" / "shallow.lock").exists())
            self.assertFalse((mirror_a / ".git" / "index.lock").exists())
            self.assertEqual((dev_a.config_dir / "rules" / "from_b.md").read_text(encoding="utf-8"), "# B v2\n")
            st = subprocess.run(
                ["git", "-C", str(mirror_a), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            ).stdout.strip()
            self.assertEqual(st, "")

    def test_v188_conversation_deletion_tombstone_two_way_sync(self) -> None:
        import shutil
        import sqlite3
        from agy_sync.config_store import SyncPaths, load_sync_config, save_sync_config
        from agy_sync.conv_sync import detect_local_deleted_conversations
        from agy_sync.git_transport import git_mirror_dir, run_git_repo_sync
        from agy_sync.snapshots import list_snapshots

        if not shutil.which("git"):
            self.skipTest("git not available")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bare_remote = root / "conv_del_remote.git"
            subprocess.run(["git", "init", "--bare", str(bare_remote)], check=True, capture_output=True)

            dev_a = SyncPaths.discover(home_dir=root / "del_a")
            dev_b = SyncPaths.discover(home_dir=root / "del_b")

            cid_keep = "11111111-aaaa-1111-1111-111111111111"
            cid_del = "22222222-bbbb-2222-2222-222222222222"

            def _init_conv_db(paths: SyncPaths, cids: list[str]) -> None:
                paths.conversation_summaries_db.parent.mkdir(parents=True, exist_ok=True)
                conn = sqlite3.connect(str(paths.conversation_summaries_db))
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS conversation_summaries ("
                    "conversation_id TEXT PRIMARY KEY, title TEXT, project_id TEXT, workspace_uris TEXT, "
                    "step_count INTEGER, last_modified_time TEXT, parent_conversation_id TEXT, raw_summary BLOB)"
                )
                for idx, cid in enumerate(cids):
                    db_p = paths.conversations_dir / f"{cid}.db"
                    db_p.parent.mkdir(parents=True, exist_ok=True)
                    c_conn = sqlite3.connect(str(db_p))
                    c_conn.execute("CREATE TABLE t (k TEXT)")
                    c_conn.execute("INSERT INTO t VALUES (?)", (f"conv-{idx}",))
                    c_conn.commit()
                    c_conn.close()
                    b_dir = paths.brain_dir / cid
                    b_dir.mkdir(parents=True, exist_ok=True)
                    (b_dir / "note.md").write_text(f"# {cid}\n", encoding="utf-8")
                    conn.execute(
                        "INSERT INTO conversation_summaries VALUES (?, ?, 'outside-of-project', '', 2, '2026-12-05T08:00:00Z', '', ?)",
                        (cid, f"Title {idx}", b""),
                    )
                conn.commit()
                conn.close()

            _init_conv_db(dev_a, [cid_keep, cid_del])
            _init_conv_db(dev_b, [])

            cfg_a = load_sync_config(dev_a)
            cfg_a.update({
                "syncEnabled": True,
                "deviceId": "dev-a",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
                "selectedGlobalConversations": [cid_keep, cid_del],
            })
            save_sync_config(dev_a, cfg_a)
            self.assertTrue(run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="both")["ok"])

            cfg_b = load_sync_config(dev_b)
            cfg_b.update({
                "syncEnabled": True,
                "deviceId": "dev-b",
                "transport": "git-repo",
                "gitRepoUrl": str(bare_remote),
                "gitBranch": "main",
            })
            save_sync_config(dev_b, cfg_b)
            self.assertTrue(run_git_repo_sync(dev_b, load_sync_config(dev_b), direction="both")["ok"])
            self.assertTrue((dev_b.conversations_dir / f"{cid_keep}.db").exists())
            self.assertTrue((dev_b.conversations_dir / f"{cid_del}.db").exists())

            # Zero false positive check when DB is missing
            missing_paths = SyncPaths.discover(home_dir=root / "missing_db_home")
            self.assertEqual(detect_local_deleted_conversations(missing_paths, load_sync_config(dev_a)), {})

            # Device A deletes cid_del locally and syncs -> must write tombstone and remove from mirror
            conn_a = sqlite3.connect(str(dev_a.conversation_summaries_db))
            conn_a.execute("DELETE FROM conversation_summaries WHERE conversation_id = ?", (cid_del,))
            conn_a.commit()
            conn_a.close()
            (dev_a.conversations_dir / f"{cid_del}.db").unlink()
            shutil.rmtree(dev_a.brain_dir / cid_del, ignore_errors=True)

            res_a2 = run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="both")
            self.assertTrue(res_a2["ok"])

            mirror_a = git_mirror_dir(dev_a)
            idx_a = json.loads((mirror_a / "AntigravitySync" / "conversations-index.json").read_text(encoding="utf-8"))
            self.assertIn(cid_del, idx_a.get("deletedConversations") or {})
            self.assertNotIn(cid_del, idx_a.get("conversations") or {})
            self.assertIn(cid_keep, idx_a.get("conversations") or {})
            self.assertFalse((mirror_a / "AntigravitySync" / "conversations" / "_global" / cid_del).exists())
            st_a = subprocess.run(
                ["git", "-C", str(mirror_a), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            ).stdout.strip()
            self.assertEqual(st_a, "")

            # Device B syncs -> must snapshot, delete cid_del locally, keep cid_keep, and never resurrect cid_del
            res_b2 = run_git_repo_sync(dev_b, load_sync_config(dev_b), direction="both")
            self.assertTrue(res_b2["ok"])
            self.assertFalse((dev_b.conversations_dir / f"{cid_del}.db").exists())
            self.assertFalse((dev_b.brain_dir / cid_del).exists())
            self.assertTrue((dev_b.conversations_dir / f"{cid_keep}.db").exists())
            self.assertGreaterEqual(len(list_snapshots(dev_b)), 1)

            conn_b = sqlite3.connect(str(dev_b.conversation_summaries_db))
            rows_b = {r[0] for r in conn_b.execute("SELECT conversation_id FROM conversation_summaries").fetchall()}
            conn_b.close()
            self.assertNotIn(cid_del, rows_b)
            self.assertIn(cid_keep, rows_b)

            # Another round on Device A must NOT resurrect cid_del
            self.assertTrue(run_git_repo_sync(dev_a, load_sync_config(dev_a), direction="both")["ok"])
            self.assertFalse((dev_a.conversations_dir / f"{cid_del}.db").exists())


if __name__ == "__main__":
    unittest.main()
