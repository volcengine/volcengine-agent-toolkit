"""Alert rule onboarding: VMP application rules + CloudMonitor CPU rule.

Rules are addressed by stable names derived from the service, so repeated runs
converge: create when missing, update on drift, no-op when already correct.
Configuration read-back and PromQL sample checks are separate evidence from
actual alert firing and notification delivery.
"""
from __future__ import annotations

import copy
import json
import os
import re
import stat
from pathlib import Path

import veops

DEFAULT_AGG_POLICY = "sys_default"
METRIC_REQUESTS_SUFFIX = "_requests_total"
METRIC_LATENCY_SUFFIX = "_request_seconds_bucket"
CONTACT_FILE_ENV = "OPC_ALERT_CONTACT_FILE"
CONTACT_NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_-]{0,127}$")
CONTACT_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CONTACT_PHONE_RE = re.compile(r"^\+?[0-9]{6,20}$")


class AlertError(RuntimeError):
    pass


def run(region: str, action: str, payload: dict | None = None, write: bool = False, timeout: int = 90) -> dict:
    try:
        return veops.call(region, action, payload, write=write, timeout=timeout)
    except veops.VeopsError as exc:
        raise AlertError(str(exc)) from exc


def slug(text: str) -> str:
    value = re.sub(r"[^A-Za-z0-9-]+", "-", text).strip("-").lower()
    return value[:48] or "app"


def rule_name(prefix: str, suffix: str, limit: int = 64) -> str:
    """Build a rule name that keeps the distinguishing suffix.

    Truncating ``f"{prefix}-{suffix}"`` from the right would drop the suffix and
    collapse every rule to the same name for a long prefix; trim the prefix
    instead so distinct suffixes stay distinct.
    """
    tail = "-" + suffix
    if len(tail) >= limit:
        return tail[-limit:]
    return prefix[: limit - len(tail)] + tail


def list_rules(region: str, monitor_type: str) -> list[dict]:
    rules: list[dict] = []
    page = 1
    while True:
        payload = {"monitor_type": monitor_type, "page": page, "page_size": 100}
        if monitor_type != "cloudmonitor":
            payload["regions"] = [region]
        data = run(region, "alert.rule.list", payload)
        rows = (data.get("Result") or {}).get("Data") or []
        rules.extend(rows)
        if len(rows) < 100:
            return rules
        page += 1


def _contact_groups(region: str) -> list[dict]:
    rows: list[dict] = []
    page = 1
    while True:
        data = run(region, "alert.contact-group.list", {"page": page, "page_size": 100})
        batch = (data.get("Result") or {}).get("Data") or []
        rows.extend(batch)
        if len(batch) < 100:
            return rows
        page += 1


def list_contacts(region: str) -> list[dict]:
    """Read every contact; the account limit is small but the list is paged."""
    rows: list[dict] = []
    page = 1
    while True:
        data = run(region, "alert.contact.list", {"page": page, "page_size": 100})
        batch = (data.get("Result") or {}).get("Data") or []
        rows.extend(batch)
        if len(batch) < 100:
            return rows
        page += 1


def mask_email(email: str) -> str:
    local, _, domain = str(email or "").partition("@")
    if not domain:
        return "***"
    return f"{local[:1] or '*'}***@{domain}"


