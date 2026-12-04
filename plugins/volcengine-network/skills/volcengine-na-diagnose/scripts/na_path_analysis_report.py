#!/usr/bin/env python3
# Copyright (c) 2025 Beijing Volcano Engine Technology Co., Ltd. and/or its affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Report interpretation and topology generation for Volcengine NA path analysis."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from na_path_analysis_common import (
    ABNORMAL_RESULT_REFERENCE_REASONS,
    ABNORMAL_RESULT_REFERENCE_REASONS_EN,
    FINISH_STATUS,
    RUNNING_STATUSES,
    TOPOLOGY_RESOURCE_ID_FIELDS,
    TOPOLOGY_RESOURCE_TYPE_LABELS,
    emit_helper_module_error,
    field,
    first_list,
    first_value,
    parse_json_field,
    stringify,
)


def abnormal_result_entries(abnormal: Any, fallback_level: Optional[str] = None) -> List[Dict[str, Any]]:
    if abnormal in (None, "", []):
        return [{"level": fallback_level, "result_code": None, "display": fallback_level}] if fallback_level else []
    values = abnormal if isinstance(abnormal, list) else [abnormal]
    entries: List[Dict[str, Any]] = []
    for value in values:
        if isinstance(value, dict):
            level = stringify(first_value(value, "Level", "level")) or fallback_level
            result_code = stringify(first_value(value, "ResultCode", "result_code", "Code", "code"))
            message = stringify(first_value(value, "Message", "message", "Reason", "reason", "Description", "description"))
            parts = [part for part in [level, result_code, message] if part]
            display = "; ".join(parts) if parts else json.dumps(value, ensure_ascii=False)
            entries.append(
                {
                    "level": level,
                    "result_code": result_code,
                    "message": message,
                    "display": display,
                }
            )
        else:
            text = stringify(value)
            if text:
                entries.append({"level": fallback_level, "result_code": text, "message": None, "display": text})
    return entries


