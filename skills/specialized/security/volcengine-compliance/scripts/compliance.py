#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""火山引擎合规最佳实践助手。

只读能力：
- recommend : 合规推荐（只读）。根据用户诉求（合规标准 / 关键词 / 关注风险等级），
              从火山引擎官方内置的合规包模板里推荐该开启哪些，并标出哪些已经开过，
              避免重复部署。
- overview  : 合规总览（只读）。汇总账号当前的合规态势——把全部已生效规则/合规包
              （官方内置 + 用户自定义都算）的评估结果，按类别（法规 / 最佳实践 /
              自定义）与严重度聚合成一份总览报告（md / csv / json）。
- resource  : 资源检索、配置变更对比与时间线查询（只读）。支持按条件检索单账号或
              账号组资源，查看资源详情、统一时间线（配置变更 + 合规评估）及任意
              两次快照的配置差异。

包含写操作的能力（写操作需 --confirm）：
- apply     : 部署合规包（**写操作，需 --confirm**）。把 recommend 选中的官方内置
              模板真正部署为合规包；必要时先启用配置记录器。不加 --confirm 只 dry-run。
- delivery  : 管理配置审计投递渠道。list / show 为只读；create / update / enable /
              disable / delete 属写操作，不加 --confirm 只预览。

写操作边界：apply / enable-recorder 以及 delivery 的写操作会改变账号状态，必须显式 --confirm
才执行；recommend / overview / resource 永远只读。合规「报告」与「资源修复」严格分离——
本工具不修改任何具体资源配置。

