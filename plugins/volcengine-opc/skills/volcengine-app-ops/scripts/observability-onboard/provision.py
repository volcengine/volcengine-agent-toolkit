"""Create the observability cloud objects an app needs, starting from an ECS instance.

Onboarding used to assume the TLS project/topic/index, the host group and
collection rule, the VMP workspace and the collector IAM role already existed
(infra Terraform created them). This module removes that assumption: given an
instance and an application it creates those objects through the Cloud Control
API the Terraform provider itself uses, then hands the resolved IDs back.

Every object is looked up by its exact name first, so a rerun after a partial
failure converges instead of duplicating. Deletion runs in reverse dependency
order and needs an explicit flag.

TLS objects go through ``ve cloudcontrol`` because the product SDK surface is
not bundled in the CLI; VMP/IAM/ECS use their native actions.
"""
from __future__ import annotations

import json
import time
import uuid

import ecs_run

TLS_PROJECT = "Volcengine::TLS::Project"
TLS_TOPIC = "Volcengine::TLS::Topic"
TLS_INDEX = "Volcengine::TLS::Index"
TLS_RULE = "Volcengine::TLS::Rule"
TLS_HOST_GROUP = "Volcengine::TLS::HostGroup"

TASK_POLL_SECONDS = 1.0
TASK_TIMEOUT_SECONDS = 180


class ProvisionError(RuntimeError):
    pass


def _ve(args: list[str], timeout: int = 120) -> dict:
    return ecs_run.ve(args, timeout=timeout)