def abnormal_result_references(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    references: List[Dict[str, Any]] = []
    seen: set = set()
    for entry in entries:
        result_code = entry.get("result_code")
        if not result_code or result_code in seen:
            continue
        seen.add(result_code)
        chinese_reason = ABNORMAL_RESULT_REFERENCE_REASONS.get(
            result_code,
            "未在 skill 内置错误码表中找到该 ResultCode 的中文解释。请保留原始 ResultCode，并结合节点 Data 和资源类型排查。",
        )
        english_reason = ABNORMAL_RESULT_REFERENCE_REASONS_EN.get(result_code)
        references.append(
            {
                "result_code": result_code,
                "error_explanation_zh": chinese_reason,
                "error_explanation_en": english_reason,
                "is_api_returned_reason_text": False,
            }
        )
    return references


def report_node_raw_id(node: Dict[str, Any]) -> Optional[str]:
    return stringify(node.get("Id") or node.get("ID") or node.get("id"))


def first_nested_value(data: Any, list_names: Tuple[str, ...], value_names: Tuple[str, ...]) -> Tuple[Optional[str], Optional[str]]:
    for list_name in list_names:
        for item in first_list(data, list_name):
            if not isinstance(item, dict):
                continue
            for value_name in value_names:
                value = stringify(first_value(item, value_name))
                if value:
                    return value, f"Data.{list_name}[0].{value_name}"
    return None, None


def report_node_display_id(node: Dict[str, Any], index: int) -> Dict[str, Optional[str]]:
    resource_type = stringify(node.get("ResourceType") or node.get("resource_type")) or "Unknown"
    data = node.get("Data") if isinstance(node.get("Data"), dict) else {}
    raw_report_id = report_node_raw_id(node)

    for field_name in TOPOLOGY_RESOURCE_ID_FIELDS.get(resource_type, ()):
        value = stringify(first_value(data, field_name))
        if value:
            return {"id": value, "id_source": f"Data.{field_name}", "raw_report_id": raw_report_id}

    if resource_type == "SecurityGroup":
        value, source = first_nested_value(
            data,
            ("SecurityGroupMatched", "SecurityGroupRules", "SecurityGroups"),
            ("SecurityGroupId",),
        )
        if value:
            return {"id": value, "id_source": source, "raw_report_id": raw_report_id}

    if resource_type in {"NACL", "NetworkAcl"}:
        value, source = first_nested_value(
            data,
            ("NACLMatched", "NaclMatched", "NetworkAclMatched", "NetworkAclEntries"),
            ("NACLId", "NetworkAclId"),
        )
        if value:
            return {"id": value, "id_source": source, "raw_report_id": raw_report_id}

    if raw_report_id:
        return {"id": raw_report_id, "id_source": "ReportDetails.Id", "raw_report_id": raw_report_id}
    return {"id": f"node-{index}", "id_source": "generated_fallback", "raw_report_id": None}


def abnormal_nodes(report_details: Any) -> List[Dict[str, Any]]:
    if not isinstance(report_details, list):
        return []
    nodes: List[Dict[str, Any]] = []
    for index, node in enumerate(report_details):
        if not isinstance(node, dict):
            continue
        level = node.get("Level")
        abnormal = node.get("AbnormalResults")
        if (level and level != "Normal") or abnormal:
            abnormal_entries = abnormal_result_entries(abnormal, stringify(level))
            display_id = report_node_display_id(node, index)
            nodes.append(
                {
                    "id": display_id["id"],
                    "raw_report_id": display_id["raw_report_id"],
                    "id_source": display_id["id_source"],
                    "resource_type": node.get("ResourceType"),
                    "level": level,
                    "abnormal_results": abnormal,
                    "abnormal_result_items": abnormal_entries,
                    "abnormal_result_references": abnormal_result_references(abnormal_entries),
                    "data": node.get("Data"),
                }
            )
    return nodes


def mermaid_escape(value: Any) -> str:
    text = str(value)
    return text.replace("\\", "\\\\").replace('"', "'").replace("\n", "<br/>")


def is_abnormal_node(node: Dict[str, Any]) -> bool:
    level = node.get("Level")
    abnormal = node.get("AbnormalResults")
    return bool((level and level != "Normal") or abnormal)


def topology_node_label(node: Dict[str, Any], index: int) -> str:
    node_id = report_node_display_id(node, index)["id"]
    resource_type = node.get("ResourceType") or node.get("resource_type") or "Unknown"
    lines = [node_id, resource_type]
    abnormal_entries = abnormal_result_entries(node.get("AbnormalResults"), stringify(node.get("Level")))
    for entry in abnormal_entries:
        display = entry.get("display")
        if display and display != "Normal":
            lines.append(display)
    return "<br/>".join(mermaid_escape(line) for line in lines)


def topology_text_node_label(node: Dict[str, Any], index: int) -> str:
    node_id = report_node_display_id(node, index)["id"]
    resource_type = stringify(node.get("ResourceType") or node.get("resource_type")) or "Unknown"
    resource_label = TOPOLOGY_RESOURCE_TYPE_LABELS.get(resource_type, resource_type)
    label = f"{resource_label}({node_id})"
    abnormal_parts = [
        entry.get("display")
        for entry in abnormal_result_entries(node.get("AbnormalResults"), stringify(node.get("Level")))
        if entry.get("display") and entry.get("display") != "Normal"
    ]
    if abnormal_parts:
        label = f"{label}（异常：{'；'.join(abnormal_parts)}）"
    return label


def build_topology_text(report_details: Any) -> Optional[str]:
    if not isinstance(report_details, list):
        return None
    parts: List[str] = []
    previous_resource_type: Optional[str] = None
    for index, node in enumerate(report_details):
        if not isinstance(node, dict):
            continue
        resource_type = stringify(node.get("ResourceType") or node.get("resource_type"))
        if previous_resource_type == "PublicIP" and resource_type == "PublicIP":
            parts.append("公网链路")
        parts.append(topology_text_node_label(node, index))
        previous_resource_type = resource_type
    if not parts:
        return None
    return " → ".join(parts)


def build_topology_mermaid(report_details: Any, reachability: Any) -> Optional[str]:
    if not isinstance(report_details, list):
        return None
    legend_class = "unknown"
    if reachability == "Reachable":
        legend_class = "normal"
    elif reachability == "Unreachable":
        legend_class = "abnormal"

    lines = ["graph LR", f'  Legend["Reachability: {mermaid_escape(reachability or "Unknown")}"]']
    normal_nodes: List[str] = []
    abnormal_node_ids: List[str] = []
    node_ids: List[str] = []
    for index, node in enumerate(report_details):
        if not isinstance(node, dict):
            continue
        mermaid_id = f"N{index}"
        node_ids.append(mermaid_id)
        lines.append(f'  {mermaid_id}["{topology_node_label(node, index)}"]')
        if is_abnormal_node(node):
            abnormal_node_ids.append(mermaid_id)
        else:
            normal_nodes.append(mermaid_id)

    if node_ids:
        lines.append("  " + " --> ".join(node_ids))

    lines.extend(
        [
            "  classDef normal fill:#ecfdf5,stroke:#16a34a,color:#15803d;",
            "  classDef abnormal fill:#fef2f2,stroke:#dc2626,color:#b91c1c;",
            "  classDef unknown fill:#fefce8,stroke:#ca8a04,color:#854d0e;",
            f"  class Legend {legend_class};",
        ]
    )
    if normal_nodes:
        lines.append(f"  class {','.join(normal_nodes)} normal;")
    if abnormal_node_ids:
        lines.append(f"  class {','.join(abnormal_node_ids)} abnormal;")
    lines.append("  linkStyle default stroke:#9ca3af,stroke-width:2px;")
    return "\n".join(lines)


def result_code_explanations(abnormal: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    explanations: List[Dict[str, Any]] = []
    seen: set = set()
    for node in abnormal:
        for reference in node.get("abnormal_result_references", []):
            result_code = reference.get("result_code")
            if not result_code or result_code in seen:
                continue
            seen.add(result_code)
            explanations.append(
                {
                    "result_code": result_code,
                    "error_explanation_zh": reference.get("error_explanation_zh"),
                    "error_explanation_en": reference.get("error_explanation_en"),
                }
            )
    return explanations


def result_code_explanation_block(explanations: List[Dict[str, Any]]) -> Optional[str]:
    if not explanations:
        return None
    lines = ["错误解释："]
    for item in explanations:
        lines.extend(
            [
                f"- ResultCode: {item.get('result_code')}",
                f"  中文解释: {item.get('error_explanation_zh') or '未找到内置中文解释'}",
                f"  English explanation: {item.get('error_explanation_en') or 'Built-in English explanation is unavailable.'}",
            ]
        )
    return "\n".join(lines)


def _result_codes(summary: Dict[str, Any]) -> List[str]:
    codes: List[str] = []
    seen: set = set()
    for item in summary.get("result_code_explanations") or []:
        code = stringify(item.get("result_code"))
        if code and code not in seen:
            seen.add(code)
            codes.append(code)
    for node in summary.get("abnormal_nodes") or []:
        for item in node.get("abnormal_result_items", []):
            code = stringify(item.get("result_code"))
            if code and code not in seen:
                seen.add(code)
                codes.append(code)
    return codes


def api_evidence_block(summary: Dict[str, Any], identity: Optional[Dict[str, Optional[str]]] = None) -> str:
    identity = identity or {}
    lines = [
        "API 返回事实：",
        f"- Status：{summary.get('status')}",
        f"- Reachability：{summary.get('reachability')}",
    ]
    if identity.get("PathId"):
        lines.append(f"- PathId：{identity.get('PathId')}")
    if identity.get("PathReportId"):
        lines.append(f"- PathReportId：{identity.get('PathReportId')}")
    evidence_lines = _abnormal_evidence_lines(summary)
    if evidence_lines:
        lines.extend(evidence_lines)
    else:
        lines.append("- 未发现异常节点；请以 Status 和 Reachability 为准。")
    return "\n".join(lines)


def agent_analysis_block(summary: Dict[str, Any]) -> str:
    reachability = summary.get("reachability")
    codes = _result_codes(summary)
    lines = ["Agent 异常原因分析："]
    if reachability == "Reachable":
        lines.append("- 根据 API 返回的 Reachability=Reachable 和异常节点信息，当前方向未发现路径阻断证据。")
        return "\n".join(lines)
    if reachability == "Unknown":
        lines.append("- API 返回 Reachability=Unknown，当前报告无法判断路径是否可达；不生成确定根因。")
        return "\n".join(lines)
    if summary.get("conclusion") in {"pending", "not_finished"}:
        lines.append("- 报告尚未完成或缺少最终状态，暂不生成确定根因。")
        return "\n".join(lines)
    if reachability != "Unreachable":
        lines.append("- 当前报告缺少足够证据，暂不生成确定根因。")
        return "\n".join(lines)

    if not codes:
        lines.append("- 根据异常节点的 Level 或 AbnormalResults，路径不可达可能与异常节点附近的配置有关。")
        return "\n".join(lines)

    lines.append("- 根据以上 API 返回事实和错误码解释，路径不可达可能与以下问题有关：")
    for code in codes:
        if code == "TargetEIPMissing":
            lines.append("- TargetEIPMissing：目标侧可能缺少可用于公网访问的公网 IP，或当前资源类型与实际访问路径不匹配。")
        elif code == "CFWDeny":
            lines.append("- CFWDeny：路径可能被云防火墙策略拦截。")
        elif code == "Unreachable":
            lines.append("- Unreachable：异常节点附近可能存在路由、网段、下一跳或跨网络连接配置问题。")
        else:
            lines.append(f"- {code}：请结合异常节点的 ResourceType、Data 和该 ResultCode 的解释继续定位。")
    return "\n".join(lines)


def agent_recommendation_block(summary: Dict[str, Any]) -> str:
    reachability = summary.get("reachability")
    codes = _result_codes(summary)
    lines = ["Agent 排查建议和解决方案："]
    if reachability == "Reachable":
        lines.append("- 当前方向路径可达。如需确认回程，请重新确认反向入参后单独发起反向路径分析。")
        return "\n".join(lines)
    if reachability == "Unknown":
        lines.append("- 不做确定根因判断；建议检查 API 错误、权限、NA API 调用 region、报告状态和服务角色授权后重试。")
        return "\n".join(lines)
    if summary.get("conclusion") in {"pending", "not_finished"}:
        lines.append("- 报告尚未完成或缺少必要字段；建议稍后重新查询报告。")
        return "\n".join(lines)
    if reachability != "Unreachable":
        lines.append("- 建议先确认报告状态和 Reachability，再结合异常节点继续排查。")
        return "\n".join(lines)

    lines.append("- 先按 API 返回事实定位异常节点，不要先修改无关资源。")
    if not codes:
        lines.append("- 检查异常节点对应资源的配置、状态和关联网络对象；必要时重新确认路径分析入参。")
        return "\n".join(lines)

    for code in codes:
        if code == "TargetEIPMissing":
            lines.append("- 检查目标资源是否绑定公网 IP/EIP；如果实际访问应走内网，请改用 ECS 私网 IP、VPN、专线、TR 或其他符合实际路径的资源类型后重新分析。")
        elif code == "CFWDeny":
            lines.append("- 检查云防火墙命中策略、源/目的地址、协议端口和动作；确认是否需要调整为放行。")
        elif code == "Unreachable":
            lines.append("- 检查异常节点附近的路由表、目标网段、下一跳、VPN/专线/TR/CEN 连接状态和路由发布。")
        else:
            lines.append(f"- 针对 {code}，请结合异常节点 ResourceType、Data 和错误码解释检查对应资源配置。")
    return "\n".join(lines)


def topology_output(topology_mermaid: Optional[str], topology_text: Optional[str], note: Optional[str]) -> Dict[str, Any]:
    preferred_type = "mermaid" if topology_mermaid else "text" if topology_text else None
    return {
        "preferred_type": preferred_type,
        "mermaid_block": f"```mermaid\n{topology_mermaid}\n```" if topology_mermaid else None,
        "text_block": f"```text\n{topology_text}\n```" if topology_text else None,
        "note": note,
    }


def _first_non_empty(*values: Any) -> Optional[str]:
    for value in values:
        text = stringify(value)
        if text:
            return text
    return None


def _path_identity(
    report: Optional[Dict[str, Any]] = None,
    create_result: Optional[Dict[str, Any]] = None,
    path_report_id: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    report = report or {}
    create_result = create_result or {}
    return {
        "PathId": _first_non_empty(report.get("PathId"), report.get("path_id"), create_result.get("PathId"), create_result.get("path_id")),
        "PathReportId": _first_non_empty(
            path_report_id,
            report.get("PathReportId"),
            report.get("path_report_id"),
            create_result.get("PathReportId"),
            create_result.get("path_report_id"),
        ),
    }


def _normalized_input_lines(normalized_input: Optional[Dict[str, Any]]) -> List[str]:
    if not normalized_input:
        return []
    source = f"{normalized_input.get('source_type')} / {normalized_input.get('source_id')}"
    if normalized_input.get("source_ip"):
        source = f"{source} / {normalized_input.get('source_ip')}"
    target = f"{normalized_input.get('target_type')} / {normalized_input.get('target_id')}"
    if normalized_input.get("target_ip"):
        target = f"{target} / {normalized_input.get('target_ip')}"
    protocol = normalized_input.get("protocol")
    if normalized_input.get("target_port") is not None:
        protocol = f"{protocol} / {normalized_input.get('target_port')}"
    lines = [
        "路径分析入参：",
        f"- 源端：{source}",
        f"- 目的端：{target}",
        f"- 协议和端口：{protocol}",
        f"- NA API 调用 region：{normalized_input.get('api_call_region')}",
        f"- Save：{normalized_input.get('save')}",
    ]
    if normalized_input.get("source_region"):
        lines.append(f"- 源资源 region：{normalized_input.get('source_region')}")
    if normalized_input.get("target_region"):
        lines.append(f"- 目的资源 region：{normalized_input.get('target_region')}")
    return lines


def _abnormal_evidence_lines(summary: Dict[str, Any]) -> List[str]:
    abnormal = summary.get("abnormal_nodes") or []
    if not abnormal:
        return []
    lines = ["异常节点证据："]
    for node in abnormal:
        result_displays = [
            item.get("display")
            for item in node.get("abnormal_result_items", [])
            if item.get("display")
        ]
        raw_abnormal = json.dumps(node.get("abnormal_results"), ensure_ascii=False)
        parts = [
            f"资源类型={node.get('resource_type')}",
            f"资源标识={node.get('id')}",
            f"Level={node.get('level')}",
        ]
        if result_displays:
            parts.append(f"简化异常={'；'.join(result_displays)}")
        if node.get("raw_report_id") and node.get("raw_report_id") != node.get("id"):
            parts.append(f"原始报告节点 ID={node.get('raw_report_id')}")
        parts.append(f"AbnormalResults={raw_abnormal}")
        lines.append("- " + "，".join(parts))
    return lines


def _conclusion_label(summary: Dict[str, Any]) -> str:
    reachability = summary.get("reachability")
    if reachability == "Reachable":
        return "可达（Reachable）"
    if reachability == "Unreachable":
        return "不可达（Unreachable）"
    if reachability == "Unknown":
        return "无法判断（Unknown）"
    if summary.get("conclusion") == "pending":
        return "报告仍在运行"
    return "无法判断"


def build_report_assistant_response(
    summary: Dict[str, Any],
    report: Optional[Dict[str, Any]] = None,
    normalized_input: Optional[Dict[str, Any]] = None,
    create_result: Optional[Dict[str, Any]] = None,
    path_report_id: Optional[str] = None,
    operation: str = "report",
) -> str:
    identity = _path_identity(report, create_result, path_report_id)
    lines = [
        "路径分析结果",
        f"- 结论：{_conclusion_label(summary)}",
    ]

    input_lines = _normalized_input_lines(normalized_input)
    if input_lines:
        lines.extend(["", *input_lines])

    lines.extend(
        [
            "",
            "已执行步骤：",
        ]
    )
    if operation == "analyze":
        lines.append("- 已创建路径分析任务，并记录返回的 PathId 和 PathReportId。")
    else:
        lines.append("- 已按 PathReportId 查询路径分析报告。")
    lines.append("- 已轮询报告状态并解析 Reachability。")
    if summary.get("report_details"):
        lines.append("- 已解析 ReportDetails 并提取返回的节点证据。")

    lines.extend(["", api_evidence_block(summary, identity)])

    if summary.get("result_code_explanation_block"):
        lines.extend(["", summary["result_code_explanation_block"]])

    if summary.get("agent_analysis_block"):
        lines.extend(["", summary["agent_analysis_block"]])

    if summary.get("agent_recommendation_block"):
        lines.extend(["", summary["agent_recommendation_block"]])

    topology = summary.get("topology_output") or {}
    lines.append("")
    lines.append("路径拓扑：")
    if topology.get("mermaid_block"):
        lines.append(topology["mermaid_block"])
        if topology.get("text_block"):
            lines.append("文字版拓扑（Mermaid 不可用时使用）：")
            lines.append(topology["text_block"])
    elif topology.get("text_block"):
        lines.append(topology["text_block"])
    if topology.get("note"):
        lines.append(topology["note"])
    return "\n".join(lines)


def summarize_report(report: Dict[str, Any]) -> Dict[str, Any]:
    status = field(report, "status", "Status")
    reachability = field(report, "reachability", "Reachability")
    path_details = parse_json_field(field(report, "path_details", "PathDetails"), "PathDetails")
    report_details = parse_json_field(field(report, "report_details", "ReportDetails"), "ReportDetails")
    abnormal = abnormal_nodes(report_details)
    topology_mermaid = build_topology_mermaid(report_details, reachability)
    topology_text = build_topology_text(report_details)
    topology_note = None
    if topology_mermaid or topology_text:
        topology_note = "拓扑方向按 ReportDetails 数组返回顺序确定。"
    elif status == FINISH_STATUS:
        topology_note = "无法生成拓扑，因为 ReportDetails 缺失或不是有效 JSON。"
    else:
        topology_note = "报告尚未完成，当前没有可用于生成拓扑的节点数据。"

    if status != FINISH_STATUS:
        conclusion = "pending" if status in RUNNING_STATUSES else "not_finished"
    elif reachability == "Reachable":
        conclusion = "reachable"
    elif reachability == "Unreachable":
        conclusion = "unreachable"
    elif reachability == "Unknown":
        conclusion = "unknown"
    else:
        conclusion = "unknown"
    explanations = result_code_explanations(abnormal)
    explanation_block = result_code_explanation_block(explanations)
    topology = topology_output(topology_mermaid, topology_text, topology_note)
    summary = {
        "conclusion": conclusion,
        "status": status,
        "reachability": reachability,
        "path_details": path_details,
        "abnormal_nodes": abnormal,
        "result_code_explanations": explanations,
        "result_code_explanation_block": explanation_block,
        "report_details": report_details,
        "topology_mermaid": topology_mermaid,
        "topology_text": topology_text,
        "topology_output": topology,
        "topology_note": topology_note,
    }
    summary["api_evidence_block"] = api_evidence_block(summary)
    summary["agent_analysis_block"] = agent_analysis_block(summary)
    summary["agent_recommendation_block"] = agent_recommendation_block(summary)
    return summary


if __name__ == "__main__":
    emit_helper_module_error("na_path_analysis_report.py")