鉴权见 references/auth.md；本工具仅通过 `ve config <Action>` 调用，依赖调用方已完成
`ve` 鉴权。stdout 只承载结构化结果 / 产物路径，进度与诊断走 stderr。
"""

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

MAX_RESULTS = 100
BATCH = 100
RETRY = 2

# 内置合规包模板标签 -> 合规类别（用于报告分组与推荐过滤）。
LABEL_TO_CATEGORY = {"Law": "法规合规", "BestPractice": "最佳实践"}
CUSTOM_CATEGORY = "自定义"

# 规则风险等级 -> 报告严重度（四档）。
RISK_TO_SEVERITY = {"High": "Critical", "Medium": "High", "Low": "Medium"}
SEVERITY_ORDER = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1, "Unknown": 0}

# 资源变更事件与合规状态中文标签。
RESOURCE_EVENT_LABELS = {
    "Discovered": "首次发现",
    "Update": "配置更新",
    "Deleted": "资源删除",
}
COMPLIANCE_LABELS = {
    "Compliant": "合规",
    "NonCompliant": "不合规",
    "NotApplicable": "不适用",
    "InsufficientData": "数据不足",
}
TIMESTAMP_ONLY_FIELDS = {
    "UpdatedTime",
    "UpdateTime",
    "ModifyTime",
    "ModifiedTime",
    "LastModifiedTime",
    "LastUpdateTime",
}


def _eprint(*args):
    """进度/诊断打到 stderr，保持 stdout 只承载结构化结果。"""
    print(*args, file=sys.stderr, flush=True)


def ve_config(action, body, retries=RETRY):
    """调用 `ve config <action> --body <json>` 并解析 JSON 响应。

    步骤：
    1. 组装命令，body 以 JSON 传入（火山 CLI 统一 --body）。
    2. 失败按 RETRY 重试，覆盖后端偶发抖动。
    3. 解析 stdout；顶层 ResponseMetadata.Error 非空则抛出带 Action 的异常。
    """
    payload = json.dumps(body, ensure_ascii=False)
    last_err = None
    for attempt in range(retries + 1):
        proc = subprocess.run(
            ["ve", "config", action, "--body", payload],
            capture_output=True,
            text=True,
        )
        out = proc.stdout.strip()
        if proc.returncode == 0 and out:
            try:
                data = json.loads(out)
            except json.JSONDecodeError:
                last_err = f"[{action}] 响应不是合法 JSON：{out[:500]}"
            else:
                err = data.get("ResponseMetadata", {}).get("Error")
                if err:
                    raise RuntimeError(
                        f"[{action}] 接口错误 Code={err.get('Code')} "
                        f"Message={err.get('Message')}"
                    )
                return data.get("Result", {}) or {}
        else:
            last_err = f"[{action}] 退出码={proc.returncode} stderr={proc.stderr.strip()[:500]}"
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{last_err}（已重试 {retries} 次）")


# ------------------------- 分页通用 -------------------------


def _paginate(action, body, item_key):
    """通用分页：反复调用 action 直到 NextToken 为空，聚合 item_key 列表。"""
    items = []
    next_token = ""
    while True:
        req = dict(body)
        req["MaxResults"] = MAX_RESULTS
        if next_token:
            req["NextToken"] = next_token
        result = ve_config(action, req)
        items.extend(result.get(item_key, []) or [])
        next_token = result.get("NextToken") or ""
        if not next_token:
            break
    return items


# ------------------------- 合规知识：内置模板 -------------------------


def list_builtin_templates(risk_levels=None):
    """列出官方内置合规包模板（带 Law / BestPractice 标签的即官方基线）。

    步骤：
    1. 分页拉取 ListConformancePackTemplates（服务端只返回 Released 模板）。
    2. 可选按 RiskLevel 过滤。
    3. 只保留带 Law / BestPractice 标签的官方模板；标签映射为合规类别。
    """
    body = {}
    if risk_levels:
        body["RiskLevel"] = risk_levels
    templates = []
    for t in _paginate("ListConformancePackTemplates", body, "ConformancePackTemplates"):
        labels = t.get("Labels", []) or []
        categories = [LABEL_TO_CATEGORY[l] for l in labels if l in LABEL_TO_CATEGORY]
        if not categories:
            continue
        templates.append(
            {
                "ConformancePackTemplateId": t.get("ConformancePackTemplateId"),
                "Name": t.get("Name", ""),
                "RiskLevel": t.get("RiskLevel", ""),
                "Description": t.get("Description", ""),
                "Labels": labels,
                "Categories": categories,
                "RuleTemplateCount": len(t.get("RuleTemplates", []) or []),
            }
        )
    return templates


def deployed_template_ids():
    """返回账号里已部署合规包所引用的模板 ID 集合（用于「已开启」标注）。"""
    ids = set()
    for p in _paginate("ListConformancePacks", {}, "ConformancePacks"):
        tid = p.get("ConformancePackTemplateId")
        if tid:
            ids.add(tid)
    return ids


# ------------------------- 合规推荐 -------------------------


def recommend(standard=None, keyword=None, risk_levels=None):
    """根据用户诉求推荐该开启的官方内置合规基线（只读）。

    步骤：
    1. 拉取官方内置模板目录（可选按风险等级过滤）。
    2. 按合规标准（Law / BestPractice 类别）与关键词过滤出候选。
    3. 对比账号已部署模板，给每条候选标注是否已开启。
    4. 已开启的排后、未开启的排前，便于优先推荐新增覆盖。
    """
    templates = list_builtin_templates(risk_levels)
    deployed = deployed_template_ids()
    kw = (keyword or "").strip().lower()
    want_category = LABEL_TO_CATEGORY.get(standard) if standard else None

    recs = []
    for t in templates:
        if want_category and want_category not in t["Categories"]:
            continue
        if kw and kw not in (t["Name"] + t["Description"]).lower():
            continue
        t = dict(t)
        t["AlreadyEnabled"] = t["ConformancePackTemplateId"] in deployed
        recs.append(t)

    recs.sort(key=lambda r: (r["AlreadyEnabled"], r["Name"]))
    return recs


# ------------------------- 部署预案与执行 -------------------------


def describe_rule_templates(template_ids):
    """批量拉取规则模板详情，返回 TemplateId -> 详情（含 Source / Parameters / AllowedEffects）。"""
    details = {}
    for i in range(0, len(template_ids), BATCH):
        batch = template_ids[i : i + BATCH]
        result = ve_config("DescribeRuleTemplates", {"TemplateIds": batch})
        for t in result.get("Templates", []) or []:
            details[t.get("TemplateId")] = t
    return details


def build_plan(template_id, name):
    """针对一个内置模板，生成 CreateConformancePack 的完整请求预案（只读）。

    步骤：
    1. 拉取合规包模板详情，拿到其包含的规则模板 ID 列表。
    2. 批量拉规则模板详情，为每个规则模板生成一条 RuleOverrides：
       - Name / RiskLevel 继承模板；
       - Effect 优先取 Audit（纯审计，避免自动修正误改用户资源）；
       - InputParameters 用必填参数的 DefaultValue 预填（缺省登记为待补）。
    3. 组装 CreateConformancePack body，返回预案 + 缺参提示。
    """
    detail = ve_config(
        "DescribeConformancePackTemplates",
        {"ConformancePackTemplateIds": [template_id]},
    )
    tpls = detail.get("ConformancePackTemplates", []) or []
    if not tpls:
        raise RuntimeError(f"未找到合规包模板 {template_id}（可能不可见或非 Released）")
    pack_tpl = tpls[0]
    rule_tpl_ids = pack_tpl.get("RuleTemplates", []) or []
    rule_details = describe_rule_templates(rule_tpl_ids) if rule_tpl_ids else {}

    overrides = []
    missing_params = []
    for rid in rule_tpl_ids:
        rt = rule_details.get(rid, {})
        allowed = rt.get("AllowedEffects", []) or []
        effect = "Audit" if "Audit" in allowed else (allowed[0] if allowed else "")
        input_params = {}
        for p in rt.get("Parameters", []) or []:
            if not p.get("IsCompulsory"):
                continue
            if p.get("DefaultValue") is not None:
                input_params[p["Name"]] = p["DefaultValue"]
            else:
                missing_params.append({"RuleTemplateId": rid, "Parameter": p.get("Name")})
        overrides.append(
            {
                "RuleTemplateId": rid,
                "Effect": effect,
                "Name": (rt.get("TemplateName") or f"rule-{rid[:8]}")[:100],
                "Description": rt.get("Description", "")[:100],
                "RiskLevel": rt.get("RiskLevel") or pack_tpl.get("RiskLevel") or "Medium",
                "InputParameters": input_params,
            }
        )

    body = {
        "Name": name,
        "Description": (pack_tpl.get("Description") or name)[:100],
        "RiskLevel": pack_tpl.get("RiskLevel") or "Medium",
        "ConformancePackTemplateId": template_id,
        "RuleOverrides": overrides,
    }
    return {
        "CreateConformancePackBody": body,
        "BaselineName": pack_tpl.get("Name", ""),
        "RuleTemplateCount": len(rule_tpl_ids),
        "MissingCompulsoryParameters": missing_params,
    }


def recorder_status():
    """查询配置记录器状态，返回记录器列表（空表示未启用）。"""
    result = ve_config("DescribeConfigurationRecorders", {"MaxResults": MAX_RESULTS})
    return result.get("ConfigurationRecorders", result.get("Recorders", [])) or []


def enable_recorder(confirm):
    """开启配置记录器（写操作，需 confirm）。

    步骤：
    1. PutConfigurationRecorder 全量资源类型（IncludeAllResourceTypes=true）。
    2. StartConfigurationRecorder 启动记录。
    未 confirm 时只返回将要执行的动作说明。
    """
    actions = [
        ("PutConfigurationRecorder", {"IncludeAllResourceTypes": True}),
        ("StartConfigurationRecorder", {}),
    ]
    if not confirm:
        return {"DryRun": True, "WouldRun": [a for a, _ in actions]}
    for action, body in actions:
        ve_config(action, body)
    return {"DryRun": False, "Ran": [a for a, _ in actions]}


def apply_pack(plan, confirm):
    """按预案部署合规包（写操作，需 confirm）。

    步骤：
    1. 若有缺失必填参数，拒绝执行并提示补齐。
    2. 未 confirm 时只回显将要创建的合规包摘要（dry-run）。
    3. confirm 时调用 CreateConformancePack，返回新合规包 ID。
    """
    if plan.get("MissingCompulsoryParameters"):
        raise RuntimeError(
            "存在缺省的必填参数，请补齐 InputParameters 后再部署："
            + json.dumps(plan["MissingCompulsoryParameters"], ensure_ascii=False)
        )
    body = plan["CreateConformancePackBody"]
    if not confirm:
        return {
            "DryRun": True,
            "WouldCreate": {
                "Name": body["Name"],
                "TemplateId": body["ConformancePackTemplateId"],
                "Rules": len(body.get("RuleOverrides", [])),
            },
        }
    result = ve_config("CreateConformancePack", body)
    return {"DryRun": False, "ConformancePackId": result.get("ConformancePackId")}


# ------------------------- 合规总览：来源/类别归类 -------------------------


def load_rules(conformance_pack_id=None):
    """加载账号内已生效规则，返回 RuleId -> 规则元信息（含所属合规包/模板）。"""
    body = {"RuleStatus": ["Enabled"]}
    if conformance_pack_id:
        body["ConformancePackId"] = conformance_pack_id
    rules = {}
    for r in _paginate("ListRules", body, "Rules"):
        rid = r.get("RuleId")
        if rid:
            rules[rid] = {
                "RuleId": rid,
                "RuleName": r.get("RuleName", ""),
                "RiskLevel": r.get("RiskLevel", ""),
                "ConformancePackId": r.get("ConformancePackId", ""),
                "RuleTemplateId": r.get("RuleTemplateId", ""),
                "Effect": r.get("Effect", ""),
            }
    return rules


def build_category_index():
    """建立「合规包 ID -> 合规类别」映射，用于给规则归类（法规 / 最佳实践 / 自定义）。

    步骤：
    1. 拉取账号已部署合规包，得到 合规包 ID -> 模板 ID。
    2. 拉取官方内置模板目录，得到 模板 ID -> 类别（Law/BestPractice）。
    3. 合成 合规包 ID -> 类别；命中官方模板的归对应类别，其余归自定义。
    """
    pack_to_template = {}
    for p in _paginate("ListConformancePacks", {}, "ConformancePacks"):
        pack_to_template[p.get("ConformancePackId")] = p.get("ConformancePackTemplateId")
    template_categories = {
        t["ConformancePackTemplateId"]: t["Categories"] for t in list_builtin_templates()
    }
    pack_category = {}
    for pack_id, tid in pack_to_template.items():
        cats = template_categories.get(tid)
        pack_category[pack_id] = cats[0] if cats else CUSTOM_CATEGORY
    return pack_category


def classify_rule(rule, pack_category):
    """给规则判定合规类别与来源。

    规则：
    1. 规则所属合规包命中官方内置模板 -> 对应类别（法规 / 最佳实践），来源 BuiltIn。
    2. 否则归自定义类别，来源 Custom。
    """
    category = pack_category.get(rule["ConformancePackId"], CUSTOM_CATEGORY)
    source = "BuiltIn" if category in LABEL_TO_CATEGORY.values() else "Custom"
    return category, source


# ------------------------- 评估结果读取 -------------------------


def compliance_by_rules(rule_ids):
    """批量查询按规则聚合的合规统计，返回 RuleId -> {状态: 数量}。"""
    stats = {}
    for i in range(0, len(rule_ids), BATCH):
        batch = rule_ids[i : i + BATCH]
        result = ve_config("DescribeComplianceByRules", {"RuleIds": batch})
        for item in result.get("ComplianceByRules", []) or []:
            rid = item.get("RuleId")
            counts = {}
            for s in item.get("Compliance", {}).get("ComplianceStatistics", []) or []:
                ctype = s.get("ComplianceType")
                if ctype:
                    counts[ctype] = counts.get(ctype, 0) + int(s.get("Count", 0))
            if rid:
                stats[rid] = counts
    return stats


def noncompliant_resources(rule_id, limit):
    """分页拉取某规则下不合规资源明细（ComplianceTypes=NonCompliant，天然排除豁免）。"""
    resources = []
    next_token = ""
    while True:
        body = {
            "RuleId": rule_id,
            "ComplianceTypes": ["NonCompliant"],
            "MaxResults": MAX_RESULTS,
        }
        if next_token:
            body["NextToken"] = next_token
        result = ve_config("ListEvaluationResults", body)
        for e in result.get("EvaluationResults", []) or []:
            resources.append(
                {
                    "AccountId": e.get("AccountId", ""),
                    "ResourceId": e.get("ResourceId", ""),
                    "ResourceType": e.get("ResourceType", ""),
                    "Region": e.get("Region", ""),
                    "Annotation": e.get("Annotation", ""),
                }
            )
        next_token = result.get("NextToken") or ""
        if not next_token or (limit and len(resources) >= limit):
            break
    return resources[:limit] if limit else resources


def build_findings(rules, stats, pack_category, max_resources, no_detail):
    """把规则 + 合规统计聚合成 findings，并标注类别与来源（只保留有不合规资源的规则）。"""
    findings = []
    for rid, rule in rules.items():
        counts = stats.get(rid, {})
        non_compliant = counts.get("NonCompliant", 0)
        if non_compliant <= 0:
            continue
        category, source = classify_rule(rule, pack_category)
        findings.append(
            {
                "RuleId": rid,
                "RuleName": rule["RuleName"],
                "RiskLevel": rule["RiskLevel"] or "Unknown",
                "Severity": RISK_TO_SEVERITY.get(rule["RiskLevel"], "Unknown"),
                "Category": category,
                "Source": source,
                "ConformancePackId": rule["ConformancePackId"],
                "NonCompliantCount": non_compliant,
                "CompliantCount": counts.get("Compliant", 0),
                "Resources": [] if no_detail else noncompliant_resources(rid, max_resources),
            }
        )
    findings.sort(
        key=lambda f: (SEVERITY_ORDER.get(f["Severity"], 0), f["NonCompliantCount"]),
        reverse=True,
    )
    return findings


def summarize(findings, rules):
    """生成总览摘要（评估规则数、不合规规则数、严重度分布、类别分布、不合规资源总数）。"""
    by_sev, by_cat = {}, {}
    total = 0
    for f in findings:
        by_sev[f["Severity"]] = by_sev.get(f["Severity"], 0) + 1
        by_cat[f["Category"]] = by_cat.get(f["Category"], 0) + 1
        total += f["NonCompliantCount"]
    return {
        "EvaluatedRules": len(rules),
        "NonCompliantRules": len(findings),
        "NonCompliantResources": total,
        "BySeverity": by_sev,
        "ByCategory": by_cat,
        "GeneratedAt": datetime.now(timezone.utc).astimezone().isoformat(),
    }


# ------------------------- 报告渲染 -------------------------


def render_markdown(summary, findings, scope_label):
    """把摘要 + findings 渲染成 markdown 总览报告（按合规类别分节）。"""
    buf = io.StringIO()
    buf.write("# 火山引擎合规总览报告\n\n")
    buf.write(f"- 评估范围：{scope_label}\n")
    buf.write(f"- 生成时间：{summary['GeneratedAt']}\n")
    buf.write(f"- 评估规则数：{summary['EvaluatedRules']}\n")
    buf.write(f"- 不合规规则数：{summary['NonCompliantRules']}\n")
    buf.write(f"- 不合规资源总数：{summary['NonCompliantResources']}\n\n")

    buf.write("## 严重度分布\n\n| 严重度 | 不合规规则数 |\n| --- | --- |\n")
    for sev in ["Critical", "High", "Medium", "Low", "Unknown"]:
        if summary["BySeverity"].get(sev):
            buf.write(f"| {sev} | {summary['BySeverity'][sev]} |\n")

    buf.write("\n## 类别分布\n\n| 合规类别 | 不合规规则数 |\n| --- | --- |\n")
    for cat, cnt in summary["ByCategory"].items():
        buf.write(f"| {cat} | {cnt} |\n")

    buf.write("\n## 不合规明细\n\n")
    if not findings:
        buf.write("未发现不合规规则。\n")
        return buf.getvalue()

    # 按合规类别分节，节内已按严重度降序。
    categories = [CUSTOM_CATEGORY if c not in LABEL_TO_CATEGORY.values() else c
                  for c in dict.fromkeys(f["Category"] for f in findings)]
    for cat in dict.fromkeys(categories):
        group = [f for f in findings if f["Category"] == cat]
        if not group:
            continue
        buf.write(f"### 合规类别：{cat}\n\n")
        for f in group:
            buf.write(f"#### [{f['Severity']}] {f['RuleName'] or f['RuleId']} (`{f['RuleId']}`)\n\n")
            buf.write(f"- 风险等级：{f['RiskLevel']}　来源：{f['Source']}　"
                      f"所属合规包：{f['ConformancePackId'] or '-'}\n")
            buf.write(f"- 不合规资源：{f['NonCompliantCount']}　合规资源：{f['CompliantCount']}\n")
            if f["Resources"]:
                buf.write("\n| 账号 | 资源 ID | 资源类型 | 地域 | 说明 |\n"
                          "| --- | --- | --- | --- | --- |\n")
                for r in f["Resources"]:
                    anno = (r["Annotation"] or "").replace("\n", " ").replace("|", "\\|")
                    buf.write(
                        f"| {r['AccountId']} | {r['ResourceId']} | {r['ResourceType']} "
                        f"| {r['Region']} | {anno} |\n"
                    )
            buf.write("\n")
    return buf.getvalue()


def render_csv(findings):
    """把不合规资源逐行展开成 CSV。"""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Severity", "RiskLevel", "Category", "Source", "RuleId", "RuleName",
                "ConformancePackId", "AccountId", "ResourceId", "ResourceType",
                "Region", "Annotation"])
    for f in findings:
        rows = f["Resources"] or [None]
        for r in rows:
            w.writerow([
                f["Severity"], f["RiskLevel"], f["Category"], f["Source"],
                f["RuleId"], f["RuleName"], f["ConformancePackId"],
                r["AccountId"] if r else "",
                r["ResourceId"] if r else f"({f['NonCompliantCount']} non-compliant)",
                r["ResourceType"] if r else "",
                r["Region"] if r else "",
                (r["Annotation"] or "").replace("\n", " ") if r else "",
            ])
    return buf.getvalue()


def write_artifacts(summary, findings, scope_label, out_dir):
    """把 md / csv / json 三份产物落盘并返回路径。"""
    out_dir = out_dir or tempfile.mkdtemp(prefix="volc-compliance-")
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    paths = {}
    md = os.path.join(out_dir, f"compliance-overview-{ts}.md")
    with open(md, "w", encoding="utf-8") as fp:
        fp.write(render_markdown(summary, findings, scope_label))
    paths["md"] = md
    csvp = os.path.join(out_dir, f"compliance-findings-{ts}.csv")
    with open(csvp, "w", encoding="utf-8", newline="") as fp:
        fp.write(render_csv(findings))
    paths["csv"] = csvp
    jsonp = os.path.join(out_dir, f"compliance-overview-{ts}.json")
    with open(jsonp, "w", encoding="utf-8") as fp:
        json.dump({"Summary": summary, "Findings": findings}, fp, ensure_ascii=False, indent=2)
    paths["json"] = jsonp
    return paths


# ------------------------- 资源检索 / 时间线 / 配置变更对比 -------------------------


def _split_csv(values):
    """展开逗号分隔或重复传入的过滤参数列表。"""
    out = []
    for raw in values or []:
        for item in str(raw).split(","):
            item = item.strip()
            if item:
                out.append(item)
    return out


def _local_tz():
    return datetime.now().astimezone().tzinfo


def _parse_time_bound(value, is_end=False):
    """解析用户传入的日期或时间字符串，返回带时区的 datetime。"""
    text = (value or "").strip()
    if not text:
        return None
    tz = _local_tz()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        dt = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=tz)
        if is_end:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt
    normalized = text.replace(" ", "T")
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise RuntimeError(
            f"时间格式无效：{value}。请使用 YYYY-MM-DD 或 ISO 8601 格式（如 2026-11-24T16:00:00+08:00）。"
        ) from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt


def _resolve_time_range(start_str="", end_str="", days=None, default_days=30):
    """解析并校验时间线查询的时间窗口，返回 (start_dt, end_dt)。"""
    now = datetime.now().astimezone().replace(microsecond=0)
    if start_str or end_str:
        end_dt = _parse_time_bound(end_str, is_end=True) if end_str else now
        if end_dt > now:
            _eprint(f"提示：结束时间晚于当前时间，已自动截断为 {now.isoformat()}。")
            end_dt = now
        if start_str:
            start_dt = _parse_time_bound(start_str, is_end=False)
        else:
            span = days if days is not None else default_days
            start_dt = (end_dt - timedelta(days=span)).replace(hour=0, minute=0, second=0)
    else:
        span = days if days is not None else default_days
        if span < 0:
            raise RuntimeError("--days 不能为负数。")
        end_dt = now
        if span == 0:
            start_dt = now.replace(hour=0, minute=0, second=0)
        else:
            start_dt = (now - timedelta(days=span)).replace(hour=0, minute=0, second=0)

    if start_dt > end_dt:
        raise RuntimeError(
            f"开始时间（{start_dt.isoformat()}）晚于结束时间（{end_dt.isoformat()}）。"
        )
    date_diff = (end_dt.date() - start_dt.date()).days
    if date_diff > 89:
        _eprint(
            f"提示：当前时间跨度为 {date_diff + 1} 天，超过控制台默认 90 天限制，接口可能只返回保留期内的记录。"
        )
    return start_dt, end_dt


def _format_local_time(ts_str):
    """把接口返回的时间字符串格式化为本地时区可读时间（保留原值兜底）。"""
    if not ts_str:
        return ""
    try:
        dt = _parse_time_bound(ts_str)
        return dt.astimezone(_local_tz()).strftime("%Y-%m-%d %H:%M:%S %z")
    except RuntimeError:
        return ts_str


def _sort_key_time(ts_str):
    """用于时间线倒序排序的时间戳键。"""
    if not ts_str:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        return _parse_time_bound(ts_str).astimezone(timezone.utc)
    except RuntimeError:
        return datetime.min.replace(tzinfo=timezone.utc)


def _match_tag(tags, tag_expr):
    """判断资源 Tags 列表是否命中 key=value 或 key 条件。"""
    if not tag_expr:
        return True
    if "=" in tag_expr:
        want_k, want_v = tag_expr.split("=", 1)
    else:
        want_k, want_v = tag_expr, None
    for t in tags or []:
        if not isinstance(t, dict):
            continue
        k = t.get("Key", "")
        v = t.get("Value", "")
        if k == want_k and (want_v is None or v == want_v):
            return True
    return False


def _fetch_compliance_map(resources, group_id=""):
    """批量查询资源的当前合规状态，返回 (AccountId, Region, ResourceType, ResourceIdentifier) -> ComplianceType。"""
    if not resources:
        return {}
    action = (
        "DescribeAccountGroupComplianceByResources"
        if group_id
        else "DescribeComplianceByResources"
    )
    comp_map = {}
    for i in range(0, len(resources), BATCH):
        batch = resources[i : i + BATCH]
        req_items = [
            {
                "Region": r.get("Region", ""),
                "ResourceId": r.get("ResourceId") or r.get("ResourceIdentifier", ""),
                "ResourceIdentifier": r.get("ResourceIdentifier") or r.get("ResourceId", ""),
                "ResourceType": r.get("ResourceType", ""),
            }
            for r in batch
        ]
        body = {"Resources": req_items}
        if group_id:
            body["AccountGroupId"] = group_id
        res = ve_config(action, body)
        for item in res.get("ComplianceByResources", []) or []:
            comp = item.get("Compliance") or {}
            key = (
                str(item.get("AccountId", "")),
                item.get("Region", ""),
                item.get("ResourceType", ""),
                item.get("ResourceIdentifier", ""),
            )
            comp_map[key] = comp.get("ComplianceType", "")
    return comp_map


def search_resources(
    group_id="",
    account_id="",
    status="",
    resource_types=None,
    regions=None,
    resource_ids=None,
    name="",
    keyword="",
    tag="",
    compliance="",
    limit=50,
):
    """检索配置审计已发现的资源（只读），支持单账号与账号组。"""
    action = (
        "ListAccountGroupDiscoveredResources" if group_id else "ListDiscoveredResources"
    )
    body = {}
    if group_id:
        body["AccountGroupId"] = group_id
        if account_id:
            body["ResourceAccountId"] = int(account_id)
    if status:
        body["ResourceStatus"] = status
    if resource_types:
        body["ResourceTypes"] = resource_types
    if regions:
        body["Regions"] = regions
    if resource_ids:
        body["ResourceIdentifiers"] = resource_ids
    if name:
        body["ResourceName"] = name

    raw_items = _paginate(action, body, "ResourceList")

    if not raw_items and resource_ids:
        alt_body = dict(body)
        alt_body.pop("ResourceIdentifiers", None)
        alt_body["ResourceIds"] = resource_ids
        raw_items = _paginate(action, alt_body, "ResourceList")

    kw = (keyword or "").strip().lower()
    filtered = []
    for r in raw_items:
        if kw:
            haystack = " ".join(
                [
                    str(r.get("ResourceId") or ""),
                    str(r.get("ResourceIdentifier") or ""),
                    str(r.get("ResourceName") or ""),
                    str(r.get("ResourceType") or ""),
                ]
            ).lower()
            if kw not in haystack:
                continue
        if tag and not _match_tag(r.get("Tags"), tag):
            continue
        filtered.append(r)

    comp_map = {}
    if compliance:
        comp_map = _fetch_compliance_map(filtered, group_id=group_id)
        want_comp = compliance.strip()
        filtered = [
            r
            for r in filtered
            if comp_map.get(
                (
                    str(r.get("AccountId", "")),
                    r.get("Region", ""),
                    r.get("ResourceType", ""),
                    r.get("ResourceIdentifier") or r.get("ResourceId", ""),
                ),
                "",
            )
            == want_comp
        ]

    total = len(filtered)
    truncated = bool(limit and limit > 0 and total > limit)
    shown = filtered[:limit] if truncated else filtered

    items = []
    for r in shown:
        rid_ident = r.get("ResourceIdentifier") or r.get("ResourceId", "")
        entry = {
            "AccountId": str(r.get("AccountId", "")),
            "ResourceId": r.get("ResourceId", ""),
            "ResourceIdentifier": rid_ident,
            "ResourceName": r.get("ResourceName", ""),
            "ResourceType": r.get("ResourceType", ""),
            "Region": r.get("Region", ""),
            "IsDeleted": bool(r.get("IsDeleted", False)),
            "Status": "已删除" if r.get("IsDeleted") else "保有中",
            "ProjectName": r.get("ProjectName", ""),
            "Tags": r.get("Tags", []) or [],
        }
        if comp_map:
            ctype = comp_map.get(
                (entry["AccountId"], entry["Region"], entry["ResourceType"], rid_ident),
                "",
            )
            entry["ComplianceType"] = ctype
            entry["ComplianceLabel"] = COMPLIANCE_LABELS.get(ctype, ctype or "-")
        items.append(entry)

    return {
        "Scope": f"account-group:{group_id}" if group_id else "single-account",
        "TotalMatched": total,
        "ReturnedCount": len(items),
        "Truncated": truncated,
        "Resources": items,
    }


def resolve_resource(resource_id, resource_type="", region="", group_id="", account_id=""):
    """根据资源标识自动补全 ResourceType / Region / AccountId（避免重复手填）。"""
    if resource_type and region and (not group_id or account_id):
        return {
            "AccountId": str(account_id or ""),
            "ResourceId": resource_id,
            "ResourceIdentifier": resource_id,
            "ResourceType": resource_type,
            "Region": region,
        }

    res = search_resources(
        group_id=group_id,
        account_id=account_id,
        resource_types=[resource_type] if resource_type else None,
        regions=[region] if region else None,
        resource_ids=[resource_id],
        limit=10,
    )
    matches = res["Resources"]
    if not matches:
        raise RuntimeError(
            f"未找到资源 {resource_id}。请先运行 `resource search` 确认资源标识、类型和地域。"
        )
    if len(matches) > 1:
        candidates = "; ".join(
            f"{m['ResourceIdentifier']} ({m['ResourceType']}, {m['Region']}, 账号 {m['AccountId']})"
            for m in matches[:5]
        )
        raise RuntimeError(
            f"匹配到多个资源，请补充 --type / --region"
            f"{' / --account-id' if group_id else ''}：{candidates}"
        )
    return matches[0]


def get_resource_detail(target, group_id=""):
    """查询单个资源的当前配置与基本属性（只读）。"""
    if group_id:
        if not target.get("AccountId"):
            raise RuntimeError("查询账号组资源详情时必须提供 --account-id。")
        body = {
            "AccountGroupId": group_id,
            "AccountId": int(target["AccountId"]),
            "Region": target["Region"],
            "ResourceIdentifier": target["ResourceIdentifier"],
            "ResourceType": target["ResourceType"],
        }
        return ve_config("GetAccountGroupDiscoveredResource", body)
    body = {
        "Region": target["Region"],
        "ResourceIdentifier": target["ResourceIdentifier"],
        "ResourceType": target["ResourceType"],
    }
    return ve_config("GetDiscoveredResource", body)


def fetch_config_history(target, start_dt=None, end_dt=None, group_id=""):
    """拉取资源的配置历史快照列表（按采集时间倒序）。"""
    action = (
        "GetAccountGroupResourceConfigHistory"
        if group_id
        else "GetResourceConfigHistory"
    )
    body = {
        "Region": target["Region"],
        "ResourceIdentifier": target["ResourceIdentifier"],
        "ResourceType": target["ResourceType"],
    }
    if group_id:
        if not target.get("AccountId"):
            raise RuntimeError("查询账号组资源配置历史时必须提供 --account-id。")
        body["AccountGroupId"] = group_id
        body["AccountId"] = int(target["AccountId"])
    if start_dt:
        body["StartTime"] = start_dt.isoformat()
    if end_dt:
        body["EndTime"] = end_dt.isoformat()
    items = _paginate(action, body, "ConfigurationItems")
    items.sort(key=lambda x: _sort_key_time(x.get("ConfigurationCaptureTime", "")), reverse=True)
    return items


def fetch_compliance_history(target, start_dt, end_dt, group_id=""):
    """拉取资源的合规评估历史（按时间倒序）。"""
    action = (
        "GetAccountGroupComplianceHistory" if group_id else "GetComplianceHistory"
    )
    body = {
        "Region": target["Region"],
        "ResourceId": target.get("ResourceId") or target["ResourceIdentifier"],
        "ResourceIdentifier": target["ResourceIdentifier"],
        "ResourceType": target["ResourceType"],
        "StartTime": start_dt.isoformat(),
        "EndTime": end_dt.isoformat(),
    }
    if group_id:
        if not target.get("AccountId"):
            raise RuntimeError("查询账号组资源合规历史时必须提供 --account-id。")
        body["AccountGroupId"] = group_id
        body["AccountId"] = int(target["AccountId"])
    items = _paginate(action, body, "ComplianceList")
    items.sort(key=lambda x: _sort_key_time(x.get("InvocationTime", "")), reverse=True)
    return items


def _normalize_tags(tags):
    """把 Tags 列表整理为按 Key 排序的字典，避免顺序抖动造成误报差异。"""
    result = {}
    for t in tags or []:
        if isinstance(t, dict) and "Key" in t:
            result[str(t["Key"])] = t.get("Value", "")
    return result


def _normalize_snapshot(snap):
    """提取快照中用于对比的核心配置与元数据。"""
    if not isinstance(snap, dict):
        return None
    config = snap.get("Configuration")
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except json.JSONDecodeError:
            pass
    return {
        "Configuration": config if config is not None else {},
        "ResourceName": snap.get("ResourceName", ""),
        "ProjectName": snap.get("ProjectName", ""),
        "Tags": _normalize_tags(snap.get("Tags")),
        "Relationships": sorted(
            snap.get("Relationships", []) or [],
            key=lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False),
        ),
    }


def _diff_values(before, after, prefix, out):
    """递归计算两个 JSON 值的字段级差异。"""
    if before == after:
        return
    if isinstance(before, dict) and isinstance(after, dict):
        for k in sorted(set(before.keys()) | set(after.keys())):
            path = f"{prefix}.{k}" if prefix else str(k)
            if k not in before:
                out.append({"Path": path, "Action": "added", "Before": None, "After": after[k]})
            elif k not in after:
                out.append({"Path": path, "Action": "removed", "Before": before[k], "After": None})
            else:
                _diff_values(before[k], after[k], path, out)
        return
    if isinstance(before, list) and isinstance(after, list):
        max_len = max(len(before), len(after))
        for idx in range(max_len):
            path = f"{prefix}[{idx}]"
            if idx >= len(before):
                out.append({"Path": path, "Action": "added", "Before": None, "After": after[idx]})
            elif idx >= len(after):
                out.append({"Path": path, "Action": "removed", "Before": before[idx], "After": None})
            else:
                _diff_values(before[idx], after[idx], path, out)
        return
    out.append({"Path": prefix or "(root)", "Action": "modified", "Before": before, "After": after})


def diff_snapshots(before_snap, after_snap):
    """对比两个快照（旧 -> 新），返回字段级变更列表与是否仅时间戳变化标记。"""
    norm_before = _normalize_snapshot(before_snap)
    norm_after = _normalize_snapshot(after_snap)
    changes = []

    if norm_before is None or norm_after is None:
        return changes, False

    _diff_values(norm_before["Configuration"], norm_after["Configuration"], "", changes)
    for meta_key in ("ResourceName", "ProjectName", "Tags", "Relationships"):
        _diff_values(norm_before[meta_key], norm_after[meta_key], meta_key, changes)

    only_ts = bool(changes) and all(
        c["Path"].split(".")[-1] in TIMESTAMP_ONLY_FIELDS for c in changes
    )
    return changes, only_ts


def _format_cell(value, max_len=120):
    """把对比表格单元格里的 JSON 值压缩为单行可读文本。"""
    if value is None:
        return "-"
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    text = text.replace("\n", " ").replace("|", "\\|")
    if len(text) > max_len:
        text = text[: max_len - 3] + "..."
    return text


def render_diff_markdown(diff_result):
    """按控制台一致的三列表格渲染配置变更对比。"""
    buf = io.StringIO()
    res = diff_result["Resource"]
    buf.write(f"### 配置变更对比：{res['ResourceIdentifier']}\n\n")
    buf.write(f"- 资源类型：`{res['ResourceType']}`　地域：`{res['Region']}`\n")
    from_info = diff_result["FromSnapshot"]
    to_info = diff_result["ToSnapshot"]
    if from_info:
        buf.write(
            f"- 对比范围：{from_info.get('CaptureTimeLocal') or from_info.get('CaptureTime') or '前序快照'}"
            f" → {to_info.get('CaptureTimeLocal') or to_info.get('CaptureTime')}\n"
        )
    else:
        buf.write(
            f"- 快照时间：{to_info.get('CaptureTimeLocal') or to_info.get('CaptureTime')}（首次发现，无前序快照）\n"
        )
    if diff_result.get("OnlyTimestampChange"):
        buf.write("- 说明：本次仅更新时间字段变化，无其他业务配置项改动。\n")
    buf.write("\n")

    changes = diff_result["Changes"]
    if not changes:
        buf.write("无字段配置差异。\n")
        return buf.getvalue()

    buf.write("| 配置项 | 变更前 | 变更后 |\n| --- | --- | --- |\n")
    for c in changes:
        buf.write(
            f"| `{c['Path']}` | {_format_cell(c['Before'])} | {_format_cell(c['After'])} |\n"
        )
    return buf.getvalue()


def build_timeline(target, start_dt, end_dt, event_type="all", group_id="", limit=50):
    """合并配置变更历史与合规评估历史，生成按时间倒序排列的统一时间线。"""
    events = []
    if event_type in ("all", "config"):
        config_items = fetch_config_history(target, start_dt=start_dt, end_dt=end_dt, group_id=group_id)
        for item in config_items:
            ev_type = item.get("ResourceEventType", "")
            changes, only_ts = diff_snapshots(item.get("PreviousConfiguration"), item)
            events.append(
                {
                    "EventCategory": "ConfigChange",
                    "Time": item.get("ConfigurationCaptureTime", ""),
                    "TimeLocal": _format_local_time(item.get("ConfigurationCaptureTime", "")),
                    "EventType": ev_type,
                    "EventLabel": RESOURCE_EVENT_LABELS.get(ev_type, ev_type or "配置变更"),
                    "SnapshotId": item.get("ResourceDescriptionId", ""),
                    "HasPrevious": item.get("PreviousConfiguration") is not None,
                    "ChangeCount": len(changes),
                    "OnlyTimestampChange": only_ts,
                    "Changes": changes,
                }
            )

    if event_type in ("all", "compliance"):
        comp_items = fetch_compliance_history(target, start_dt=start_dt, end_dt=end_dt, group_id=group_id)
        for item in comp_items:
            ctype = item.get("ComplianceType", "")
            rules = []
            for r in item.get("Rules", []) or []:
                rc = r.get("ComplianceType", "")
                rules.append(
                    {
                        "RuleId": r.get("RuleId", ""),
                        "RuleName": r.get("RuleName", ""),
                        "RiskLevel": r.get("RiskLevel", ""),
                        "ComplianceType": rc,
                        "ComplianceLabel": COMPLIANCE_LABELS.get(rc, rc),
                        "Annotation": r.get("Annotation", ""),
                        "TriggerType": r.get("TriggerType", ""),
                    }
                )
            events.append(
                {
                    "EventCategory": "ComplianceEvaluation",
                    "Time": item.get("InvocationTime", ""),
                    "TimeLocal": _format_local_time(item.get("InvocationTime", "")),
                    "ComplianceType": ctype,
                    "ComplianceLabel": COMPLIANCE_LABELS.get(ctype, ctype),
                    "RuleCount": len(rules),
                    "Rules": rules,
                }
            )

    events.sort(key=lambda e: _sort_key_time(e.get("Time", "")), reverse=True)
    total = len(events)
    truncated = bool(limit and limit > 0 and total > limit)
    shown = events[:limit] if truncated else events

    return {
        "Scope": f"account-group:{group_id}" if group_id else "single-account",
        "Resource": target,
        "TimeRange": {
            "StartTime": start_dt.isoformat(),
            "EndTime": end_dt.isoformat(),
        },
        "EventTypeFilter": event_type,
        "TotalEvents": total,
        "ReturnedEvents": len(shown),
        "Truncated": truncated,
        "Events": shown,
    }


def _select_snapshot(items, selector):
    """按快照 ID（ResourceDescriptionId）或倒序索引（0=最新）定位快照。"""
    if selector is None or selector == "":
        return None
    if selector.isdigit():
        idx = int(selector)
        if 0 <= idx < len(items):
            return items[idx]
        raise RuntimeError(f"快照索引越界：{idx}（当前共有 {len(items)} 个快照，有效范围 0..{len(items) - 1}）。")
    for item in items:
        if item.get("ResourceDescriptionId") == selector:
            return item
    raise RuntimeError(f"未找到快照 ID：{selector}。请先运行 `resource timeline --event-type config` 查看可用快照 ID。")


def compare_resource_config(
    target,
    group_id="",
    snapshot_id="",
    from_ref="",
    to_ref="",
    start_str="",
    end_str="",
    days=None,
):
    """对比资源配置变更：支持最新一次变更、指定单次快照变更，或任意两次快照对比。"""
    start_dt = end_dt = None
    if start_str or end_str or days is not None:
        start_dt, end_dt = _resolve_time_range(start_str, end_str, days=days)
    items = fetch_config_history(target, start_dt=start_dt, end_dt=end_dt, group_id=group_id)
    if not items:
        raise RuntimeError("未查到该资源的配置历史快照。可扩大时间范围，或确认配置记录器已覆盖该资源类型。")

    if from_ref or to_ref:
        if not (from_ref and to_ref):
            raise RuntimeError("指定跨版本对比时，必须同时传入 --from 和 --to（快照 ID 或索引，0 表示最新）。")
        before_snap = _select_snapshot(items, from_ref)
        after_snap = _select_snapshot(items, to_ref)
        from_meta = {
            "SnapshotId": before_snap.get("ResourceDescriptionId", ""),
            "CaptureTime": before_snap.get("ConfigurationCaptureTime", ""),
            "CaptureTimeLocal": _format_local_time(before_snap.get("ConfigurationCaptureTime", "")),
            "EventType": before_snap.get("ResourceEventType", ""),
        }
        to_meta = {
            "SnapshotId": after_snap.get("ResourceDescriptionId", ""),
            "CaptureTime": after_snap.get("ConfigurationCaptureTime", ""),
            "CaptureTimeLocal": _format_local_time(after_snap.get("ConfigurationCaptureTime", "")),
            "EventType": after_snap.get("ResourceEventType", ""),
        }
    elif snapshot_id:
        after_snap = _select_snapshot(items, snapshot_id)
        before_snap = after_snap.get("PreviousConfiguration")
        from_meta = (
            {"SnapshotId": "", "CaptureTime": "", "CaptureTimeLocal": "前序快照", "EventType": ""}
            if before_snap is not None
            else None
        )
        to_meta = {
            "SnapshotId": after_snap.get("ResourceDescriptionId", ""),
            "CaptureTime": after_snap.get("ConfigurationCaptureTime", ""),
            "CaptureTimeLocal": _format_local_time(after_snap.get("ConfigurationCaptureTime", "")),
            "EventType": after_snap.get("ResourceEventType", ""),
        }
    else:
        if (start_str or end_str or days is not None) and len(items) >= 2:
            after_snap = items[0]
            before_snap = items[-1]
            from_meta = {
                "SnapshotId": before_snap.get("ResourceDescriptionId", ""),
                "CaptureTime": before_snap.get("ConfigurationCaptureTime", ""),
                "CaptureTimeLocal": _format_local_time(before_snap.get("ConfigurationCaptureTime", "")),
                "EventType": before_snap.get("ResourceEventType", ""),
            }
        else:
            after_snap = items[0]
            before_snap = after_snap.get("PreviousConfiguration")
            from_meta = (
                {"SnapshotId": "", "CaptureTime": "", "CaptureTimeLocal": "前序快照", "EventType": ""}
                if before_snap is not None
                else None
            )
        to_meta = {
            "SnapshotId": after_snap.get("ResourceDescriptionId", ""),
            "CaptureTime": after_snap.get("ConfigurationCaptureTime", ""),
            "CaptureTimeLocal": _format_local_time(after_snap.get("ConfigurationCaptureTime", "")),
            "EventType": after_snap.get("ResourceEventType", ""),
        }

    changes, only_ts = diff_snapshots(before_snap, after_snap)
    return {
        "Scope": f"account-group:{group_id}" if group_id else "single-account",
        "Resource": target,
        "FromSnapshot": from_meta,
        "ToSnapshot": to_meta,
        "ChangeCount": len(changes),
        "OnlyTimestampChange": only_ts,
        "AvailableSnapshotCount": len(items),
        "Changes": changes,
    }


def cmd_resource_search(args):
    """resource search：按条件检索配置审计已发现的资源（只读）。"""
    types = _split_csv(args.type)
    regions = _split_csv(args.region)
    rids = _split_csv(args.id)

    if args.count_only:
        if args.group:
            body = {"AccountGroupId": args.group}
            if args.account_id:
                body["ResourceAccountId"] = int(args.account_id)
            if args.status:
                body["ResourceStatus"] = args.status
            if types:
                body["ResourceTypes"] = types
            res = ve_config("GetAccountGroupDiscoveredResourceCounts", body)
        else:
            body = {}
            if args.status:
                body["ResourceStatus"] = args.status
            if types:
                body["ResourceTypes"] = types
            res = ve_config("GetDiscoveredResourceCounts", body)
        print(
            json.dumps(
                {
                    "Scope": f"account-group:{args.group}" if args.group else "single-account",
                    "TotalResourceCount": res.get("TotalResourceCount", 0),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    res = search_resources(
        group_id=args.group,
        account_id=args.account_id,
        status=args.status,
        resource_types=types or None,
        regions=regions or None,
        resource_ids=rids or None,
        name=args.name,
        keyword=args.keyword,
        tag=args.tag,
        compliance=args.compliance,
        limit=args.limit,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    _eprint(f"共匹配 {res['TotalMatched']} 个资源，返回 {res['ReturnedCount']} 个。")


def cmd_resource_show(args):
    """resource show：查看单个资源的当前配置与基本属性（只读）。"""
    target = resolve_resource(
        args.id,
        resource_type=args.type,
        region=args.region,
        group_id=args.group,
        account_id=args.account_id,
    )
    detail = get_resource_detail(target, group_id=args.group)
    print(json.dumps(detail, ensure_ascii=False, indent=2))


def cmd_resource_timeline(args):
    """resource timeline：查询资源的配置变更与合规评估时间线（只读）。"""
    target = resolve_resource(
        args.id,
        resource_type=args.type,
        region=args.region,
        group_id=args.group,
        account_id=args.account_id,
    )
    start_dt, end_dt = _resolve_time_range(
        start_str=args.start,
        end_str=args.end,
        days=args.days,
        default_days=30,
    )
    res = build_timeline(
        target,
        start_dt=start_dt,
        end_dt=end_dt,
        event_type=args.event_type,
        group_id=args.group,
        limit=args.limit,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    _eprint(f"时间线共 {res['TotalEvents']} 条事件，返回 {res['ReturnedEvents']} 条。")


def cmd_resource_diff(args):
    """resource diff：对比资源在不同配置快照之间的字段差异（只读）。"""
    target = resolve_resource(
        args.id,
        resource_type=args.type,
        region=args.region,
        group_id=args.group,
        account_id=args.account_id,
    )
    res = compare_resource_config(
        target,
        group_id=args.group,
        snapshot_id=args.snapshot,
        from_ref=args.from_ref,
        to_ref=args.to_ref,
        start_str=args.start,
        end_str=args.end,
        days=args.days,
    )
    if args.format == "markdown":
        print(render_diff_markdown(res))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    _eprint(f"共检测到 {res['ChangeCount']} 项配置差异。")


# ------------------------- 子命令入口 -------------------------


def cmd_recommend(args):
    """recommend：根据诉求推荐该开启的官方内置合规基线（只读）。"""
    risk = args.risk_level.split(",") if args.risk_level else None
    recs = recommend(standard=args.standard or None, keyword=args.keyword or None, risk_levels=risk)
    print(json.dumps({"Recommendations": recs}, ensure_ascii=False, indent=2))
    enabled = sum(1 for r in recs if r["AlreadyEnabled"])
    _eprint(f"匹配 {len(recs)} 个官方内置基线，其中 {enabled} 个已开启、{len(recs) - enabled} 个待开启。")
    if len(recs) - enabled:
        _eprint("未开启的可用 apply 部署（写操作，需 --confirm）。")


def cmd_overview(args):
    """overview：汇总账号当前合规态势，按类别与严重度出总览报告（只读）。"""
    rules = load_rules(args.conformance_pack_id or None)
    scope_label = (f"合规包 `{args.conformance_pack_id}`"
                   if args.conformance_pack_id else "single-account 全量已生效规则")
    if not rules:
        _eprint("范围内没有已生效规则。可先用 recommend 看该开启哪些官方基线，再 apply 部署。")
        print(json.dumps({"Summary": {"EvaluatedRules": 0}, "Findings": []}, ensure_ascii=False))
        return
    pack_category = build_category_index()
    stats = compliance_by_rules(list(rules.keys()))
    findings = build_findings(rules, stats, pack_category, args.max_resources, args.no_detail)
    summary = summarize(findings, rules)
    paths = write_artifacts(summary, findings, scope_label, args.out_dir)
    _eprint("=== 合规总览完成 ===")
    _eprint(f"摘要：{json.dumps(summary, ensure_ascii=False)}")
    for k in ("md", "csv", "json"):
        _eprint(f"{k} 产物：{paths[k]}")
    print(json.dumps({"Summary": summary, "Artifacts": paths}, ensure_ascii=False))


def cmd_apply(args):
    """apply：把推荐的内置模板部署为合规包（写操作，需 --confirm）。"""
    plan = build_plan(args.template_id, args.name)
    result = {"Plan": {"Name": args.name, "Rules": plan["RuleTemplateCount"]}}
    if args.enable_recorder and not recorder_status():
        result["Recorder"] = enable_recorder(args.confirm)
    result["Pack"] = apply_pack(plan, args.confirm)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if plan["MissingCompulsoryParameters"]:
        _eprint("⚠️ 存在缺省必填参数，需补齐 InputParameters 后再部署。")
    if not args.confirm:
        _eprint("这是 dry-run。确认无误后加 --confirm 真正部署（写操作）。")
    else:
        _eprint("已部署。资源评估异步进行，稍后用 overview 读结果。")


EVENTS = {"ConfigurationItemChangeNotification", "NonCompliantNotification"}
SNAPSHOTS = {"ConfigurationSnapshot", "CompliantSnapshot"}
TOS_FIELDS = {"TosKeyPrefix", "TosSSEAlgorithm", "TosSSEKMSKeyId"}
DELIVERY_FIELDS = TOS_FIELDS | {
    "DeliveryChannelTargetTrn", "DeliveryRoleTrn", "DeliveryContents",
    "Condition", "SnapshotDeliveryTime",
}


def delivery_settings(old, changes, new_tos_bucket=False):
    """Keep the original settings when the user edits one field."""
    creating = not old
    allowed = DELIVERY_FIELDS | ({"DeliveryChannelType", "DeliveryChannelName"} if creating else set())
    if not isinstance(changes, dict) or not changes or changes.keys() - allowed:
        raise ValueError("请检查投递字段。编辑时只能修改目标、角色、内容、筛选条件和投递时间。")
    fields = {key: value for key, value in old.items() if key in DELIVERY_FIELDS and value is not None}
    fields.pop("TosKeyPrefix", None)
    for key, value in changes.items():
        if key != "DeliveryContents" and not isinstance(value, str):
            raise ValueError(f"{key} 需要文本值。")
    fields.update(changes)
    channel = fields.get("DeliveryChannelType", old.get("DeliveryChannelType"))
    if new_tos_bucket and (channel != "TOS" or (old and fields.get("DeliveryChannelTargetTrn") == old.get("DeliveryChannelTargetTrn"))):
        raise ValueError("使用 --new-tos-bucket 时，请指定本次新建的 TOS 桶。")
    if "TosKeyPrefix" in changes and not new_tos_bucket:
        raise ValueError("只有本次新建存储桶时才能设置文件前缀。选择已有桶时请省略 TosKeyPrefix。")
    if creating and not re.fullmatch(r"[一-龥a-zA-Z0-9-]{1,20}", fields.get("DeliveryChannelName", "")):
        raise ValueError("投递名称限 1 至 20 个字，可用中文、英文字母、数字和连字符。")
    targets = {"SNS": r"topic/[^/]+", "TOS": r"[^/]+", "TLS": r"project/[^/]+/topic/[^/]+"}
    if channel not in targets or not re.fullmatch(
        rf"trn:{channel.lower()}:[^:]+:[^:]+:{targets[channel]}", fields.get("DeliveryChannelTargetTrn", "")
    ):
        raise ValueError("请核对目标的类型、地域和资源标识。")
    if not re.fullmatch(r"trn:iam:[^:]*:[^:]+:role/[^/]+", fields.get("DeliveryRoleTrn", "")):
        raise ValueError("请指定配置审计可以使用的服务角色。")
    contents = fields.get("DeliveryContents")
    supported = EVENTS if channel == "SNS" else EVENTS | SNAPSHOTS
    if not isinstance(contents, list) or not contents or not all(c in supported for c in contents):
        raise ValueError("请选择该渠道支持的投递内容。SNS 只支持事件。")
    if SNAPSHOTS.intersection(contents):
        if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]Z", fields.get("SnapshotDeliveryTime") or ""):
            raise ValueError("快照需要每日投递时间。请换算为 UTC，例如 16:30Z。")
    else:
        if changes.get("SnapshotDeliveryTime"):
            raise ValueError("只有快照可以设置每日投递时间。")
        if old.get("SnapshotDeliveryTime"):
            fields["SnapshotDeliveryTime"] = ""
        else:
            fields.pop("SnapshotDeliveryTime", None)
    if channel != "TOS":
        if changes.keys() & TOS_FIELDS:
            raise ValueError("文件前缀和加密方式只适用于 TOS。")
        for key in TOS_FIELDS:
            fields.pop(key, None)
    elif fields.get("TosSSEAlgorithm") not in (None, "", "AES256", "kms"):
        raise ValueError("TOS 加密方式可选 AES256 或 kms，空值表示不加密。")
    elif fields.get("TosSSEAlgorithm") == "kms" and not fields.get("TosSSEKMSKeyId"):
        raise ValueError("请选择 KMS 密钥。")
    elif fields.get("TosSSEAlgorithm") != "kms":
        if changes.get("TosSSEKMSKeyId"):
            raise ValueError("只有 kms 加密可以指定密钥。")
        if old.get("TosSSEKMSKeyId"):
            fields["TosSSEKMSKeyId"] = ""
        else:
            fields.pop("TosSSEKMSKeyId", None)
    if not creating and any((fields.get(k) or "") != (old.get(k) or "")
                            for k in ("DeliveryChannelTargetTrn", "TosSSEKMSKeyId")):
        if fields["DeliveryRoleTrn"] == old.get("DeliveryRoleTrn"):
            raise ValueError("目标或 KMS 密钥已变更，请指定为新目标授权的角色。")
    prefix = fields.get("TosKeyPrefix", "")
    if len(prefix) > 128 or prefix.startswith(chr(92)) or any(ord(c) in range(8, 14) for c in prefix):
        raise ValueError("文件前缀最多 128 个字符。请去掉开头的反斜线或文本中的控制字符。")
    conditions = json.loads(fields.get("Condition") or "[]")
    if not isinstance(conditions, list):
        raise ValueError("筛选条件必须是列表。")
    if ("DeliveryContents" in changes and "Condition" not in changes
            and "NonCompliantNotification" not in contents):
        conditions = [item for item in conditions
                      if not isinstance(item, dict) or item.get("FilterType") != "RuleRiskLevel"]
    for item in conditions:
        values = item.get("Values") if isinstance(item, dict) else None
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v for v in values):
            raise ValueError("请检查筛选条件的取值。")
        if item.get("FilterType") == "RuleRiskLevel":
            if "NonCompliantNotification" not in contents or set(values) - {"High", "Medium", "Low"}:
                raise ValueError("只有资源不合规事件可以选择风险等级。")
        elif item.get("FilterType") != "ResourceType":
            raise ValueError("无法识别筛选条件，请先核对投递详情。")
    if len({item["FilterType"] for item in conditions}) != len(conditions):
        raise ValueError("同一种筛选条件只能出现一次。")
    fields["Condition"] = json.dumps(conditions, separators=(",", ":"))
    return fields


def check_delivery_recorder(is_group, conditions):
    kind = "Organization" if is_group else "SingleAccount"
    recorders = _paginate("DescribeConfigurationRecorders", {}, "ConfigurationRecorders")
    active = next((r for r in recorders if r.get("RecorderType") == kind
                   and r.get("ConfigurationRecorderStatus") == "Enabled"), None)
    if not active:
        raise ValueError(f"请先启用 {kind} 配置记录器。")
    selected = next((item["Values"] for item in conditions if item["FilterType"] == "ResourceType"), [])
    if not selected:
        return
    if active.get("IncludeAllResourceTypes"):
        supported = _paginate("ListSupportedResourceType", {}, "ResourceTypeList")
        covered = {row["ResourceType"] for row in supported}
    else:
        covered = set(active.get("IncludeResourceTypes") or [])
    missing = sorted(set(selected) - covered)
    if missing:
        raise ValueError("记录器未覆盖这些类型：" + "、".join(missing))


def run_delivery(args):
    group = {"AccountGroupId": args.group} if args.group else {}
    suffix = "AccountGroupDeliveryChannel" if group else "DeliveryChannel"
    target = dict(group, DeliveryChannelId=args.id) if args.id else group
    operation = args.operation
    if bool(args.id) != (operation in {"show", "update", "delete", "enable", "disable"}):
        raise ValueError("查看、编辑或删除时，请指定渠道 ID。")
    if (args.settings is not None) != (operation in {"create", "update"}):
        raise ValueError("仅创建和编辑需要 --settings。")
    if args.new_tos_bucket and operation not in {"create", "update"}:
        raise ValueError("--new-tos-bucket 只用于创建或编辑渠道。")

    def channels():
        return _paginate("List" + suffix + "s", group, "DeliveryChannels")

    if operation == "list":
        return channels()
    old = ve_config("Describe" + suffix, target) if args.id else {}
    if args.id and old.get("DeliveryChannelId") != args.id:
        raise ValueError("详情中的渠道 ID 与请求不一致。")
    if operation == "show":
        return old
    body = dict(target)
    if operation in {"enable", "disable"}:
        body.update(Status="Enabled" if operation == "enable" else "Disabled", DeliveryRoleTrn=old["DeliveryRoleTrn"])
    if operation in {"create", "update"}:
        body.update(delivery_settings(old, json.loads(args.settings), args.new_tos_bucket))
    if operation == "create":
        existing = channels()
        if any(row.get("DeliveryChannelName") == body["DeliveryChannelName"] for row in existing):
            raise ValueError("已有同名投递。请先查看该渠道。")
        if len(existing) >= (3 if group else 5):
            raise ValueError("投递渠道已达上限。")
    if operation == "create" or (operation == "update" and "Condition" in json.loads(args.settings)):
        check_delivery_recorder(bool(group), json.loads(body["Condition"]))
    if not args.confirm:
        return {"Action": operation, "Before": old, "Request": body}
    action = "Update" if operation in {"enable", "disable"} else operation.capitalize()
    result = ve_config(action + suffix, body, retries=0)
    if operation == "delete":
        if any(row.get("DeliveryChannelId") == args.id for row in channels()):
            raise RuntimeError("已提交删除请求，列表中仍有该渠道。请稍后再查。")
        return {"Deleted": args.id}
    channel_id = args.id or result.get("DeliveryChannelId")
    if not channel_id:
        raise RuntimeError("已提交创建请求，但没有收到渠道 ID。请先查列表。")
    actual = ve_config("Describe" + suffix, dict(group, DeliveryChannelId=channel_id))
    if actual.get("DeliveryChannelId") != channel_id:
        raise RuntimeError("已提交请求，但详情中的渠道 ID 与预期不符。")
    for key, expected in body.items():
        if key == "AccountGroupId":
            continue
        value = actual.get(key)
        if key == "Condition":
            value, expected = json.loads(value or "[]"), json.loads(expected)
        if key == "DeliveryContents" and isinstance(value, list):
            value, expected = sorted(value), sorted(expected)
        if value != expected and not (expected == "" and value is None):
            raise RuntimeError(f"已提交请求，但详情中的 {key} 与预期不符。请查看渠道 {channel_id}。")
    return actual


def cmd_delivery(args):
    try:
        result = run_delivery(args)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(str(exc)) from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="火山引擎合规最佳实践助手")
    sub = parser.add_subparsers(dest="command", required=True)

    p_rec = sub.add_parser("recommend", help="按诉求推荐该开启的官方内置合规基线（只读）")
    p_rec.add_argument("--standard", default="", choices=["", "Law", "BestPractice"],
                       help="按合规标准过滤：Law（法规，如等保）/ BestPractice（最佳实践）")
    p_rec.add_argument("--keyword", default="", help="按名称/描述关键词过滤（如 等保、对象存储）")
    p_rec.add_argument("--risk-level", default="", help="按风险等级过滤，逗号分隔（Low,Medium,High）")
    p_rec.set_defaults(func=cmd_recommend)

    p_ov = sub.add_parser("overview", help="汇总账号当前合规态势出总览报告（只读）")
    p_ov.add_argument("--conformance-pack-id", default="", help="只看指定合规包（可选，默认全量）")
    p_ov.add_argument("--no-detail", action="store_true", help="只做规则级统计，不拉资源明细")
    p_ov.add_argument("--max-resources", type=int, default=200, help="每规则最多拉取明细数，0 不限（默认 200）")
    p_ov.add_argument("--out-dir", default="", help="产物输出目录，默认临时目录")
    p_ov.set_defaults(func=cmd_overview)

    p_ap = sub.add_parser("apply", help="把内置模板部署为合规包（写操作，需 --confirm）")
    p_ap.add_argument("--template-id", required=True, help="合规包模板 ID（来自 recommend）")
    p_ap.add_argument("--name", required=True, help="将要创建的合规包名称")
    p_ap.add_argument("--enable-recorder", action="store_true", help="recorder 未启用时一并启用")
    p_ap.add_argument("--confirm", action="store_true", help="真正执行写操作；不加则 dry-run")
    p_ap.set_defaults(func=cmd_apply)

    p_res = sub.add_parser("resource", help="资源检索、详情、时间线查询与配置变更对比（只读）")
    res_sub = p_res.add_subparsers(dest="resource_command", required=True)

    p_rsearch = res_sub.add_parser("search", help="按条件检索已发现的云资源（只读）")
    p_rsearch.add_argument("--group", default="", help="账号组 ID（可选，默认查当前账号）")
    p_rsearch.add_argument("--account-id", default="", help="成员账号 ID（仅账号组查询生效）")
    p_rsearch.add_argument("--status", default="", choices=["", "Held", "Deleted"],
                           help="资源状态：Held（保有中）/ Deleted（已删除），默认全部")
    p_rsearch.add_argument("--type", action="append", default=[],
                           help="资源类型，可重复传或逗号分隔（如 Volcengine::TLS::Topic）")
    p_rsearch.add_argument("--region", action="append", default=[],
                           help="地域，可重复传或逗号分隔（如 cn-beijing,global）")
    p_rsearch.add_argument("--id", action="append", default=[],
                           help="资源 ID 或标识，可重复传或逗号分隔")
    p_rsearch.add_argument("--name", default="", help="精确资源名称")
    p_rsearch.add_argument("--keyword", default="", help="模糊关键词（匹配 ID、名称或类型）")
    p_rsearch.add_argument("--tag", default="", help="按标签筛选，格式 key=value 或 key")
    p_rsearch.add_argument("--compliance", default="", choices=["", "Compliant", "NonCompliant"],
                           help="按当前合规状态筛选：Compliant / NonCompliant")
    p_rsearch.add_argument("--count-only", action="store_true", help="只返回资源总数")
    p_rsearch.add_argument("--limit", type=int, default=50, help="最多返回条数，0 不限（默认 50）")
    p_rsearch.set_defaults(func=cmd_resource_search)

    p_rshow = res_sub.add_parser("show", help="查看单个资源的当前配置与基本属性（只读）")
    p_rshow.add_argument("--id", required=True, help="资源 ID 或标识")
    p_rshow.add_argument("--type", default="", help="资源类型（可选，不填时自动匹配）")
    p_rshow.add_argument("--region", default="", help="地域（可选，不填时自动匹配）")
    p_rshow.add_argument("--group", default="", help="账号组 ID（可选）")
    p_rshow.add_argument("--account-id", default="", help="成员账号 ID（账号组查询时可选，不填自动匹配）")
    p_rshow.set_defaults(func=cmd_resource_show)

    p_rtl = res_sub.add_parser("timeline", help="查询资源的配置变更与合规评估时间线（只读）")
    p_rtl.add_argument("--id", required=True, help="资源 ID 或标识")
    p_rtl.add_argument("--type", default="", help="资源类型（可选，不填时自动匹配）")
    p_rtl.add_argument("--region", default="", help="地域（可选，不填时自动匹配）")
    p_rtl.add_argument("--group", default="", help="账号组 ID（可选）")
    p_rtl.add_argument("--account-id", default="", help="成员账号 ID（账号组查询时可选）")
    p_rtl.add_argument("--days", type=int, default=None, help="查询最近 N 天（如 1/3/7/30，默认 30）")
    p_rtl.add_argument("--start", default="", help="开始时间（YYYY-MM-DD 或 ISO 8601）")
    p_rtl.add_argument("--end", default="", help="结束时间（YYYY-MM-DD 或 ISO 8601）")
    p_rtl.add_argument("--event-type", default="all", choices=["all", "config", "compliance"],
                       help="事件类型：all（全部）/ config（仅配置变更）/ compliance（仅合规评估）")
    p_rtl.add_argument("--limit", type=int, default=50, help="最多返回事件条数，0 不限（默认 50）")
    p_rtl.set_defaults(func=cmd_resource_timeline)

    p_rdiff = res_sub.add_parser("diff", help="对比资源在不同配置快照之间的字段差异（只读）")
    p_rdiff.add_argument("--id", required=True, help="资源 ID 或标识")
    p_rdiff.add_argument("--type", default="", help="资源类型（可选，不填时自动匹配）")
    p_rdiff.add_argument("--region", default="", help="地域（可选，不填时自动匹配）")
    p_rdiff.add_argument("--group", default="", help="账号组 ID（可选）")
    p_rdiff.add_argument("--account-id", default="", help="成员账号 ID（账号组查询时可选）")
    p_rdiff.add_argument("--snapshot", default="", help="指定单个快照 ID 或索引，与它的前序快照对比")
    p_rdiff.add_argument("--from", dest="from_ref", default="", help="旧快照 ID 或倒序索引（如 2）")
    p_rdiff.add_argument("--to", dest="to_ref", default="", help="新快照 ID 或倒序索引（0 表示最新）")
    p_rdiff.add_argument("--days", type=int, default=None, help="限定最近 N 天内的快照范围")
    p_rdiff.add_argument("--start", default="", help="开始时间（YYYY-MM-DD 或 ISO 8601）")
    p_rdiff.add_argument("--end", default="", help="结束时间（YYYY-MM-DD 或 ISO 8601）")
    p_rdiff.add_argument("--format", default="json", choices=["json", "markdown"],
                         help="输出格式：json（默认）或 markdown 对比表")
    p_rdiff.set_defaults(func=cmd_resource_diff)

    delivery = sub.add_parser("delivery", help="查看、创建、编辑或删除投递渠道")
    delivery.add_argument("operation", choices=["list", "show", "create", "update", "delete", "enable", "disable"])
    delivery.add_argument("--group", help="账号组 ID。省略时使用当前账号")
    delivery.add_argument("--id", help="投递渠道 ID")
    delivery.add_argument("--settings", help="创建字段或需要修改的字段，使用 JSON 对象")
    delivery.add_argument("--new-tos-bucket", action="store_true", help="目标桶已在本次操作中新建，可指定文件前缀")
    delivery.add_argument("--confirm", action="store_true", help="执行已确认的操作。省略时只预览")
    delivery.set_defaults(func=cmd_delivery)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        _eprint(f"执行失败：{exc}")
        sys.exit(1)
