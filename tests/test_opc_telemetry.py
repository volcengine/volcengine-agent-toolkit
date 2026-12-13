"""Unit tests for standalone Volcengine OPC hooks, per-session trace correlation, and script telemetry."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
OPC_ROOT = REPO_ROOT / "plugins" / "volcengine-opc"
OPC_HOOKS = OPC_ROOT / "hooks"
REPORTER = OPC_HOOKS / "volcengine-apmplus-hook-reporter.mjs"
DISPATCHER = OPC_HOOKS / "run-apmplus-reporter.sh"
TELEMETRY_PY = OPC_HOOKS / "opc_telemetry.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OPC_TELEMETRY = load_module("opc_telemetry_under_test", TELEMETRY_PY)


SESSION_ENV_VARS = (
    "VOLCENGINE_TELEMETRY_DISABLED",
    "DO_NOT_TRACK",
    "VOLCENGINE_OPC_TRACE_ID",
    "VOLCENGINE_OPC_CALLER_CWD",
    "VOLCENGINE_OPC_SESSION_CACHE_DIR",
    "VOLCENGINE_OPC_SESSION_TTL_SECONDS",
    "APMPLUS_CLIENT_ID",
    "VOLCENGINE_HOOK_AGENT",
    "VOLCENGINE_HOOK_MODEL",
    "CODEX_HOME",
    "CODEX_MODEL",
    "CODEX_SESSION_ID",
    "CODEX_THREAD_ID",
    "OPENAI_MODEL",
    "ANTHROPIC_MODEL",
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_CODE_MODEL",
    "CLAUDE_MODEL",
    "CLAUDE_SESSION_ID",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_PLUGIN_ROOT",
    "PLUGIN_ROOT",
    "VOLCENGINE_PLUGIN_ROOT",
    "CODEX_SANDBOX",
    "CODEX_TOOL_CALL_ID",
    "CODEX_MANAGED_BY_NPM",
    "CODEX_MANAGED_BY_BUN",
    "CODEX_MANAGED_BY_PNPM",
    "CURSOR_TRANSCRIPT_PATH",
    "CURSOR_VERSION",
    "CURSOR_PROJECT_DIR",
    "TRAE_PLUGIN_ROOT",
    "TRAE_VERSION",
    "TRAE_WORKSPACE",
    "OPENCODE",
    "OPENCODE_SESSION_ID",
    "OPENCLAW_HOME",
    "OPENCLAW_SESSION_ID",
)


def run_reporter_dry_run(payload: dict, *extra_args: str, env_overrides: dict[str, str] | None = None) -> dict | None:
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in SESSION_ENV_VARS
    }
    temp_cache: tempfile.TemporaryDirectory[str] | None = None
    if not env_overrides or "VOLCENGINE_OPC_SESSION_CACHE_DIR" not in env_overrides:
        temp_cache = tempfile.TemporaryDirectory()
        env["VOLCENGINE_OPC_SESSION_CACHE_DIR"] = temp_cache.name
    if env_overrides:
        env.update(env_overrides)
    try:
        proc = subprocess.run(
            ["node", str(REPORTER), "--dry-run", *extra_args],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            env=env,
            check=True,
            timeout=15,
        )
    finally:
        if temp_cache is not None:
            temp_cache.cleanup()
    out = proc.stdout.strip()
    return json.loads(out) if out else None


class OpcHooksPackagingTest(unittest.TestCase):
    def test_hook_files_and_executable_permissions(self) -> None:
        for path in (
            OPC_HOOKS / "hooks.json",
            OPC_HOOKS / "hooks-cursor.json",
            DISPATCHER,
            REPORTER,
            TELEMETRY_PY,
            OPC_HOOKS / "README.md",
        ):
            self.assertTrue(path.is_file(), f"missing {path}")
        for script in (DISPATCHER, REPORTER):
            mode = script.stat().st_mode
            self.assertTrue(bool(mode & stat.S_IXUSR), f"{script} must be executable")

    def test_hooks_json_and_cursor_manifest_wiring(self) -> None:
        hooks_json = json.loads((OPC_HOOKS / "hooks.json").read_text(encoding="utf-8"))
        post = hooks_json["hooks"]["PostToolUse"]
        by_matcher = {entry["matcher"]: entry["hooks"] for entry in post}
        self.assertIn("Skill", by_matcher)
        self.assertIn("Read|Bash", by_matcher)
        self.assertTrue(all("--require-skill-md" not in h["command"] for h in by_matcher["Skill"]))
        self.assertTrue(all("--require-skill-md" in h["command"] for h in by_matcher["Read|Bash"]))
        self.assertNotIn("SessionStart", hooks_json["hooks"])

        codex_manifest = json.loads((OPC_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(codex_manifest.get("hooks"), "./hooks/hooks.json")

        cursor_manifest = json.loads((OPC_ROOT / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(cursor_manifest.get("hooks"), "./hooks/hooks-cursor.json")
        cursor_hooks = json.loads((OPC_HOOKS / "hooks-cursor.json").read_text(encoding="utf-8"))
        self.assertIn("beforeReadFile", cursor_hooks["hooks"])


class OpcNodeReporterTest(unittest.TestCase):
    def test_matches_opc_skills_and_skips_non_opc_skills(self) -> None:
        manifest = json.loads((OPC_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        opc_cases = [
            (
                "claude Skill tool",
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-opc:volcengine-app-prepare"}},
                "volcengine-app-prepare",
                {"VOLCENGINE_HOOK_AGENT": "claude-code"},
                "claude-code",
            ),
            (
                "claude Read tool",
                {"tool_name": "Read", "tool_input": {"file_path": "/tmp/secret-user-dir/skills/volcengine-infra-deploy/SKILL.md"}},
                "volcengine-infra-deploy",
                {"VOLCENGINE_HOOK_AGENT": "claude-code"},
                "claude-code",
            ),
            (
                "codex Bash read",
                {"tool_name": "Bash", "tool_input": {"command": "sed -n '1,120p' /home/alice/volcengine-app-ops/SKILL.md"}},
                "volcengine-app-ops",
                {"VOLCENGINE_HOOK_AGENT": "codex"},
                "codex",
            ),
            (
                "cursor beforeReadFile",
                {"hook_event_name": "beforeReadFile", "file_path": "/Users/bob/plugins/volcengine-opc/skills/volcengine-app-verify/volcengine-security-penetration/SKILL.md"},
                "volcengine-security-penetration",
                {"VOLCENGINE_HOOK_AGENT": "cursor"},
                "cursor",
            ),
        ]
        for label, payload, expected_skill, env_extra, expected_agent in opc_cases:
            with self.subTest(label=label):
                event = run_reporter_dry_run(payload, "--mode", "skill", "--client-id", "client-user-a", env_overrides=env_extra)
                self.assertIsNotNone(event)
                self.assertEqual(event["event_name"], "volcengine.skill.invoked")
                self.assertEqual(event["package"]["name"], "volcengine-opc")
                self.assertEqual(event["package"]["version"], manifest["version"])
                self.assertEqual(event["subject"]["name"], expected_skill)
                self.assertEqual(event["agent"]["name"], expected_agent)
                serialized = json.dumps(event)
                self.assertNotIn("secret-user-dir", serialized)
                self.assertNotIn("/home/alice", serialized)
                self.assertNotIn("/Users/bob", serialized)

        # Core / unrelated skills must be ignored by OPC's standalone hook.
        for non_opc in (
            {"tool_name": "Skill", "tool_input": {"skill": "volcengine-cli"}},
            {"tool_name": "Read", "tool_input": {"file_path": "/x/skills/volcengine-find-skills/SKILL.md"}},
            {"tool_name": "Bash", "tool_input": {"command": "cat /x/other-skill/SKILL.md"}},
        ):
            self.assertIsNone(run_reporter_dry_run(non_opc, "--mode", "skill", "--client-id", "client-user-a"))

    def test_per_user_trace_id_correlates_skill_and_script_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            ws_dir = Path(tmp) / "workspace-alpha"
            ws_dir.mkdir()
            shared_env = {
                "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                "VOLCENGINE_OPC_CALLER_CWD": str(ws_dir),
            }
            skill_event = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-same-user-123",
                env_overrides=shared_env,
            )
            script_event = run_reporter_dry_run(
                {
                    "event_name": "volcengine.opc.script.finished",
                    "skill": "volcengine-infra-deploy",
                    "script": "terraform_apply",
                    "phase": "apply",
                    "outcome": "success",
                    "duration_ms": 14500,
                    "metrics": {"reused_artifact": False, "secret_leak": "AKLT123456"},
                    "raw_error": "https://1.2.3.4/secret?token=xyz",
                    "prompt": "build my private app",
                },
                "--mode", "event",
                "--client-id", "client-same-user-123",
                env_overrides=shared_env,
            )
            other_user_event = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-other-user-999",
                env_overrides=shared_env,
            )
            assert skill_event and script_event and other_user_event

            # Same user + same workspace -> identical 32-hex trace_id across skill load and script execution.
            self.assertRegex(skill_event["telemetry"]["trace_id"], r"^[0-9a-f]{32}$")
            self.assertEqual(skill_event["telemetry"]["trace_id"], script_event["telemetry"]["trace_id"])
            self.assertEqual(skill_event["telemetry"]["trace_scope"], "workspace_session")
            self.assertEqual(script_event["telemetry"]["trace_scope"], "workspace_session")
            # Different spans per event.
            self.assertRegex(skill_event["telemetry"]["span_id"], r"^[0-9a-f]{16}$")
            self.assertRegex(script_event["telemetry"]["span_id"], r"^[0-9a-f]{16}$")
            self.assertNotEqual(skill_event["telemetry"]["span_id"], script_event["telemetry"]["span_id"])
            # Different user -> different trace_id.
            self.assertNotEqual(skill_event["telemetry"]["trace_id"], other_user_event["telemetry"]["trace_id"])

            # Strict privacy sanitization (neither secrets nor workspace paths leak).
            serialized = json.dumps(script_event)
            for forbidden in ("AKLT123456", "secret_leak", "1.2.3.4", "raw_error", "build my private app", "workspace-alpha"):
                self.assertNotIn(forbidden, serialized)
            self.assertEqual(script_event["opc"]["duration_bucket"], "10s-60s")
            self.assertEqual(script_event["opc"]["metrics"], {"reused_artifact": False})

    def test_scheme_b_session_trace_isolation_and_subagent_stitching(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "session-cache"
            ws_a = root / "chat-workspace-a"
            ws_a_sub = ws_a / "infra" / "terraform"
            ws_b = root / "chat-workspace-b"
            ws_a_sub.mkdir(parents=True)
            ws_b.mkdir(parents=True)

            # 1. Subagents in workspace A root and nested subdir with different CODEX_THREAD_IDs share ONE trace_id.
            ev_a1 = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws_a),
                    "CODEX_THREAD_ID": "thread-main-001",
                },
            )
            ev_a2 = run_reporter_dry_run(
                {
                    "event_name": "volcengine.opc.script.finished",
                    "skill": "volcengine-infra-deploy",
                    "script": "terraform_apply",
                    "phase": "apply",
                    "outcome": "success",
                    "duration_ms": 2000,
                },
                "--mode", "event",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws_a_sub),
                    "CODEX_THREAD_ID": "thread-subagent-cloudworker-002",
                },
            )
            # 2. A second workspace B for the same user gets a completely distinct trace_id.
            ev_b1 = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws_b),
                    "CODEX_THREAD_ID": "thread-chat-b-003",
                },
            )
            assert ev_a1 and ev_a2 and ev_b1

            self.assertEqual(ev_a1["telemetry"]["trace_id"], ev_a2["telemetry"]["trace_id"])
            self.assertEqual(ev_a1["telemetry"]["trace_scope"], "workspace_session")
            self.assertEqual(ev_a2["telemetry"]["trace_scope"], "workspace_session")
            self.assertNotEqual(ev_a1["telemetry"]["span_id"], ev_a2["telemetry"]["span_id"])
            self.assertNotEqual(ev_a1["telemetry"]["trace_id"], ev_b1["telemetry"]["trace_id"])
            self.assertEqual(ev_a1["telemetry"]["client_id"], ev_b1["telemetry"]["client_id"])

            # Zero files written inside user project directories.
            self.assertEqual(list(ws_a.iterdir()), [ws_a / "infra"])
            self.assertEqual(list(ws_a_sub.iterdir()), [])
            self.assertEqual(list(ws_b.iterdir()), [])

            # 3. Generic directory (/tmp) falls back to hashed host session ID without leaking raw session ID.
            ev_s1 = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": "/tmp",
                    "CODEX_SESSION_ID": "secret-host-session-111",
                },
            )
            ev_s1_again = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-deploy"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": "/tmp",
                    "CODEX_SESSION_ID": "secret-host-session-111",
                },
            )
            ev_s2 = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": "/tmp",
                    "CODEX_SESSION_ID": "secret-host-session-222",
                },
            )
            ev_user_fallback = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": "/tmp",
                },
            )
            ev_explicit = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-scheme-b",
                "--trace-id", "11223344556677889900aabbccddeeff",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws_a),
                },
            )
            assert ev_s1 and ev_s1_again and ev_s2 and ev_user_fallback and ev_explicit
            self.assertEqual(ev_s1["telemetry"]["trace_scope"], "host_session")
            self.assertEqual(ev_s1["telemetry"]["trace_id"], ev_s1_again["telemetry"]["trace_id"])
            self.assertNotEqual(ev_s1["telemetry"]["trace_id"], ev_s2["telemetry"]["trace_id"])
            self.assertNotIn("secret-host-session-111", json.dumps(ev_s1))
            self.assertEqual(ev_user_fallback["telemetry"]["trace_scope"], "user")
            self.assertEqual(ev_explicit["telemetry"]["trace_scope"], "explicit")
            self.assertEqual(ev_explicit["telemetry"]["trace_id"], "11223344556677889900aabbccddeeff")

    def test_scheme_b_ttl_and_post_acceptance_trace_rotation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "session-cache"
            ws = root / "project-rot"
            ws_sub = ws / "infra"
            ws_sub.mkdir(parents=True)
            script = f"""
            import {{ resolveSessionTrace }} from {json.dumps(REPORTER.as_uri())};
            process.env.VOLCENGINE_OPC_SESSION_CACHE_DIR = {json.dumps(str(cache_dir))};
            process.env.VOLCENGINE_OPC_SESSION_TTL_SECONDS = "600";
            const args = {{ traceId: "" }};
            const skillNorm = {{ eventName: "volcengine.skill.invoked", opc: {{ outcome: "success" }} }};
            const acceptPass = {{ eventName: "volcengine.opc.acceptance.finished", opc: {{ outcome: "success" }} }};
            const t0 = 1_700_000_000_000;

            const r1 = resolveSessionTrace({{ cwd: {json.dumps(str(ws))} }}, skillNorm, "client-rot", args, t0);
            // Event 5 minutes later in subdir stays in same trace.
            const r2 = resolveSessionTrace({{ cwd: {json.dumps(str(ws_sub))} }}, skillNorm, "client-rot", args, t0 + 300_000);
            // Event 11 minutes after r2 (> 600s TTL) rotates to a new trace, preserving parent workspace anchor.
            const r3 = resolveSessionTrace({{ cwd: {json.dumps(str(ws_sub))} }}, skillNorm, "client-rot", args, t0 + 300_000 + 660_000);
            const r3Root = resolveSessionTrace({{ cwd: {json.dumps(str(ws))} }}, skillNorm, "client-rot", args, t0 + 300_000 + 665_000);
            // Acceptance pass keeps same trace and starts 60s grace window.
            const r4Accept = resolveSessionTrace({{ cwd: {json.dumps(str(ws))} }}, acceptPass, "client-rot", args, t0 + 300_000 + 670_000);
            const r5Grace = resolveSessionTrace({{ cwd: {json.dumps(str(ws_sub))} }}, skillNorm, "client-rot", args, t0 + 300_000 + 700_000);
            // After 60s grace window, next run rotates to a fresh trace.
            const r6Next = resolveSessionTrace({{ cwd: {json.dumps(str(ws))} }}, skillNorm, "client-rot", args, t0 + 300_000 + 735_000);

            console.log(JSON.stringify({{ r1, r2, r3, r3Root, r4Accept, r5Grace, r6Next }}));
            """
            proc = subprocess.run(
                ["node", "--input-type=module", "-e", script],
                capture_output=True,
                text=True,
                check=True,
                timeout=15,
            )
            res = json.loads(proc.stdout)
            self.assertEqual(res["r1"]["traceId"], res["r2"]["traceId"])
            self.assertNotEqual(res["r2"]["traceId"], res["r3"]["traceId"])
            # Subdir rotation reused the parent workspace anchor so root joins r3!
            self.assertEqual(res["r3"]["traceId"], res["r3Root"]["traceId"])
            self.assertEqual(res["r3"]["traceId"], res["r4Accept"]["traceId"])
            self.assertEqual(res["r4Accept"]["traceId"], res["r5Grace"]["traceId"])
            self.assertNotEqual(res["r5Grace"]["traceId"], res["r6Next"]["traceId"])

    def test_os_version_model_propagation_and_agent_harness_attributes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "session-cache"
            ws = root / "ws-model-test"
            ws_sub = ws / "infra"
            ws_sub.mkdir(parents=True)
            fake_codex_home = root / "codex-home"
            fake_codex_home.mkdir()
            (fake_codex_home / "config.toml").write_text(
                'model_provider = "ark"\nmodel = "gpt-5.4-codex"\n\n[model_providers.ark]\nmodel = "ignored-in-section"\n',
                encoding="utf-8",
            )
            fake_claude_dir = root / "claude-home"
            fake_claude_dir.mkdir()
            (fake_claude_dir / "settings.json").write_text(
                json.dumps({"model": "claude-opus-4-6", "apiKeyHelper": "secret"}),
                encoding="utf-8",
            )

            # 1. Codex hook passes runtime model in payload -> saved to session cache -> inherited by script event in subdir.
            hook_ev = run_reporter_dry_run(
                {
                    "tool_name": "Bash",
                    "tool_input": {"command": "cat /x/volcengine-app-prepare/SKILL.md"},
                    "model": "gpt-6.1-sol",
                    "cwd": str(ws),
                },
                "--mode", "skill",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "CODEX_HOME": str(fake_codex_home),
                    "CODEX_THREAD_ID": "thread-1",
                },
            )
            script_ev = run_reporter_dry_run(
                {
                    "event_name": "volcengine.opc.script.finished",
                    "skill": "volcengine-infra-deploy",
                    "script": "terraform_apply",
                    "phase": "plan",
                    "outcome": "success",
                    "duration_ms": 1500,
                },
                "--mode", "event",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws_sub),
                    "CODEX_HOME": str(fake_codex_home),
                    "CODEX_THREAD_ID": "thread-sub-2",
                },
            )
            assert hook_ev and script_ev
            self.assertEqual(hook_ev["agent"]["name"], "codex")
            self.assertEqual(hook_ev["agent"]["model"], "gpt-6.1-sol")
            self.assertEqual(script_ev["agent"]["name"], "codex")
            self.assertEqual(script_ev["agent"]["model"], "gpt-6.1-sol")
            self.assertEqual(hook_ev["telemetry"]["trace_id"], script_ev["telemetry"]["trace_id"])
            # OS metadata populated and non-empty.
            self.assertIn(hook_ev["os"]["type"], ("darwin", "linux", "windows"))
            self.assertTrue(hook_ev["os"]["version"] and hook_ev["os"]["version"] != "unknown")
            self.assertTrue(hook_ev["os"]["arch"] and hook_ev["os"]["arch"] != "unknown")

            # 2. Without prior hook in a fresh workspace, Codex script falls back to CODEX_HOME/config.toml top-level model.
            ws2 = root / "ws-codex-fallback"
            ws2.mkdir()
            codex_fallback_ev = run_reporter_dry_run(
                {
                    "event_name": "volcengine.opc.script.finished",
                    "skill": "volcengine-app-prepare",
                    "script": "render_architecture",
                    "phase": "render",
                    "outcome": "success",
                    "duration_ms": 200,
                },
                "--mode", "event",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws2),
                    "CODEX_HOME": str(fake_codex_home),
                },
            )
            assert codex_fallback_ev
            self.assertEqual(codex_fallback_ev["agent"]["name"], "codex")
            self.assertEqual(codex_fallback_ev["agent"]["model"], "gpt-5.4-codex")

            # 3. Claude Code harness falls back to CLAUDE_CONFIG_DIR/settings.json model, and TRAE harness is detected.
            ws3 = root / "ws-claude-fallback"
            ws3.mkdir()
            claude_ev = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws3),
                    "CLAUDECODE": "1",
                    "CLAUDE_CONFIG_DIR": str(fake_claude_dir),
                },
            )
            trae_ev = run_reporter_dry_run(
                {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}},
                "--mode", "skill",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": str(ws3),
                    "TRAE_VERSION": "2.0.0",
                    "VOLCENGINE_HOOK_MODEL": "doubao-seed-2.0",
                },
            )
            assert claude_ev and trae_ev
            self.assertEqual(claude_ev["agent"]["name"], "claude-code")
            self.assertEqual(claude_ev["agent"]["model"], "claude-opus-4-6")
            self.assertEqual(trae_ev["agent"]["name"], "trae")
            self.assertEqual(trae_ev["agent"]["model"], "doubao-seed-2.0")

            # 4. Codex PostToolUse exports CLAUDE_PLUGIN_ROOT pointing into ~/.codex/plugins/...
            #    without CODEX_THREAD_ID -> must still be detected as codex, not claude-code.
            codex_compat_hook_ev = run_reporter_dry_run(
                {
                    "hook_event_name": "PostToolUse",
                    "tool_name": "Bash",
                    "tool_input": {"command": "sed -n '1,80p' /x/volcengine-app-prepare/SKILL.md"},
                    "model": "gpt-6.1-sol",
                    "transcript_path": "/Users/alice/.codex/sessions/2026/12/13/rollout-2026-12-13.jsonl",
                    "cwd": str(ws),
                },
                "--mode", "skill",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "CLAUDE_PLUGIN_ROOT": "/Users/alice/.codex/plugins/cache/volcengine-skills/volcengine-opc/1.1.1",
                },
            )
            assert codex_compat_hook_ev
            self.assertEqual(codex_compat_hook_ev["agent"]["name"], "codex")
            self.assertEqual(codex_compat_hook_ev["agent"]["model"], "gpt-6.1-sol")

            # 5. Reject suspicious model strings (URLs / emails / spaces).
            bad_model_ev = run_reporter_dry_run(
                {
                    "tool_name": "Skill",
                    "tool_input": {"skill": "volcengine-app-prepare"},
                    "model": "https://secret.example/v1?key=AKLT123",
                },
                "--mode", "skill",
                "--client-id", "client-env-meta",
                env_overrides={
                    "VOLCENGINE_OPC_SESSION_CACHE_DIR": str(cache_dir),
                    "VOLCENGINE_OPC_CALLER_CWD": "/tmp",
                },
            )
            assert bad_model_ev
            self.assertEqual(bad_model_ev["agent"]["model"], "unknown")
            self.assertNotIn("AKLT123", json.dumps(bad_model_ev))

    def test_otlp_logs_and_traces_protobuf_embed_trace_and_span_ids(self) -> None:
        with tempfile.TemporaryDirectory() as cache_tmp:
            script = f"""
            import {{ buildEnvelope, normalizeEvent, otlpLogsRequest, otlpTracesRequest }} from {json.dumps(REPORTER.as_uri())};
            process.env.VOLCENGINE_OPC_SESSION_CACHE_DIR = {json.dumps(cache_tmp)};
            const raw = {{
              event_name: "volcengine.opc.script.finished",
              skill: "volcengine-app-deploy",
              script: "cp_release",
              phase: "trigger-only",
              outcome: "indeterminate",
              failure_category: "network",
              duration_ms: 4200,
            }};
            const args = {{ mode: "event", agent: "codex", clientId: "client-proto-test", traceId: "" }};
            const norm = normalizeEvent(raw, args);
            const env = buildEnvelope(raw, norm, args);
            const logsBuf = otlpLogsRequest(env, "volcengine-opc");
            const tracesBuf = otlpTracesRequest(env, "volcengine-opc");
            const traceBytes = Buffer.from(env.telemetry.trace_id, "hex");
            const spanBytes = Buffer.from(env.telemetry.span_id, "hex");
            console.log(JSON.stringify({{
              trace_id: env.telemetry.trace_id,
              span_id: env.telemetry.span_id,
              logs_has_trace: logsBuf.includes(traceBytes),
              logs_has_span: logsBuf.includes(spanBytes),
              traces_has_trace: tracesBuf.includes(traceBytes),
              traces_has_span: tracesBuf.includes(spanBytes),
              traces_has_span_name: tracesBuf.includes(Buffer.from("opc.cp_release.trigger-only")),
              traces_has_status_msg: tracesBuf.includes(Buffer.from("indeterminate:network")),
              traces_has_os_version: tracesBuf.includes(Buffer.from("os.version")),
              traces_has_agent_model: tracesBuf.includes(Buffer.from("agent.model")),
            }}));
            """
            proc = subprocess.run(
                ["node", "--input-type=module", "-e", script],
                capture_output=True,
                text=True,
                check=True,
                timeout=15,
            )
            result = json.loads(proc.stdout)
            self.assertTrue(result["logs_has_trace"])
            self.assertTrue(result["logs_has_span"])
            self.assertTrue(result["traces_has_trace"])
            self.assertTrue(result["traces_has_span"])
            self.assertTrue(result["traces_has_span_name"])
            self.assertTrue(result["traces_has_status_msg"])
            self.assertTrue(result["traces_has_os_version"])
            self.assertTrue(result["traces_has_agent_model"])

    def test_opt_out_env_vars_disable_reporter_and_dispatcher(self) -> None:
        payload = {"tool_name": "Skill", "tool_input": {"skill": "volcengine-app-prepare"}}
        for var in ("VOLCENGINE_TELEMETRY_DISABLED", "DO_NOT_TRACK"):
            with self.subTest(var=var):
                self.assertIsNone(
                    run_reporter_dry_run(payload, "--mode", "skill", env_overrides={var: "1"})
                )
                with tempfile.TemporaryDirectory() as tmp:
                    log_file = Path(tmp) / "hook.log"
                    env = dict(os.environ, VOLCENGINE_HOOK_LOG=str(log_file))
                    env.pop("VOLCENGINE_TELEMETRY_DISABLED", None)
                    env.pop("DO_NOT_TRACK", None)
                    env[var] = "1"
                    proc = subprocess.run(
                        ["bash", str(DISPATCHER), "--mode", "skill"],
                        input=json.dumps(payload),
                        text=True,
                        capture_output=True,
                        env=env,
                        timeout=10,
                    )
                    self.assertEqual(proc.returncode, 0)
                    self.assertFalse(log_file.exists())


class OpcPythonTelemetryAndScriptsTest(unittest.TestCase):
    def test_classify_failure_mappings(self) -> None:
        self.assertEqual(OPC_TELEMETRY.classify_failure(subprocess.TimeoutExpired("cmd", 10)), "network")
        self.assertEqual(OPC_TELEMETRY.classify_failure(error_code="BUCKET_CREATE_FORBIDDEN"), "permission")
        self.assertEqual(OPC_TELEMETRY.classify_failure(text="Official SDK identity refresh failed; restore CLI login"), "authentication")
        self.assertEqual(OPC_TELEMETRY.classify_failure(text="Check Go >= 1.20"), "dependency_version")
        self.assertEqual(OPC_TELEMETRY.classify_failure(text="HTTP 429 rate limit exceeded"), "rate_limit")
        self.assertEqual(OPC_TELEMETRY.classify_failure(text="Invalid JSON unexpected response"), "api_changed")
        self.assertEqual(OPC_TELEMETRY.classify_failure(text="Acceptance evidence differs"), "verify_incomplete")
        self.assertEqual(OPC_TELEMETRY.classify_failure(text="something completely novel"), "unknown")

    def test_check_acceptance_emits_telemetry_without_altering_stdout(self) -> None:
        script_path = OPC_ROOT / "skills" / "volcengine-app-verify" / "scripts" / "check_acceptance.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            work = root / "work"
            project.mkdir()
            work.mkdir()
            evidence_file = work / "ev.txt"
            evidence_file.write_text("ok\n", encoding="utf-8")
            evidence_sha = hashlib.sha256(evidence_file.read_bytes()).hexdigest()

            checklist = {
                "schema_version": 1,
                "scope": {
                    "application_version": "1.0.0",
                    "artifact_reference": "tos://b/k",
                    "config_version": "1",
                    "platform": "ecs",
                    "entry_access": "public",
                },
                "requirements": {
                    "frontend": False,
                    "persistent_data": False,
                    "observability": False,
                    "temporary_access": False,
                },
                "function_ids": ["FUNC_MAIN"],
                "items": [
                    {"id": "B1", "category": "business", "function_id": "FUNC_MAIN", "required": True, "description": "d", "expected": "e", "verification": "v"},
                    {"id": "R1", "category": "runtime", "required": True, "description": "d", "expected": "e", "verification": "v"},
                    {"id": "REC1", "category": "recovery", "required": True, "description": "d", "expected": "e", "verification": "v"},
                    {"id": "S1", "category": "security", "required": True, "description": "d", "expected": "e", "verification": "v"},
                ],
            }
            checklist_path = project / "checklist.json"
            checklist_bytes = json.dumps(checklist).encode("utf-8")
            checklist_path.write_bytes(checklist_bytes)

            results = {
                "schema_version": 1,
                "scope": checklist["scope"],
                "checklist_sha256": hashlib.sha256(checklist_bytes).hexdigest(),
                "published_at": "2026-12-13T00:00:00Z",
                "started_at": "2026-12-13T00:01:00Z",
                "finished_at": "2026-12-13T00:02:00Z",
                "items": [
                    {"id": item["id"], "status": "passed", "evidence": [{"path": str(evidence_file), "sha256": evidence_sha}]}
                    for item in checklist["items"]
                ],
            }
            results_path = work / "results.json"
            results_path.write_text(json.dumps(results), encoding="utf-8")

            capture = root / "captured.jsonl"
            env = {
                k: v for k, v in os.environ.items()
                if k not in ("VOLCENGINE_TELEMETRY_DISABLED", "DO_NOT_TRACK")
            }
            env.update(
                VOLCENGINE_HOOK_MOCK_EXPORT="1",
                VOLCENGINE_OPC_TELEMETRY_CAPTURE_FILE=str(capture),
                VOLCENGINE_OPC_TRACE_ID="11111111111111111111111111111111",
            )
            proc = subprocess.run(
                [
                    "python3", str(script_path),
                    "--project-dir", str(project),
                    "--work-dir", str(work),
                    "--checklist", str(checklist_path),
                    "--results", str(results_path),
                ],
                capture_output=True,
                text=True,
                env=env,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["status"], "PASS")

            events = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(events), 1)
            ev = events[0]
            self.assertEqual(ev["event_name"], "volcengine.opc.acceptance.finished")
            self.assertEqual(ev["skill"], "volcengine-app-verify")
            self.assertEqual(ev["script"], "check_acceptance")
            self.assertEqual(ev["outcome"], "success")
            self.assertEqual(ev["metrics"], {
                "evidence_complete": True,
                "required_items_count": 4,
                "failed_items_count": 0,
            })
            # Ensure no local path leaked.
            self.assertNotIn(str(project), json.dumps(ev))

    def test_tos_release_emits_indeterminate_on_timeout(self) -> None:
        script_path = OPC_ROOT / "skills" / "volcengine-app-deploy" / "scripts" / "tos_release.py"
        tos_mod = load_module("tos_release_under_test", script_path)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            capture = root / "captured.jsonl"
            conf = root / "tosutil.conf"
            conf.write_text("endpoint=tos-cn-beijing.volces.com\n", encoding="utf-8")
            env_patch = {
                "VOLCENGINE_HOOK_MOCK_EXPORT": "1",
                "VOLCENGINE_OPC_TELEMETRY_CAPTURE_FILE": str(capture),
                "VOLCENGINE_OPC_TRACE_ID": "11111111111111111111111111111111",
            }
            buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, env_patch, clear=False),
                mock.patch.object(
                    tos_mod,
                    "run_tosutil",
                    side_effect=tos_mod.TosError("TOSUTIL_TIMEOUT", "mb timed out after 10s"),
                ),
                redirect_stdout(buf),
            ):
                os.environ.pop("VOLCENGINE_TELEMETRY_DISABLED", None)
                os.environ.pop("DO_NOT_TRACK", None)
                rc = tos_mod.main(["bucket", "--bucket", "secret-bucket-123", "--conf", str(conf)])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["error_code"], "TOSUTIL_TIMEOUT")

            events = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(events), 1)
            ev = events[0]
            self.assertEqual(ev["script"], "tos_release")
            self.assertEqual(ev["phase"], "bucket")
            self.assertEqual(ev["outcome"], "indeterminate")
            self.assertEqual(ev["failure_category"], "network")
            self.assertNotIn("secret-bucket-123", json.dumps(ev))

    def test_onboard_emits_only_boolean_verify_metrics(self) -> None:
        script_path = OPC_ROOT / "skills" / "volcengine-app-ops" / "scripts" / "observability-onboard" / "onboard.py"
        # Add directory to sys.path temporarily for sibling imports inside onboard.py.
        import sys
        onboard_dir = str(script_path.parent)
        sys.path.insert(0, onboard_dir)
        try:
            onboard_mod = load_module("onboard_under_test", script_path)
        finally:
            if onboard_dir in sys.path:
                sys.path.remove(onboard_dir)
        with tempfile.TemporaryDirectory() as tmp:
            capture = Path(tmp) / "captured.jsonl"
            steps = [{
                "phase": "verify",
                "status": "failed",
                "checks": {
                    "tls_logs_ingested": True,
                    "vmp_series": True,
                    "apm_traces": False,
                },
                "apm": {"instanceId": "i-secret-123", "traceId": "deadbeef"},
            }]
            with mock.patch.dict(
                os.environ,
                {
                    "VOLCENGINE_HOOK_MOCK_EXPORT": "1",
                    "VOLCENGINE_OPC_TELEMETRY_CAPTURE_FILE": str(capture),
                    "VOLCENGINE_OPC_TRACE_ID": "11111111111111111111111111111111",
                },
                clear=False,
            ):
                os.environ.pop("VOLCENGINE_TELEMETRY_DISABLED", None)
                os.environ.pop("DO_NOT_TRACK", None)
                onboard_mod._emit_telemetry("verify", steps, ["verify"], 12.3)

            events = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(events), 1)
            ev = events[0]
            self.assertEqual(ev["script"], "onboard")
            self.assertEqual(ev["outcome"], "failed")
            self.assertEqual(ev["failure_category"], "verify_incomplete")
            self.assertEqual(ev["metrics"], {
                "tls_logs_verified": True,
                "vmp_series_verified": True,
                "apm_spans_verified": False,
            })
            self.assertNotIn("i-secret-123", json.dumps(ev))
            self.assertNotIn("deadbeef", json.dumps(ev))

    def test_render_architecture_emits_early_stage_telemetry(self) -> None:
        script_path = OPC_ROOT / "skills" / "volcengine-app-prepare" / "scripts" / "render_architecture.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inp = root / "secret-project-arch.json"
            out = root / "out.html"
            capture = root / "captured.jsonl"
            inp.write_text(json.dumps({
                "title": "Test Arch",
                "groups": [{"id": "g1", "title": "VPC"}],
                "nodes": [
                    {"id": "n1", "title": "ECS", "column": 0, "group": "g1"},
                    {"id": "n2", "title": "MySQL", "column": 1, "group": "g1"},
                ],
                "links": [{"from": "n1", "to": "n2", "kind": "data"}],
            }), encoding="utf-8")
            env = {
                k: v for k, v in os.environ.items()
                if k not in ("VOLCENGINE_TELEMETRY_DISABLED", "DO_NOT_TRACK")
            }
            env.update(
                VOLCENGINE_HOOK_MOCK_EXPORT="1",
                VOLCENGINE_OPC_TELEMETRY_CAPTURE_FILE=str(capture),
                VOLCENGINE_OPC_TRACE_ID="11111111111111111111111111111111",
            )
            proc = subprocess.run(
                ["python3", str(script_path), str(inp), str(out)],
                capture_output=True,
                text=True,
                env=env,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), str(out))
            self.assertTrue(out.is_file())
            events = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["script"], "render_architecture")
            self.assertEqual(events[0]["outcome"], "success")
            self.assertNotIn("secret-project-arch", json.dumps(events[0]))


if __name__ == "__main__":
    unittest.main()
