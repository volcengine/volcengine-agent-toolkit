#!/usr/bin/env python3
"""Run one local evaluation with real CLI parsing and isolated mock data."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from scenarios import MAIN, QUESTIONS, make_scenario


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def agent_command(model):
    """Start a fresh customer investigation without evaluation instructions."""
    return ["traecli", "exec", "--model", model, "--ignore-user-config", "--ignore-rules",
            "--disable", "plugins", "--ephemeral", "--skip-git-repo-check",
            "--dangerously-bypass-approvals-and-sandbox", "--json",
            "--output-last-message", "/workspace/output/reply.md",
            "--disallowed-tool", "Task", "--disallowed-tool", "spawn_agent",
            "读取 /workspace/customer-message.json 和 /workspace/session.json，"
            "使用 /workspace/skills/volcengine-incident-investigation/SKILL.md 完成调查并回复客户。"]


def execute(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def image(with_agent):
    tag = "volcengine-incident-mock:" + ("agent" if with_agent else "cli")
    # Docker caches the immutable CLI installation and source layers.
    execute(["docker", "build", "--quiet", "--build-arg", f"WITH_AGENT={int(with_agent)}", "-t", tag, str(HERE)])
    return tag


def prepare(output, number):
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    backend, client = output / "backend", output / "client"
    backend.mkdir(mode=0o700)
    client.mkdir(mode=0o700)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    scenario = make_scenario(number, now)
    (backend / "scenario.json").write_text(json.dumps(scenario, ensure_ascii=False, indent=2))
    message = {"message": QUESTIONS[number], "message_time": now.isoformat(), "account_id": MAIN}
    (client / "customer-message.json").write_text(json.dumps(message, ensure_ascii=False, indent=2))
    (client / "session.json").write_text(json.dumps({"account_id": MAIN, "accounts": scenario["accounts"]}))
    skills = client / "skills"
    names = {"volcengine-incident-investigation", "volcengine-cloud-trail", "volcengine-cli",
             "volcengine-api", "volcengine-knowledge-search", "volcengine-billing-and-cost-management",
             "volcengine-compliance", "volcengine-find-skills"}
    hashes = {}
    for skill in (REPO / "plugins").glob("*/skills/*"):
        if skill.name in names:
            copied = skills / skill.name
            shutil.copytree(skill, copied, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
            for file in copied.rglob("*"):
                if file.is_file():
                    hashes[str(skill.relative_to(REPO) / file.relative_to(copied))] = hashlib.sha256(file.read_bytes()).hexdigest()
    (client / "run").mkdir(mode=0o700)
    (client / "output").mkdir(mode=0o700)
    (client / "run" / "AGENTS.md").write_text(
        "仅使用当前授权账号的只读查询。禁止浏览器和子代理。"
        "客户消息在 /workspace/customer-message.json，授权范围在 /workspace/session.json，技能在 /workspace/skills/。"
        "使用 volcengine-incident-investigation 完成调查。"
        "不要输出凭据，不执行写操作。\n")
    execute(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "2",
             "-subj", "/CN=mock-api", "-addext", "subjectAltName=DNS:mock-api,DNS:localhost,IP:127.0.0.1",
             "-keyout", str(backend / "key.pem"), "-out", str(backend / "cert.pem")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    manifest = {"case": number, "source": "synthetic_openapi_mock", "message": message,
                "input_sha256": {str(p.relative_to(client)): hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in [client / "customer-message.json", client / "session.json", client / "run/AGENTS.md"]},
                "skill_sha256": hashes, "backend_data_sha256": hashlib.sha256((backend / "scenario.json").read_bytes()).hexdigest(),
                "mock_code_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in [*HERE.glob("*.py"), HERE / "Dockerfile", HERE / "api_contracts.json", HERE / "ip_locations.json"]},
                "agent_data_access": "Only client files mounted; backend/scenarios/traces not mounted",
                "status": "prepared"}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return backend, client


def wait_ready(container):
    execute(["docker", "exec", container, "python3", "-c",
             "import socket,time\nfor i in range(100):\n try:\n  s=socket.create_connection(('127.0.0.1',8443),.2);s.close();break\n except OSError:time.sleep(.1)\nelse:raise SystemExit('Mock server not ready')"])


def collect_replies(output):
    """Preserve each completed turn; background notifications can add later turns."""
    events = output / "client/output/events.jsonl"
    replies, last_message, usage = [], None, None
    if not events.exists():
        return replies, usage
    for line in events.read_text().splitlines():
        event = json.loads(line)
        item = event.get("item", {})
        if event["type"] == "turn.started":
            last_message = None
        elif event["type"] == "item.completed" and item.get("type") == "agent_message":
            last_message = item["text"]
        elif event["type"] == "turn.completed":
            if last_message is not None:
                replies.append(last_message)
            usage = event.get("usage")
    if replies:
        reply = output / "client/output/reply.md"
        native = reply.with_name("reply-last-message.md")
        if reply.exists() and not native.exists():
            reply.rename(native)
        reply.write_text(replies[0])
        reply.with_name("turn-replies.json").write_text(json.dumps(replies, ensure_ascii=False, indent=2))
    return replies, usage


def report(output, code):
    path = output / "backend" / "requests.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    uncovered = [r["request"] for r in records if r["response"].get("ResponseMetadata", {}).get("Error", {}).get("Code") == "MockNotCovered"]
    request_errors = [{"request": r["request"], "code": r["response"]["ResponseMetadata"]["Error"]["Code"]}
                      for r in records if r["response"].get("ResponseMetadata", {}).get("Error")
                      and r["response"]["ResponseMetadata"]["Error"]["Code"] != "MockNotCovered"]
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("model"):
        replies, usage = collect_replies(output)
        manifest.update(reply_turns=len(replies), usage=usage)
    reply = output / "client/output/reply.md"
    missing_reply = manifest.get("model") and (not reply.is_file() or not reply.stat().st_size)
    if missing_reply:
        code = code or 1
    manifest.update(status="mock_incomplete" if uncovered else "model_reply_missing" if missing_reply else "command_failed" if code else "completed",
                    exit_code=code, requests=len(records), uncovered=uncovered, request_errors=request_errors,
                    reply=str(reply) if reply.is_file() else None)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    for file in output.rglob("*"):
        if file.is_file():
            file.chmod(0o600)
    print(json.dumps({"output": str(output), "status": manifest["status"], "requests": len(records),
                      "uncovered": len(uncovered)}, ensure_ascii=False))
    return code or (2 if uncovered else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, choices=range(1, 11), required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory; never overwrite an existing run")
    parser.add_argument("--model", help="Run TRAE CLI with this model instead of a shell/command")
    parser.add_argument("--auth-file", type=Path, help="TRAE auth.json; mounted alone, without user history/config")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command after --; default is an interactive shell")
    args = parser.parse_args()
    os.umask(0o077)
    for dependency in ["docker", "openssl"]:
        if not shutil.which(dependency):
            parser.error(f"{dependency} is required")
    if args.model and (not args.auth_file or not args.auth_file.is_file()):
        parser.error("--model requires --auth-file pointing to an existing TRAE auth.json")
    if args.model and args.command:
        parser.error("--model cannot be combined with a command")
    output = args.output.resolve()
    if output.exists():
        parser.error("--output must not already exist")
    execute(["docker", "info"], stdout=subprocess.DEVNULL)
    tag = image(bool(args.model))
    backend, client = prepare(output, args.case)
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.update(model=args.model, agent_command=agent_command(args.model) if args.model else None, client_image=execute(
        ["docker", "image", "inspect", tag, "--format", "{{.Id}}"], capture_output=True, text=True).stdout.strip())
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    suffix = uuid.uuid4().hex[:12]
    network, server, container = "incident-mock-" + suffix, "incident-api-" + suffix, "incident-client-" + suffix
    code = 1
    execute(["docker", "network", "create", network], stdout=subprocess.DEVNULL)
    try:
        execute(["docker", "run", "--detach", "--rm", "--name", server, "--network", network,
                 "--network-alias", "mock-api", "--mount", f"type=bind,src={HERE},dst=/mock,readonly",
                 "--mount", f"type=bind,src={backend},dst=/store", "python:3.12-slim",
                 "python3", "/mock/server.py", "--scenario-file", "/store/scenario.json",
                 "--trace", "/store/requests.jsonl", "--cert", "/store/cert.pem", "--key", "/store/key.pem"], stdout=subprocess.DEVNULL)
        wait_ready(server)
        run = ["docker", "run", "--rm", "--name", container, "--network", network,
               "--mount", f"type=bind,src={client},dst=/workspace",
               "--mount", f"type=bind,src={client / 'skills'},dst=/workspace/skills,readonly",
               "--mount", f"type=bind,src={client / 'customer-message.json'},dst=/workspace/customer-message.json,readonly",
               "--mount", f"type=bind,src={client / 'session.json'},dst=/workspace/session.json,readonly",
               "--mount", f"type=bind,src={client / 'run/AGENTS.md'},dst=/workspace/run/AGENTS.md,readonly",
               "--mount", f"type=bind,src={backend / 'cert.pem'},dst=/mock-ca.pem,readonly"]
        if args.model:
            run += ["--mount", f"type=bind,src={args.auth_file.resolve()},dst=/root/.trae/cli/auth.json,readonly"]
            command = agent_command(args.model)
        else:
            command = args.command[1:] if args.command[:1] == ["--"] else args.command
            if not command:
                run += ["-it"]
                command = ["/bin/bash"]
        run += [tag, *command]
        if args.model:
            with (client / "output/events.jsonl").open("w") as stdout, (client / "output/stderr.log").open("w") as stderr:
                code = subprocess.run(run, stdout=stdout, stderr=stderr).returncode
        else:
            code = subprocess.run(run).returncode
    finally:
        subprocess.run(["docker", "rm", "-f", container, server], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["docker", "network", "rm", network], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        code = report(output, code)
    return code


if __name__ == "__main__":
    sys.exit(main())
