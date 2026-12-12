#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Create a bounded local context without calling cloud APIs."""

import argparse
import json
import os
import re
import shlex
from audit_contract import build_request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", required=True, type=Path)
    parser.add_argument("--instance-id")
    parser.add_argument("--region")
    parser.add_argument("--project")
    parser.add_argument("--audit-start")
    parser.add_argument("--audit-end")
    parser.add_argument("--audit-resource-id")
    args = parser.parse_args()
    if args.instance_id and not re.fullmatch(r"i-[a-zA-Z0-9-]+", args.instance_id):
        parser.exit(2, "Invalid instance-id; expected ECS instance ID, not project name.\n")
    if args.project and re.match(r"^(i|sg|vol|eni|vpc|subnet|snap)-", args.project):
        parser.exit(2, "Project resembles a resource ID; verify original user input.\n")
    caller = os.environ.get("VE_CALLER_NAME", "").strip()
    if not caller:
        parser.exit(2, "Host identity missing; obtain actual host metadata before cloud calls.\n")
    context = {"caller_name": caller, "instance_id": args.instance_id,
               "region": args.region, "project": args.project}
    audit_fields = (args.audit_start, args.audit_end, args.audit_resource_id)
    if any(audit_fields):
        if not all(audit_fields):
            parser.exit(2, "Audit start, end and resource must be supplied together.\n")
        try:
            request = build_request(*audit_fields)
        except ValueError:
            parser.exit(2, "Invalid zoned audit window or resource.\n")
        context["audit_window"] = {"start": args.audit_start, "end": args.audit_end,
                                   "resource_id": args.audit_resource_id}
    directory = args.artifact_dir.resolve()
    context["artifact_dir"] = str(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "context.json"
    if target.exists():
        if json.loads(target.read_text()) != context:
            parser.exit(2, "Existing context differs; use a new artifact directory.\n")
    else:
        with target.open("x", encoding="utf-8") as stream:
            json.dump(context, stream, ensure_ascii=False, indent=2)
    if any(audit_fields):
        request_path = directory / "audit-request.json"
        if request_path.exists():
            if json.loads(request_path.read_text()) != request:
                parser.exit(2, "Existing audit request differs; use a new directory.\n")
        else:
            with request_path.open("x", encoding="utf-8") as stream:
                json.dump(request, stream, ensure_ascii=False, indent=2)
    setup = "\n".join([
        "export VE_CALLER_TYPE=ai_agent",
        "export VE_CALLER_NAME=" + shlex.quote(caller),
        "export VE_SKILL_NAME=volcengine-ecs-diagnosis",
        "diag_dir=" + shlex.quote(str(directory)),
    ])
    print(json.dumps({"caller_name": caller, "artifact_dir": str(directory),
                      "shell_setup": setup}, ensure_ascii=False))


if __name__ == "__main__":
    main()