def _contact_path(ctx: dict) -> Path | None:
    alert = ctx.get("alert", {})
    raw = str(alert.get("contactFile") or os.environ.get(CONTACT_FILE_ENV) or "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = Path(ctx.get("_contextDir") or ".") / path
    return path


def _validate_specs(rows, source: str) -> list[dict]:
    """Validate contact rows from either source and normalise them.

    The same rules apply to context input and to the 0600 file so a user can
    paste one contact into ``alert.contacts`` and still get the same checks.
    """
    if not isinstance(rows, list) or not rows:
        raise AlertError(f"{source} must contain a non-empty contacts list")
    if len(rows) > 10:
        raise AlertError(f"{source} has {len(rows)} contacts; at most 10 are supported")
    specs: list[dict] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise AlertError(f"contact #{index + 1} in {source} must be an object")
        name = str(row.get("name") or "").strip()
        email = str(row.get("email") or "").strip()
        phone = str(row.get("phone") or "").strip()
        if not CONTACT_NAME_RE.match(name):
            raise AlertError(f"contact #{index + 1} has an invalid name; use letters, digits, Chinese, '_' or '-'")
        if not CONTACT_EMAIL_RE.match(email):
            raise AlertError(f"contact {name} has an invalid email")
        if phone and not CONTACT_PHONE_RE.match(phone):
            raise AlertError(f"contact {name} has an invalid phone")
        key = name.lower()
        if key in seen:
            raise AlertError(f"{source} contains duplicate name {name}")
        seen.add(key)
        specs.append({"name": name, "email": email, "phone": phone,
                      "countryCode": str(row.get("countryCode") or "+86")})
    return specs


def load_contact_specs(ctx: dict) -> list[dict]:
    """Load contact identities from the context or a local 0600 file.

    ``alert.contacts`` is the interactive path: the user answers with one or
    more {name, email, phone} rows and the caller writes them into the context.
    ``alert.contactFile`` stays for automation, where the address should not sit
    in the context JSON. Both feed the same validation, and the report always
    masks the address regardless of which one was used.
    """
    alert = ctx.get("alert", {})
    inline = alert.get("contacts") or None  # an empty list means "not provided"
    path = _contact_path(ctx)
    if inline is not None and path is not None:
        raise AlertError("alert.contacts and alert.contactFile are both set; "
                         "keep one source for contact identities")
    if inline is not None:
        return _validate_specs(inline, "alert.contacts")
    if path is None:
        return []
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        raise AlertError(f"contact file is unreadable: {path}: {exc}") from exc
    if mode & 0o077:
        raise AlertError(f"contact file {path} must be owner-only (chmod 600); current mode is {oct(mode)}")
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise AlertError(f"contact file is not valid JSON: {path}: {exc}") from exc
    rows = raw.get("contacts") if isinstance(raw, dict) else raw
    return _validate_specs(rows, f"contact file {path}")


def _group_name(ctx: dict) -> str:
    alert = ctx.get("alert", {})
    prefix = alert.get("namePrefix") or f"opc-{slug(ctx['app'].get('service') or 'app')}"
    return str(alert.get("contactGroupName") or rule_name(prefix, "contacts", 128))


def _unique_named(rows: list[dict], name: str, kind: str) -> dict | None:
    matches = [row for row in rows if row.get("Name") == name]
    if len(matches) > 1:
        raise AlertError(f"multiple {kind} objects are named {name}; refusing to choose one")
    return matches[0] if matches else None


def _select_group(ctx: dict, groups: list[dict]) -> tuple[dict | None, str, str, bool]:
    """Resolve the group explicitly selected by ID, or the stable managed name.

    ``alert.contactGroupId`` is the existing-skill handoff: when present, add the
    contacts to that group instead of silently creating a second group. The
    group is still read back and every existing member is preserved.
    """
    alert = ctx.get("alert", {})
    explicit_id = str(alert.get("contactGroupId") or "").strip()
    if explicit_id:
        group = next((row for row in groups if str(row.get("ID")) == explicit_id), None)
        if group is None:
            raise AlertError(
                f"contact group {explicit_id} from alert.contactGroupId was not found; "
                "refusing to create a replacement group")
        return group, explicit_id, str(group.get("Name") or explicit_id), True
    name = _group_name(ctx)
    group = _unique_named(groups, name, "contact group")
    return group, str((group or {}).get("ID") or ""), name, False


def _contact_groups_of(contact: dict) -> list[str]:
    groups = contact.get("ContactGroupIDs")
    if groups is None:
        groups = [group.get("ID") for group in contact.get("ContactGroups") or []]
    return [str(group) for group in groups or [] if group]


def _activation(contact: dict) -> str:
    if contact.get("EmailActivated") or contact.get("PhoneActivated"):
        return "activated"
    if contact.get("Email") or contact.get("Phone"):
        return "pending_verification"
    return "unknown"


def inspect_contacts(ctx: dict) -> dict:
    """Read-only contact/group state used by plan and verify."""
    specs = load_contact_specs(ctx)
    if not specs:
        return {"configured": 0, "ready": None, "groupId": "", "groupName": "",
                "contacts": [], "actions": []}
    contacts = list_contacts(ctx["region"])
    groups = _contact_groups(ctx["region"])
    group, group_id, name, explicit_group = _select_group(ctx, groups)
    members = set((group or {}).get("ContactIDs") or [])
    items: list[dict] = []
    actions: list[str] = []
    if group is None:
        actions.append(f"create contact group {name}")
    for spec in specs:
        row = _unique_named(contacts, spec["name"], "contact")
        if row is None:
            actions.append(f"create contact {spec['name']}")
            items.append({"name": spec["name"], "emailMasked": mask_email(spec["email"]),
                          "found": False, "inGroup": False, "activation": "missing"})
            continue
        if str(row.get("Email") or "").lower() != spec["email"].lower():
            raise AlertError(
                f"contact {spec['name']} already exists with a different email; "
                "refusing to redirect alerts (rename the contact or update it explicitly)")
        if spec["phone"] and str(row.get("Phone") or "") not in ("", spec["phone"]):
            raise AlertError(f"contact {spec['name']} already exists with a different phone")
        in_group = bool(group_id and row.get("ID") in members)
        if group is not None and not in_group:
            actions.append(f"add contact {spec['name']} to group {name}")
        items.append({"name": spec["name"], "id": row.get("ID"),
                      "emailMasked": mask_email(spec["email"]),
                      "found": True, "inGroup": in_group,
                      "activation": _activation(row)})
    activated = [item for item in items if item.get("activation") == "activated"]
    return {"configured": len(specs), "groupId": group_id, "groupName": name,
            "groupFound": group is not None, "explicitGroup": explicit_group, "contacts": items,
            "ready": bool(group_id and all(item["inGroup"] for item in items)),
            "activatedCount": len(activated), "deliveryReady": len(activated) == len(items),
            "partiallyActivated": bool(activated) and len(activated) < len(items),
            "activation": ("activated" if len(activated) == len(items)
                           else "pending_verification" if items else "unknown"),
            "actions": sorted(set(actions))}


def ensure_contacts(ctx: dict) -> dict:
    """Create/reuse contacts and put them in the stable per-app group.

    Contact activation is an identity challenge owned by the mail/SMS receiver:
    the API sends a verification link and exposes ``EmailActivated`` /
    ``PhoneActivated`` only after the human completes it. This function does
    create and bind the objects, and reports activation as evidence instead of
    claiming a delivery target exists before it is verified.
    """
    state = inspect_contacts(ctx)
    if not state.get("configured"):
        return state
    specs = load_contact_specs(ctx)
    created = 0
    reused = 0
    contacts = list_contacts(ctx["region"])
    for spec in specs:
        row = _unique_named(contacts, spec["name"], "contact")
        if row is not None:
            reused += 1
            continue
        payload = {"Name": spec["name"], "Email": spec["email"]}
        if spec["phone"]:
            payload["Phone"] = spec["phone"]
            payload["CountryCode"] = spec["countryCode"]
        data = run(ctx["region"], "alert.contact.create", payload, write=True, timeout=120)
        ids = (data.get("Result") or {}).get("Data") or []
        if not ids:
            raise AlertError(f"contact create returned no id for {spec['name']}")
        contacts.append({"ID": ids[0], "Name": spec["name"], "Email": spec["email"],
                         "Phone": spec["phone"], "EmailActivated": False,
                         "PhoneActivated": False, "ContactGroupIDs": []})
        created += 1
    groups = _contact_groups(ctx["region"])
    group, group_id, group_name, explicit_group = _select_group(ctx, groups)
    group_created = False
    if group is None:
        if explicit_group:
            raise AlertError(f"contact group {group_id} from alert.contactGroupId disappeared")
        data = run(ctx["region"], "alert.contact-group.create",
                   {"Name": group_name, "Description": "OPC observability alert contacts"},
                   write=True, timeout=120)
        ids = (data.get("Result") or {}).get("Data") or []
        if not ids:
            raise AlertError("contact group create returned no id")
        group_id = ids[0]
        group = {"ID": group_id, "Name": group_name, "ContactIDs": []}
        group_created = True
    contacts = list_contacts(ctx["region"])
    members = set(group.get("ContactIDs") or [])
    for spec in specs:
        row = _unique_named(contacts, spec["name"], "contact")
        if row is None:
            raise AlertError(f"contact {spec['name']} disappeared after create")
        current = _contact_groups_of(row)
        if group_id in current:
            members.add(row["ID"])
            continue
        payload = {"ID": row["ID"], "Name": row.get("Name") or spec["name"],
                   "Email": row.get("Email") or spec["email"],
                   "ContactGroupIDs": sorted(set(current + [group_id]))}
        if row.get("Phone"):
            payload["Phone"] = row["Phone"]
        if row.get("CountryCode"):
            payload["CountryCode"] = row["CountryCode"]
        run(ctx["region"], "alert.contact.update", payload, write=True, timeout=120)
        members.add(row["ID"])
    final = inspect_contacts(ctx)
    final.update({"created": created, "reused": reused,
                  "groupCreated": group_created, "groupId": group_id,
                  "groupName": group_name, "explicitGroup": explicit_group,
                  "memberCount": len(members)})
    activated = [item for item in final["contacts"] if item.get("activation") == "activated"]
    final["activatedCount"] = len(activated)
    final["deliveryReady"] = len(activated) == len(final["contacts"])
    final["partiallyActivated"] = bool(activated) and len(activated) < len(final["contacts"])
    final["activation"] = ("activated" if len(activated) == len(final["contacts"])
                           else "pending_verification" if activated or final["contacts"]
                           else "unknown")
    return final


def _policy_detail(region: str, policy_id: str) -> dict:
    try:
        data = run(region, "alert.notification-policy.list", {"ids": [policy_id], "page_size": 10})
        rows = (data.get("Result") or {}).get("Data") or []
        row = rows[0] if rows else {}
        notifications = row.get("Notifications") or []
        groups = {g.get("ID"): g for g in _contact_groups(region)}
        try:
            contacts = {c.get("ID"): c for c in list_contacts(region)}
        except AlertError:
            contacts = {}
        group_ids: list[str] = []
        contact_ids: set[str] = set()
        activated_ids: set[str] = set()
        for item in notifications:
            for cid in item.get("ContactIDs") or []:
                contact_ids.add(str(cid))
                if (contacts.get(cid) or {}).get("EmailActivated") or (contacts.get(cid) or {}).get("PhoneActivated"):
                    activated_ids.add(str(cid))
            for gid in item.get("ContactGroupIDs") or []:
                group_ids.append(gid)
                member_ids = (groups.get(gid) or {}).get("ContactIDs") or []
                contact_ids.update(str(cid) for cid in member_ids)
                activated_ids.update(str(cid) for cid in member_ids
                                     if (contacts.get(cid) or {}).get("EmailActivated")
                                     or (contacts.get(cid) or {}).get("PhoneActivated"))
        return {"contactGroupIds": sorted(set(group_ids)), "contactCount": len(contact_ids),
                "activatedContactCount": len(activated_ids),
                "channels": sorted({c for item in notifications for c in (item.get("Channels") or [])})}
    except AlertError as exc:
        return {"detailError": str(exc)[:200]}


def _policy_row(region: str, policy_id: str) -> dict:
    data = run(region, "alert.notification-policy.list", {"ids": [policy_id], "page_size": 10})
    rows = (data.get("Result") or {}).get("Data") or []
    return rows[0] if rows else {}


def _policy_group_ids(row: dict) -> set[str]:
    return {str(gid) for item in row.get("Notifications") or []
            for gid in item.get("ContactGroupIDs") or [] if gid}


def _bind_policy_group(ctx: dict, row: dict, group_id: str) -> None:
    """Add one contact group to every notification level, preserving the rest."""
    notifications = copy.deepcopy(row.get("Notifications") or [])
    if not notifications:
        notifications = [{"Level": "all",
                          "Channels": ctx.get("alert", {}).get("channels") or ["email"]}]
    for item in notifications:
        groups = [str(gid) for gid in item.get("ContactGroupIDs") or [] if gid]
        if group_id not in groups:
            groups.append(group_id)
        item["ContactGroupIDs"] = groups
        item.setdefault("ContactIDs", [])
    payload = {"ID": row["ID"], "Name": row.get("Name"),
               "Language": row.get("Language") or "zh", "Notifications": notifications}
    for key in ("Description", "EffectStartAt", "EffectEndAt", "ReceiverAggregation",
                "SendFailureSubscription", "UpgradeNotifications"):
        if row.get(key) is not None:
            payload[key] = row[key]
    run(ctx["region"], "alert.notification-policy.update", payload, write=True, timeout=120)


def _ensure_policy_binding(ctx: dict, info: dict, group_id: str, allow_write: bool) -> dict:
    if not group_id or not info.get("id"):
        return info
    row = _policy_row(ctx["region"], info["id"])
    if not row:
        info["binding"] = "policy-not-readable"
        return info
    if group_id in _policy_group_ids(row):
        info["binding"] = "bound"
        info["contactGroupId"] = group_id
        return info
    info["contactGroupId"] = group_id
    if not allow_write:
        info["binding"] = "missing"
        return info
    stable_name = info.get("name")
    if info.get("mode") == "supplied" or (stable_name and row.get("Name") != stable_name):
        info["binding"] = "external-missing"
        info["warning"] = ("the supplied notification policy does not include the managed contact group; "
                           "left unchanged")
        return info
    _bind_policy_group(ctx, row, group_id)
    info["binding"] = "updated"
    return info


def resolve_policy(ctx: dict, allow_create: bool = False, group_id: str | None = None) -> dict:
    """Return the notification policy used by the rules, creating one when allowed.

    Order: explicit context id -> existing policy with the stable name -> create
    a policy bound to the configured (or default) contact group.
    """
    alert = ctx.get("alert", {})
    if alert.get("notificationPolicyId"):
        info = {"id": alert["notificationPolicyId"], "created": False, "mode": "supplied"}
        info.update(_policy_detail(ctx["region"], info["id"]))
        return _ensure_policy_binding(ctx, info, group_id or "", allow_create)
    name = f"{alert.get('namePrefix') or ('opc-' + slug(ctx['app'].get('service') or 'app'))}-alerts"[:64]
    data = run(ctx["region"], "alert.notification-policy.list", {"name": name, "page_size": 50})
    rows = (data.get("Result") or {}).get("Data") or []
    existing = next((row for row in rows if row.get("Name") == name), None)
    if existing:
        info = {"id": existing.get("ID"), "created": False, "mode": "existing", "name": name}
        info.update(_policy_detail(ctx["region"], info["id"]))
        return _ensure_policy_binding(ctx, info, group_id or "", allow_create)
    info = {"id": "", "created": False, "mode": "missing", "name": name}
    if not allow_create:
        return info
    groups = _contact_groups(ctx["region"])
    group_id = group_id or alert.get("contactGroupId") or ""
    if not group_id:
        preferred = next((g for g in groups if "默认" in str(g.get("Name", ""))), None) or (groups[0] if groups else None)
        group_id = (preferred or {}).get("ID", "")
    channels = alert.get("channels") or ["email"]
    payload = {
        "Name": name,
        "Language": alert.get("language", "zh"),
        "IsDefault": False,
        "Notifications": [{"Level": "all", "Channels": channels,
                           **({"ContactGroupIDs": [group_id]} if group_id else {})}],
    }
    if not group_id:
        payload["Notifications"][0]["ContactIDs"] = alert.get("contactIds") or []
    created = run(ctx["region"], "alert.notification-policy.create", payload, write=True, timeout=120)
    policy_id = (((created.get("Result") or {}).get("Data") or [""])[0])
    members = next((g for g in groups if g.get("ID") == group_id), {}) if group_id else {}
    info.update({"id": policy_id, "created": True, "mode": "created",
                 "contactGroupId": group_id, "contactGroupName": members.get("Name"),
                 "contactCount": len(members.get("ContactIDs") or []),
                 "channels": channels,
                 "binding": "bound" if group_id else ("direct" if alert.get("contactIds") else "unbound")})
    return info


def discover_metrics(ctx: dict) -> dict:
    explicit = ctx.get("alert", {}).get("metrics") or {}
    if explicit.get("requestsTotal") and explicit.get("latencyBucket"):
        return explicit
    try:
        data = run(ctx["region"], "vmp.metric-names", {"workspace_id": ctx["vmp"]["workspaceId"]})
        names = data.get("data") or []
    except AlertError:
        names = []
    service = (ctx["app"].get("service") or "").lower()

    def pick(suffix: str) -> str:
        # Prefer <service>_<suffix>, then any name containing the service, then any match.
        if service:
            exact = next((n for n in names if n.endswith(suffix) and n.startswith(service + "_")), "")
            if exact:
                return exact
            contained = next((n for n in names if n.endswith(suffix) and service in n), "")
            if contained:
                return contained
        return next((n for n in names if n.endswith(suffix)), "")

    requests = explicit.get("requestsTotal") or pick(METRIC_REQUESTS_SUFFIX)
    latency = explicit.get("latencyBucket") or pick(METRIC_LATENCY_SUFFIX)
    return {"requestsTotal": requests, "latencyBucket": latency}


def desired_rules(ctx: dict, policy_id: str | None = None) -> tuple[list[dict], list[dict]]:
    alert = ctx.get("alert", {})
    region = ctx["region"]
    project = alert.get("projectName", "default")
    agg = alert.get("aggregationPolicyId") or DEFAULT_AGG_POLICY
    policy = policy_id if policy_id is not None else (alert.get("notificationPolicyId") or "")
    prefix = alert.get("namePrefix") or f"opc-{slug(ctx['app'].get('service') or 'app')}"
    job = ctx["vmp"].get("job") or ctx["app"].get("service") or "app"
    metrics = discover_metrics(ctx)
    specs = alert.get("rules") or {}
    wanted: list[dict] = []
    skipped: list[dict] = []

    def vmp_rule(key: str, name_suffix: str, promql: str, level: str, for_: str,
                 threshold: float, comparator: str, summary: str) -> dict:
        conf = specs.get(key, {})
        body = {
            "Name": rule_name(prefix, name_suffix),
            "Description": conf.get("description", summary),
            "Type": "volcengine-vmp/PromQL",
            "DetectType": "static",
            "ProjectName": project,
            "Query": {"WorkspaceId": ctx["vmp"]["workspaceId"], "PromQL": promql},
            "Levels": [{"Level": conf.get("level", level), "For": conf.get("for", for_),
                        "Threshold": conf.get("threshold", threshold), "Comparator": comparator}],
            "Labels": [{"Name": "service", "Value": ctx["app"].get("service") or "app"}],
            "Annotations": [{"Name": "summary", "Value": summary}],
            "NotifyGroupPolicyId": agg,
            "NotifyGroupPolicySource": "AlertCenter",
        }
        if policy:
            body["NotifyPolicyId"] = policy
            body["NotifyPolicySource"] = "AlertCenter"
        return {
            "monitorType": "vmp",
            "name": body["Name"],
            "description": body["Description"],
            "key": key,
            "payload": {
                "MonitorType": "vmp",
                "Name": body["Name"],
                "Description": body["Description"],
                "Regions": [region],
                "DetectType": "static",
                "ProjectName": project,
                "AggregationPolicyID": agg,
                **({"NotificationPolicyID": policy} if policy else {}),
                "Rules": {"VMP": body},
            },
            "check": {"promql": promql, "levels": body["Levels"]},
        }

    conf5 = specs.get("http5xx", {})
    if conf5.get("enabled", True):
        if metrics.get("requestsTotal"):
            promql = (f'sum(rate({metrics["requestsTotal"]}{{job="{job}",status=~"5.."}}[5m])) / '
                      f'clamp_min(sum(rate({metrics["requestsTotal"]}{{job="{job}"}}[5m])), 0.001)')
            wanted.append(vmp_rule("http5xx", "http-5xx", promql, "P1", "5m",
                                   float(conf5.get("threshold", 0.05)), ">",
                                   "HTTP 5xx error ratio above threshold"))
        else:
            skipped.append({"key": "http5xx", "reason": "no *_requests_total metric found in workspace"})

    conf_lat = specs.get("latencyP95", {})
    if conf_lat.get("enabled", True):
        if metrics.get("latencyBucket"):
            promql = (f'histogram_quantile(0.95, sum by (le) '
                      f'(rate({metrics["latencyBucket"]}{{job="{job}"}}[5m])))')
            wanted.append(vmp_rule("latencyP95", "latency-p95", promql, "P2", "5m",
                                   float(conf_lat.get("threshold", 2)), ">",
                                   "P95 request latency above threshold (seconds)"))
        else:
            skipped.append({"key": "latencyP95", "reason": "no *_request_seconds_bucket metric found in workspace"})

    conf_down = specs.get("unavailable", {})
    if conf_down.get("enabled", True):
        promql = f'min(up{{job="{job}"}}) or vector(0)'
        wanted.append(vmp_rule("unavailable", "unavailable", promql, "P1", "2m",
                               float(conf_down.get("threshold", 1)), "<",
                               "Metric scrape target unavailable"))

    conf_cpu = specs.get("cpuHigh", {})
    if conf_cpu.get("enabled", True):
        name = rule_name(prefix, "cpu-high")
        level = conf_cpu.get("level", "warning")
        cm = {
            "Namespace": "VCM_ECS",
            "SubNamespace": "Instance",
            "RuleType": "static",
            "DetectType": "static",
            "EnableState": "enable",
            "CheckInterval": 1,
            "EvaluationCount": 3,
            "EvaluationInterval": 3,
            "SilenceTime": 5,
            "NotifyMode": "resource",
            "OriginalDimensions": {"ResourceID": [ctx["instance"]["id"]]},
            "ConditionOperator": "&&",
            "MultipleConditions": False,
            "LevelConditions": [{
                "Level": level,
                "Conditions": [{
                    "SubNamespace": "Instance",
                    "MetricName": "Instance_CpuBusy",
                    "MetricUnit": "Percent",
                    "Statistics": "avg",
                    "ComparisonOperator": ">",
                    "Threshold": str(conf_cpu.get("threshold", 80)),
                    "Period": "60",
                    "EvaluationWindow": 1,
                }],
            }],
            "RecoveryNotify": {"Enable": True},
            "NoData": {"Enable": False},
        }
        if policy:
            cm["NotificationId"] = policy
        payload = {
            "MonitorType": "cloudmonitor",
            "Name": name,
            "Description": "ECS CPU busy above threshold",
            "Regions": [region],
            "ProjectName": project,
            **({"NotificationPolicyID": policy} if policy else {}),
            "Rules": {"CloudMonitor": cm},
        }
        wanted.append({
            "monitorType": "cloudmonitor",
            "name": name,
            "description": payload["Description"],
            "key": "cpuHigh",
            "payload": payload,
            "check": {"metric": "Instance_CpuBusy",
                      "threshold": str(conf_cpu.get("threshold", 80)), "level": level},
        })
    return wanted, skipped


def _norm_level(level: dict) -> tuple:
    """Normalize a VMP level for comparison.

    Thresholds may be echoed back as strings even when written as numbers (or
    vice versa); compare them numerically when both sides are numeric so a type
    difference does not look like perpetual drift.
    """
    threshold = level.get("Threshold")
    try:
        threshold = float(threshold)
    except (TypeError, ValueError):
        pass
    return (str(level.get("Level")), str(level.get("For")), threshold, str(level.get("Comparator")))


def _rule_drift(existing: dict, desired: dict) -> list[str]:
    drift: list[str] = []
    if existing.get("EnableState") != "enable":
        drift.append("enableState")
    if desired["monitorType"] == "vmp":
        current = ((existing.get("Rules") or {}).get("VMP") or {})
        want = desired["payload"]["Rules"]["VMP"]
        if (current.get("Query") or {}).get("PromQL") != want["Query"]["PromQL"]:
            drift.append("promql")
        cur_levels = [_norm_level(lv) for lv in current.get("Levels") or []]
        want_levels = [_norm_level(lv) for lv in want["Levels"]]
        if cur_levels != want_levels:
            drift.append("levels")
        if current.get("NotifyGroupPolicyId") != want["NotifyGroupPolicyId"]:
            drift.append("aggregationPolicy")
        if want.get("NotifyPolicyId") and current.get("NotifyPolicyId") != want["NotifyPolicyId"]:
            drift.append("notificationPolicy")
    else:
        current = ((existing.get("Rules") or {}).get("CloudMonitor") or {})
        want = desired["payload"]["Rules"]["CloudMonitor"]
        cur_thr = ((((current.get("LevelConditions") or [{}])[0].get("Conditions") or [{}])[0]).get("Threshold"))
        want_thr = ((((want.get("LevelConditions") or [{}])[0].get("Conditions") or [{}])[0]).get("Threshold"))
        if str(cur_thr) != str(want_thr):
            drift.append("threshold")
        if current.get("EvaluationCount") != want.get("EvaluationCount"):
            drift.append("evaluationCount")
    return drift


def pick_rule(rows: list[dict], name: str) -> tuple[dict | None, int]:
    """Return the newest rule with ``name`` and how many share that name.

    Duplicate names can exist from older runs. Picking the most recently
    updated row keeps drift checks on the rule the script maintains, while the
    count lets callers surface the duplicates instead of silently ignoring them.
    """
    matches = [r for r in rows if r.get("Name") == name]
    if not matches:
        return None, 0

    def stamp(row: dict) -> float:
        for field in ("UpdateTime", "CreateTime"):
            try:
                value = float(row.get(field) or 0)
            except (TypeError, ValueError):
                continue
            if value > 0:
                return value
        return 0.0

    matches.sort(key=stamp, reverse=True)
    return matches[0], len(matches)


def plan(ctx: dict) -> dict:
    if not ctx.get("alert", {}).get("enabled", True):
        return {"actions": [], "skipped": [], "notificationPolicy": {}, "status": "skipped",
                "reason": "alert.enabled=false"}
    contacts = inspect_contacts(ctx)
    policy = resolve_policy(ctx, allow_create=False, group_id=contacts.get("groupId") or None)
    wanted, skipped = desired_rules(ctx, policy.get("id") or "")
    by_type = {"vmp": list_rules(ctx["region"], "vmp"),
               "cloudmonitor": list_rules(ctx["region"], "cloudmonitor")}
    actions = []
    for rule in wanted:
        existing, dupes = pick_rule(by_type[rule["monitorType"]], rule["name"])
        if existing is None:
            actions.append({"name": rule["name"], "monitorType": rule["monitorType"], "action": "create"})
        else:
            drift = _rule_drift(existing, rule)
            action = "no-op" if not drift else ("enable" if drift == ["enableState"] else "update")
            item = {"name": rule["name"], "monitorType": rule["monitorType"],
                    "action": action, "drift": drift, "id": existing.get("ID")}
            if dupes > 1:
                item["duplicateCount"] = dupes
            actions.append(item)
    if not policy.get("id"):
        actions.insert(0, {"name": policy.get("name"), "monitorType": "notification-policy",
                           "action": "create", "contactGroupId": ctx.get("alert", {}).get("contactGroupId") or "default"})
    for action in contacts.get("actions") or []:
        actions.insert(0, {"name": action, "monitorType": "contact", "action": "create"})
    if contacts.get("configured") and policy.get("binding") == "missing":
        actions.insert(0, {"name": f"bind {contacts['groupName']} to {policy.get('name') or policy.get('id')}",
                           "monitorType": "contact", "action": "update"})
    return {"actions": actions, "skipped": skipped, "notificationPolicy": policy,
            "contacts": contacts}


def _enable_rule(ctx: dict, existing: dict, rule: dict) -> None:
    """Re-enable a disabled rule through the dedicated enable entry.

    alert.rule.update must not be used to flip enable state (see alertcenter
    alert-rule-operations); it carries no EnableState and would leave the rule
    disabled, so verify would never converge.
    """
    payload = {"ids": [existing["ID"]], "monitor_type": rule["monitorType"]}
    if rule["monitorType"] == "vmp":
        payload["regions"] = [ctx["region"]]
    run(ctx["region"], "alert.rule.enable", payload, write=True, timeout=120)


def apply(ctx: dict) -> dict:
    if not ctx.get("alert", {}).get("enabled", True):
        return {"results": [], "skipped": [], "notificationPolicy": {}, "status": "skipped",
                "reason": "alert.enabled=false"}
    contacts = ensure_contacts(ctx)
    policy = resolve_policy(ctx, allow_create=True, group_id=contacts.get("groupId") or None)
    errors = _contact_binding_errors(policy, contacts)
    if errors:
        return {"results": [], "skipped": [], "notificationPolicy": policy,
                "contacts": contacts, "status": "failed", "errors": errors}
    wanted, skipped = desired_rules(ctx, policy.get("id") or "")
    if wanted and not policy.get("id"):
        raise AlertError("notification policy id is empty; refusing to create rules without NotifyPolicySource")
    by_type = {"vmp": list_rules(ctx["region"], "vmp"),
               "cloudmonitor": list_rules(ctx["region"], "cloudmonitor")}
    results = []
    for rule in wanted:
        existing, dupes = pick_rule(by_type[rule["monitorType"]], rule["name"])
        if existing is None:
            data = run(ctx["region"], "alert.rule.create", rule["payload"], write=True, timeout=120)
            result = data.get("Result") or {}
            ids = result.get("Data") if isinstance(result.get("Data"), list) else []
            rule_id = (ids[0] if ids else "") or result.get("ID") or ""
            results.append({"name": rule["name"], "monitorType": rule["monitorType"],
                            "action": "create", "id": rule_id})
            continue
        drift = _rule_drift(existing, rule)
        if not drift:
            item = {"name": rule["name"], "monitorType": rule["monitorType"],
                    "action": "no-op", "id": existing.get("ID")}
            if dupes > 1:
                item["duplicateCount"] = dupes
            results.append(item)
            continue
        if rule["monitorType"] == "vmp" and ((existing.get("Rules") or {}).get("VMP") or {}).get("GroupId"):
            raise AlertError(f"{rule['name']} is bound to a VMP rule group; update it through the group")
        config_drift = [d for d in drift if d != "enableState"]
        if config_drift:
            body = rule["payload"]["Rules"]
            run(ctx["region"], "alert.rule.update",
                {"ID": existing.get("ID"), "Name": rule["name"], "Rules": body}, write=True, timeout=120)
        if "enableState" in drift:
            _enable_rule(ctx, existing, rule)
        action = "update" if config_drift else "enable"
        item = {"name": rule["name"], "monitorType": rule["monitorType"],
                "action": action, "id": existing.get("ID"), "drift": drift}
        if dupes > 1:
            item["duplicateCount"] = dupes
        results.append(item)
    return {"results": results, "skipped": skipped, "notificationPolicy": policy,
            "contacts": contacts, "status": "ok", "errors": []}


def apply_contacts(ctx: dict) -> dict:
    """Add contacts and bind the managed group without touching existing rules."""
    if not ctx.get("alert", {}).get("enabled", True):
        return {"status": "skipped", "reason": "alert.enabled=false", "contacts": {},
                "notificationPolicy": {}}
    contacts = ensure_contacts(ctx)
    policy = resolve_policy(ctx, allow_create=True, group_id=contacts.get("groupId") or None)
    errors = _contact_binding_errors(policy, contacts)
    ok = bool(policy.get("id")) and not errors
    return {"status": "ok" if ok else "failed", "contacts": contacts,
            "notificationPolicy": policy, "errors": errors}


def _contact_binding_errors(policy: dict, contacts: dict) -> list[dict]:
    if not contacts.get("configured"):
        return []
    if policy.get("binding") in ("bound", "updated"):
        return []
    return [{"error_code": "ALERT_CONTACT_BINDING_FAILED",
             "error": policy.get("warning") or
             "contact group is not bound to the notification policy"}]


def teardown(ctx: dict, allow_delete: bool = False) -> dict:
    """Delete the rules this context owns, matched by exact rule name.

    Used for disposable verification contexts and rollback. Without
    ``allow_delete`` it only reports the targets. The notification policy and
    anything outside the exact desired names are left untouched.
    """
    if not ctx.get("alert", {}).get("enabled", True):
        return {"status": "skipped", "reason": "alert.enabled=false", "targets": []}
    policy = resolve_policy(ctx, allow_create=False)
    wanted, _ = desired_rules(ctx, policy.get("id") or "")
    names = {rule["name"] for rule in wanted}
    targets = []
    for monitor_type in ("vmp", "cloudmonitor"):
        for row in list_rules(ctx["region"], monitor_type):
            if row.get("Name") in names:
                targets.append({"name": row.get("Name"), "id": row.get("ID"),
                                "monitorType": monitor_type})
    if not allow_delete:
        return {"status": "ok", "mode": "dry-run", "targets": targets, "deleted": [], "failed": []}
    deleted, failed = [], []
    for target in targets:
        try:
            run(ctx["region"], "alert.rule.delete", {"ids": [target["id"]]}, write=True, timeout=120)
            deleted.append(target)
        except AlertError as exc:
            failed.append({**target, "error": str(exc)[:300]})
    left = []
    for monitor_type in ("vmp", "cloudmonitor"):
        ids = {t["id"] for t in deleted if t["monitorType"] == monitor_type}
        if not ids:
            continue
        for row in list_rules(ctx["region"], monitor_type):
            if row.get("ID") in ids:
                left.append(row.get("ID"))
    status = "ok" if not failed and not left else "failed"
    return {"status": status, "mode": "delete", "targets": targets, "deleted": deleted,
            "failed": failed, "stillPresent": left}


def verify(ctx: dict) -> dict:
    if not ctx.get("alert", {}).get("enabled", True):
        return {"rules": [], "skipped": [], "failedRules": [], "notification": {},
                "status": "skipped", "reason": "alert.enabled=false"}
    contacts = inspect_contacts(ctx)
    policy = resolve_policy(ctx, allow_create=False, group_id=contacts.get("groupId") or None)
    wanted, skipped = desired_rules(ctx, policy.get("id") or "")
    by_type = {"vmp": list_rules(ctx["region"], "vmp"),
               "cloudmonitor": list_rules(ctx["region"], "cloudmonitor")}
    rules = []
    failed = []
    for rule in wanted:
        existing, dupes = pick_rule(by_type[rule["monitorType"]], rule["name"])
        item = {"name": rule["name"], "monitorType": rule["monitorType"], "found": bool(existing)}
        if dupes > 1:
            item["duplicateCount"] = dupes
        if existing:
            item["id"] = existing.get("ID")
            item["enableState"] = existing.get("EnableState")
            drift = _rule_drift(existing, rule)
            item["drift"] = drift
            item["ok"] = not drift
        else:
            item["ok"] = False
            item["error"] = "rule missing after apply"
        if rule["monitorType"] == "vmp":
            try:
                data = run(ctx["region"], "vmp.query",
                           {"workspace_id": ctx["vmp"]["workspaceId"], "promql": rule["check"]["promql"]})
                series = (data.get("data") or {}).get("result") or []
                item["series"] = len(series)
                item["queryOk"] = True
            except AlertError as exc:
                item["series"] = 0
                item["queryOk"] = False
                item["queryError"] = str(exc)[:200]
                item["ok"] = False  # a PromQL that cannot run is a configuration failure
        if not item.get("ok"):
            failed.append(item["name"])
        rules.append(item)
    bound = policy.get("binding") == "bound"
    if not policy.get("id"):
        delivery = "missing notification policy"
        delivery_ready = False
    elif contacts.get("configured"):
        if not bound:
            delivery = ("unconfigured: notification policy is not bound to the managed contact group "
                        f"{contacts.get('groupName')}")
            delivery_ready = False
        elif contacts.get("deliveryReady"):
            delivery = (f"configured: {contacts['activatedCount']}/{contacts['configured']} contact(s) "
                        f"activated via {','.join(policy.get('channels') or [])}")
            delivery_ready = True
        else:
            pending = contacts.get("activatedCount", 0)
            delivery = (f"pending_verification: {pending}/{contacts['configured']} contact(s) activated; "
                        "open the verification email/SMS for every pending contact, then rerun verify")
            delivery_ready = False
    elif policy.get("contactCount"):
        delivery = f"configured: {policy['contactCount']} contact(s) via {','.join(policy.get('channels') or [])}"
        delivery_ready = True
    else:
        delivery = ("unconfigured: policy has no contacts; add contacts to the bound contact group "
                    "in the console to receive alerts")
        delivery_ready = False
    notification = {"policy": policy, "delivery": delivery,
                    "deliveryReady": delivery_ready, "contacts": contacts}
    if not contacts.get("configured") and not policy.get("contactCount"):
        # Recommended, not required: the run still passes, but the report tells the
        # caller to add a recipient so alerts are not silently undeliverable.
        notification["recommendation"] = {
            "code": "ALERT_CONTACTS_NOT_CONFIGURED",
            "message": ("建议配置 alert.contactFile 后执行 `onboard.py contacts`，让告警可以送达；"
                        "该项是建议项，不阻断可观测接入"),
        }
    return {"rules": rules, "skipped": skipped, "failedRules": failed,
            "notification": notification,
            "status": "ok" if not failed and policy.get("id") else "failed"}