def _token(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


def _missing(exc: Exception) -> bool:
    text = str(exc)
    return any(marker in text for marker in ("NotFound", "not found", "EntityNotExist", "404"))


# ---------------------------------------------------------------- namespace
def namespace(ctx: dict) -> str:
    """Stable name for every object this run owns.

    Defaults to ``opc-<service>`` so a rerun finds and reuses its own objects.
    Pass ``provision.namespace`` to run a second, independent environment
    (cold-start verification) next to an existing one.
    """
    cfg = ctx.get("provision") or {}
    name = (cfg.get("namespace") or f"opc-{ctx['app'].get('service', 'app')}").strip()
    if not name:
        raise ProvisionError("provision.namespace is empty")
    return name


# ---------------------------------------------------------------- cloud control
def cc_list(type_name: str, region: str) -> list[dict]:
    rows: list[dict] = []
    token = None
    while True:
        args = ["cloudcontrol", "ListResources", "--TypeName", type_name,
                "--MaxResults", "100", "--region", region, "--output", "json"]
        if token:
            args += ["--NextToken", token]
        result = _ve(args).get("Result") or {}
        for item in result.get("ResourceDescriptions") or []:
            props = item.get("Properties")
            if isinstance(props, str):
                try:
                    props = json.loads(props)
                except json.JSONDecodeError:
                    props = {}
            rows.append({"id": item.get("Identifier"), "props": props or {}})
        token = result.get("NextToken")
        if not token:
            return rows


def cc_find(type_name: str, region: str, match) -> dict | None:
    for row in cc_list(type_name, region):
        if match(row["props"]):
            return row
    return None


def cc_get(type_name: str, identifier: str, region: str) -> dict | None:
    try:
        result = _ve(["cloudcontrol", "GetResource", "--TypeName", type_name,
                      "--Identifier", identifier, "--region", region]).get("Result") or {}
    except ecs_run.EcsError as exc:
        if _missing(exc):
            return None
        raise
    # GetResource answers under ResourceDescription.Properties; the task API
    # (and some resource types) use ResourceModel. Accept both shapes.
    desc = result.get("ResourceDescription") or {}
    props = result.get("ResourceModel") or result.get("Properties") or desc.get("Properties")
    if isinstance(props, str):
        try:
            props = json.loads(props)
        except json.JSONDecodeError:
            props = {}
    return {"id": result.get("Identifier") or desc.get("Identifier") or identifier, "props": props or {}}


def cc_wait(task_id: str, region: str, timeout: int | None = None) -> dict:
    timeout = TASK_TIMEOUT_SECONDS if timeout is None else timeout
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = _ve(["cloudcontrol", "GetTask", "--TaskID", task_id,
                    "--region", region]).get("Result") or {}
        status = last.get("OperationStatus")
        if status == "SUCCESS":
            model = last.get("ResourceModel")
            if isinstance(model, str):
                try:
                    model = json.loads(model)
                except json.JSONDecodeError:
                    model = {}
            return {"id": last.get("Identifier"), "model": model or {}}
        if status in ("FAILED", "FAIL", "CANCELED", "CANCELLED"):
            raise ProvisionError(
                f"{last.get('TypeName') or 'task'} {task_id} {status}: "
                f"{(last.get('ErrorMessage') or last.get('Message') or '')[:300]}")
        time.sleep(TASK_POLL_SECONDS)
    raise ProvisionError(f"task {task_id} did not finish in {timeout}s (last={last.get('OperationStatus')})")


def cc_create(type_name: str, target: dict, region: str) -> dict:
    body = {"TypeName": type_name, "ClientToken": _token("opc"), "TargetState": target}
    result = _ve(["cloudcontrol", "CreateResource", "--body", json.dumps(body, ensure_ascii=False),
                  "--region", region]).get("Result") or {}
    task_id = result.get("TaskID")
    if not task_id:
        raise ProvisionError(f"{type_name} create returned no TaskID: {str(result)[:300]}")
    return cc_wait(task_id, region)


def cc_delete(type_name: str, identifier: str, region: str) -> dict:
    result = _ve(["cloudcontrol", "DeleteResource", "--TypeName", type_name,
                  "--Identifier", identifier, "--region", region]).get("Result") or {}
    task_id = result.get("TaskID")
    if not task_id:
        raise ProvisionError(f"{type_name} delete returned no TaskID: {str(result)[:300]}")
    return cc_wait(task_id, region)


# ---------------------------------------------------------------- steps
def _record(steps: list, name: str, fn):
    started = time.time()
    try:
        row = fn() or {}
    except Exception as exc:  # cloud error, timeout, malformed response
        row = {"step": name, "action": "failed",
               "error_code": "PROVISION_STEP_FAILED", "error": str(exc)[:500]}
        row["elapsedSeconds"] = round(time.time() - started, 1)
        steps.append(row)
        raise ProvisionError(f"{name}: {str(exc)[:400]}") from exc
    row.setdefault("step", name)
    row["elapsedSeconds"] = round(time.time() - started, 1)
    steps.append(row)
    return row


def _ensure_tls_project(ctx: dict, ns: str) -> dict:
    region = ctx["region"]
    existing = cc_find(TLS_PROJECT, region, lambda p: p.get("ProjectName") == ns)
    if existing:
        return {"action": "reused", "id": existing["id"], "name": ns}
    made = cc_create(TLS_PROJECT, {"ProjectName": ns,
                                   "Description": f"OPC observability logs for {ctx['app'].get('service', ns)}"},
                     region)
    return {"action": "created", "id": made["id"], "name": ns}


def _ensure_tls_topic(ctx: dict, ns: str, project_id: str) -> dict:
    region = ctx["region"]
    name = f"{ns}-app"
    existing = cc_find(TLS_TOPIC, region,
                       lambda p: p.get("ProjectId") == project_id and p.get("TopicName") == name)
    if existing:
        return {"action": "reused", "id": existing["id"], "name": name}
    made = cc_create(TLS_TOPIC, {"ProjectId": project_id, "TopicName": name,
                                 "Ttl": int(ctx.get("provision", {}).get("topicTtlDays", 7)),
                                 "ShardCount": 1, "AutoSplit": False, "EnableTracking": False,
                                 "AllowConsume": False, "LogPublicIP": False}, region)
    return {"action": "created", "id": made["id"], "name": name}


def _ensure_tls_index(ctx: dict, topic_id: str) -> dict:
    region = ctx["region"]
    existing = cc_get(TLS_INDEX, topic_id, region)
    if existing and (existing["props"].get("FullText") is not None or existing["props"].get("KeyValue")):
        return {"action": "reused", "id": topic_id}
    made = cc_create(TLS_INDEX, {"TopicId": topic_id, "EnableAutoIndex": True,
                                 "FullText": {"CaseSensitive": False, "Delimiter": " ,;:\"'"}}, region)
    return {"action": "created", "id": made["id"] or topic_id}


def ensure_index(ctx: dict) -> dict:
    """Create the topic index when it is missing; no-op when it already exists.

    ``plan`` used to announce this action while nothing implemented it, so the
    apply phase repairs a missing index through the same idempotent helper the
    provision phase uses.
    """
    return _ensure_tls_index(ctx, ctx["tls"]["topicId"])


def _ensure_host_group(ctx: dict, ns: str, label: str) -> dict:
    region = ctx["region"]
    existing = cc_find(TLS_HOST_GROUP, region, lambda p: p.get("HostGroupName") == ns)
    if existing:
        return {"action": "reused", "id": existing["id"], "name": ns, "label": label}
    made = cc_create(TLS_HOST_GROUP, {"HostGroupName": ns, "HostGroupType": "Label",
                                      "HostIdentifier": label, "AutoUpdate": False,
                                      "ServiceLogging": False}, region)
    return {"action": "created", "id": made["id"], "name": ns, "label": label}


def _ensure_tls_rule(ctx: dict, ns: str, topic_id: str, host_group_id: str) -> dict:
    region = ctx["region"]
    name = f"{ns}-app-logs"
    existing = cc_find(TLS_RULE, region,
                       lambda p: p.get("TopicId") == topic_id and p.get("RuleName") == name)
    if existing:
        return {"action": "reused", "id": existing["id"], "name": name}
    paths = ctx.get("tls", {}).get("paths") or [ctx["app"].get("logGlob") or
                                                f"/var/log/{ctx['app'].get('service', 'app')}/*.jsonl"]
    made = cc_create(TLS_RULE, {"TopicId": topic_id, "RuleName": name, "InputType": 0,
                                "LogType": "minimalist_log", "Paths": list(paths),
                                "HostGroupInfos": [{"HostGroupId": host_group_id}],
                                "UserDefineRule": {"TailFiles": True, "EnableHostname": True,
                                                   "HostnameKey": "host", "IgnoreOlder": 24}}, region)
    return {"action": "created", "id": made["id"], "name": name, "paths": list(paths)}


def _ensure_vmp_workspace(ctx: dict, ns: str) -> dict:
    region = ctx["region"]
    result = _ve(["vmp", "ListWorkspaces", "--Filters.Name", ns,
                  "--region", region, "--output", "json"]).get("Result") or {}
    for row in result.get("Items") or []:
        if row.get("Name") == ns:
            return {"action": "reused", "id": row.get("Id"), "name": ns,
                    "writeEndpoint": row.get("PrometheusWriteIntranetEndpoint", "")}
    made = cc_create("Volcengine::VMP::Workspace",
                     {"Name": ns, "InstanceTypeId": ctx.get("provision", {}).get(
                         "vmpInstanceType", "vmp.standard.15d"),
                      "AuthType": "None", "PublicAccessEnabled": False,
                      "Description": f"OPC observability metrics for {ctx['app'].get('service', ns)}"},
                     region)
    model = made.get("model") or {}
    return {"action": "created", "id": made.get("id") or model.get("WorkspaceId"), "name": ns,
            "writeEndpoint": model.get("PrometheusWriteIntranetEndpoint", "")}


def _policy_document(ctx: dict, project_id: str, topic_id: str) -> str:
    base = _ve(["iam", "GetPolicy", "--PolicyName", "ServiceRolePolicyForVolcECS",
                "--PolicyType", "System", "--region", ctx["region"]])
    doc = json.loads((base.get("Result") or {}).get("Policy", {}).get("PolicyDocument") or "{}")
    account = ctx.get("accountId") or 0
    topic_trn = f"trn:tls:{ctx['region']}:{account}:project/{project_id}/topic/{topic_id}"
    doc.setdefault("Statement", []).extend([
        {"Effect": "Allow", "Action": ["tls:PutLogs", "tls:RemoteWrite"], "Resource": [topic_trn]},
        {"Effect": "Allow", "Action": ["tls:GetLogCollectorConfig", "tls:LogCollectorHeartbeat"],
         "Resource": ["*"]},
    ])
    return json.dumps(doc)


def _ensure_iam(ctx: dict, ns: str, project_id: str, topic_id: str) -> dict:
    """Role + least-privilege policy, attached and bound to the instance.

    An instance keeps at most one user role for instance credentials, and
    ``DescribeInstances.IamRoleName`` does not report it; the authoritative read
    is ``DescribeInstancesIamRoles``. When a user role is already bound the
    collector policy is attached to that role, so a second onboarding on the same
    host never points the collector at a role the instance does not hold.
    """
    region = ctx["region"]
    wanted_role = ctx.get("iam", {}).get("collectorRole") or f"{ns}-collectors"
    rows = _ve(["ecs", "DescribeInstancesIamRoles", "--InstanceIds.1", ctx["instance"]["id"],
                "--region", region, "--output", "json"]).get("Result", {}).get("InstancesIamRoles") or []
    bound = [name for name in ((rows[0] or {}).get("RoleNames") or [])
             if not str(name).startswith("ServiceRole")]
    role_name = wanted_role if wanted_role in bound else (bound[0] if bound else wanted_role)
    created_role = False
    try:
        _ve(["iam", "GetRole", "--RoleName", role_name, "--region", region])
    except ecs_run.EcsError as exc:
        if not _missing(exc):
            raise
        if role_name in bound:
            pass  # binding is authoritative; a fresh read can lag behind it
        else:
            trust = json.dumps({"Statement": [{"Effect": "Allow", "Action": ["sts:AssumeRole"],
                                               "Principal": {"Service": ["ecs"]}}]})
            _ve(["iam", "CreateRole", "--RoleName", role_name, "--MaxSessionDuration", "3600",
                 "--Description", f"OPC host collectors for {ns} (TLS + VMP)",
                 "--TrustPolicyDocument", trust, "--region", region])
            created_role = True

    policy_name = f"{ns}-collector-runtime"
    document = _policy_document(ctx, project_id, topic_id)
    policy_action = "reused"
    try:
        current = _ve(["iam", "GetPolicy", "--PolicyName", policy_name, "--PolicyType", "Custom",
                       "--region", region]).get("Result", {}).get("Policy") or {}
    except ecs_run.EcsError as exc:
        if not _missing(exc):
            raise
        _ve(["iam", "CreatePolicy", "--PolicyName", policy_name,
             "--Description", f"TLS write scope for {ns}; preserves ECS agent permissions",
             "--PolicyDocument", document, "--region", region])
        policy_action = "created"
    else:
        if topic_id not in (current.get("PolicyDocument") or ""):
            _ve(["iam", "UpdatePolicy", "--PolicyName", policy_name,
                 "--PolicyDocument", document, "--region", region])
            policy_action = "updated"

    attached = _ve(["iam", "ListAttachedRolePolicies", "--RoleName", role_name,
                    "--region", region]).get("Result", {}).get("AttachedPolicyMetadata") or []
    if not any(row.get("PolicyName") == policy_name for row in attached):
        _ve(["iam", "AttachRolePolicy", "--RoleName", role_name, "--PolicyName", policy_name,
             "--PolicyType", "Custom", "--region", region])

    association = "reused"
    if role_name not in bound:
        _ve(["ecs", "AssociateInstancesIamRole", "--IamRoleName", role_name,
             "--InstanceIds.1", ctx["instance"]["id"], "--ClientToken", _token("opc-role"),
             "--region", region])
        association = "created"
    return {"action": "created" if created_role or association == "created" else "reused",
            "role": role_name, "policy": policy_name, "policyAction": policy_action,
            "association": association, "instanceRolesBefore": bound}


# ---------------------------------------------------------------- entry points
def run(ctx: dict) -> dict:
    """Create (or reuse) every cloud object the collectors and rules need."""
    started = time.time()
    steps: list[dict] = []
    report = {"phase": "provision", "status": "ok", "steps": steps, "errors": []}
    try:
        ns = namespace(ctx)
        report["namespace"] = ns
        project = _record(steps, "tls_project", lambda: _ensure_tls_project(ctx, ns))
        topic = _record(steps, "tls_topic", lambda: _ensure_tls_topic(ctx, ns, project["id"]))
        _record(steps, "tls_index", lambda: _ensure_tls_index(ctx, topic["id"]))
        label = ctx.get("tls", {}).get("label") or ns
        host_group = _record(steps, "tls_host_group", lambda: _ensure_host_group(ctx, ns, label))
        rule = _record(steps, "tls_rule",
                       lambda: _ensure_tls_rule(ctx, ns, topic["id"], host_group["id"]))
        workspace = _record(steps, "vmp_workspace", lambda: _ensure_vmp_workspace(ctx, ns))
        iam = _record(steps, "iam_collector", lambda: _ensure_iam(ctx, ns, project["id"], topic["id"]))
    except Exception as exc:
        report["status"] = "failed"
        report["errors"].append({"error_code": "PROVISION_FAILED", "error": str(exc)[:600]})
        report["elapsedSeconds"] = round(time.time() - started, 1)
        return report

    tls = ctx.setdefault("tls", {})
    tls.update({"projectId": project["id"], "topicId": topic["id"], "hostGroupId": host_group["id"],
                "hostGroupName": ns, "ruleId": rule["id"], "ruleName": rule["name"], "label": label})
    ctx.setdefault("vmp", {})["workspaceId"] = workspace["id"]
    if workspace.get("writeEndpoint"):
        ctx["vmp"]["writeEndpoint"] = workspace["writeEndpoint"]
        host = workspace["writeEndpoint"].split("//")[-1].split("/")[0]
        if host:
            ctx["vmp"]["writeHost"] = host
    ctx.setdefault("iam", {})["collectorRole"] = iam["role"]
    ctx.setdefault("provision", {}).update({"namespace": ns, "provisioned": True})

    report.update({"resources": {"tlsProject": project["id"], "tlsTopic": topic["id"],
                                 "tlsHostGroup": host_group["id"], "tlsRule": rule["id"],
                                 "vmpWorkspace": workspace["id"], "collectorRole": iam["role"],
                                 "collectorPolicy": iam["policy"]},
                   "elapsedSeconds": round(time.time() - started, 1)})
    return report


def _deprovision_iam(ctx: dict, ns: str, allow_delete: bool) -> dict:
    """Detach and delete this namespace's collector policy.

    The role itself is kept: an instance binds at most one user role and the
    host's credentials depend on it, so deleting the role (or its association)
    would break the collectors that survive the cleanup. Only the namespaced
    policy is reversed, which restores a pre-existing role to its prior state.
    """
    role = (ctx.get("iam") or {}).get("collectorRole")
    policy = f"{ns}-collector-runtime"
    item = {"step": "iam_collector_policy", "role": role, "policy": policy}
    if not role:
        return {**item, "status": "skipped", "reason": "no collectorRole in context"}
    if not allow_delete:
        return {**item, "status": "dry-run"}
    region = ctx["region"]
    try:
        attached = _ve(["iam", "ListAttachedRolePolicies", "--RoleName", role,
                        "--region", region]).get("Result", {}).get("AttachedPolicyMetadata") or []
    except ecs_run.EcsError as exc:
        return {**item, "status": "failed", "error": str(exc)[:300]}
    if policy not in {row.get("PolicyName") for row in attached}:
        return {**item, "status": "absent"}
    steps: dict[str, str] = {}
    try:
        _ve(["iam", "DetachRolePolicy", "--RoleName", role, "--PolicyName", policy,
             "--PolicyType", "Custom", "--region", region])
        steps["detach"] = "ok"
    except ecs_run.EcsError as exc:
        steps["detach"] = str(exc)[:200]
    try:
        _ve(["iam", "DeletePolicy", "--PolicyName", policy, "--PolicyType", "Custom",
             "--region", region])
        steps["deletePolicy"] = "ok"
    except ecs_run.EcsError as exc:
        steps["deletePolicy"] = str(exc)[:200]
    try:
        left = _ve(["iam", "ListAttachedRolePolicies", "--RoleName", role,
                    "--region", region]).get("Result", {}).get("AttachedPolicyMetadata") or []
        detached = policy not in {row.get("PolicyName") for row in left}
    except ecs_run.EcsError as exc:
        steps["readback"] = str(exc)[:200]
        detached = False
    ok = all(steps.get(k) == "ok" for k in ("detach", "deletePolicy")) and detached
    return {**item, "status": "ok" if ok else "failed", "steps": steps, "detached": detached}


def deprovision(ctx: dict, allow_delete: bool = False, keep_objects: bool = False) -> dict:
    """Reverse this context's objects; dry-run unless allowed.

    ``keep_objects`` skips the TLS/VMP deletions and only reverses the IAM
    attachment, which is what a retained evidence environment needs.
    """
    started = time.time()
    ns = namespace(ctx)
    tls = ctx.get("tls", {})
    plan = [
        ("tls_rule", TLS_RULE, tls.get("ruleId"), f"{ns}-app-logs"),
        ("tls_host_group", TLS_HOST_GROUP, tls.get("hostGroupId"), ns),
        ("tls_topic", TLS_TOPIC, tls.get("topicId"), f"{ns}-app"),
        ("tls_project", TLS_PROJECT, tls.get("projectId"), ns),
        ("vmp_workspace", "Volcengine::VMP::Workspace", ctx.get("vmp", {}).get("workspaceId"), ns),
    ]
    targets = [{"step": name, "id": ident, "name": label} for name, _, ident, label in plan
               if ident and not keep_objects]
    report = {"phase": "deprovision", "namespace": ns, "allowDelete": allow_delete,
              "keepObjects": keep_objects, "targets": targets, "deleted": [], "skipped": []}
    if not allow_delete:
        report.update({"status": "ok", "dryRun": True,
                       "iam": _deprovision_iam(ctx, ns, False),
                       "elapsedSeconds": round(time.time() - started, 1)})
        return report
    for name, type_name, ident, _ in plan:
        if keep_objects:
            break
        if not ident:
            report["skipped"].append({"step": name, "reason": "no id in context"})
            continue
        try:
            cc_delete(type_name, ident, ctx["region"])
            report["deleted"].append({"step": name, "id": ident})
        except Exception as exc:
            report["skipped"].append({"step": name, "id": ident, "error": str(exc)[:300]})
    iam = _deprovision_iam(ctx, ns, True)
    report["iam"] = iam
    report["roleRetained"] = {"role": iam.get("role"),
                              "reason": "instance keeps this role for its credentials; "
                                        "only the namespaced policy is removed"}
    failed = bool(report["skipped"]) or iam.get("status") == "failed"
    report.update({"status": "failed" if failed else "ok",
                   "elapsedSeconds": round(time.time() - started, 1)})
    return report
