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
# Adapted for Volcengine Agent Toolkit operation confirmation.

"""Input normalization for Volcengine NA path analysis."""

from __future__ import annotations

import argparse
import re
import time
from typing import Any, Dict, List, Optional

from na_path_analysis_common import (
    SOURCE_IP_TYPES,
    SOURCE_TYPE_ALIASES,
    SOURCE_TYPES,
    TARGET_IP_TYPES,
    TARGET_TYPE_ALIASES,
    TARGET_TYPES,
    SkillError,
    emit_helper_module_error,
    normalize_protocol,
    normalize_type,
    parse_bool,
    parse_port,
    require_ipv4,
    require_public_ipv4,
    resolve_api_call_region,
)


SOURCE_FINAL_REQUIREMENTS = {
    "ECS": "ECS 实例 ID、ECS 私网 IP",
    "PublicIP": "公网 IPv4",
    "DCG": "专线网关 ID、云下或对端私网 IP",
    "TRIPSec": "TR IPsec 连接 ID、云下或对端私网 IP",
    "VGW": "VPN 网关 ID、云下或对端私网 IP",
}
TARGET_FINAL_REQUIREMENTS = {
    "ECS": "ECS 实例 ID、ECS 私网 IP",
    "CLB": "CLB 实例 ID",
    "PublicIP": "公网 IPv4",
    "DCG": "专线网关 ID、云下或对端私网 IP",
    "TRIPSec": "TR IPsec 连接 ID、云下或对端私网 IP",
    "VGW": "VPN 网关 ID、云下或对端私网 IP",
    "PrivateIP": "私网 IPv4",
}


def sanitize_path_name(path_name: Optional[str], normalized: Dict[str, Any]) -> str:
    if path_name:
        raw_candidate = path_name.strip()
    else:
        parts = [
            "volcengine_na",
            normalized["source_type"],
            normalized["target_type"],
            normalized["protocol"],
            str(normalized.get("target_port") or "noport"),
            str(int(time.time())),
        ]
        raw_candidate = "_".join(parts)
    candidate = re.sub(r"[^0-9A-Za-z_\-\.\u4e00-\u9fff]+", "_", raw_candidate).strip()
    clean_candidate = candidate.strip("._- ")
    if not clean_candidate:
        raise SkillError("PathName cannot be empty after sanitization.")
    if not re.match(r"^[0-9A-Za-z\u4e00-\u9fff]", candidate):
        candidate = "volcengine_na_" + clean_candidate
    else:
        candidate = clean_candidate
    if len(candidate) > 128:
        candidate = candidate[:128].rstrip("._- ")
    if not 1 <= len(candidate) <= 128:
        raise SkillError("PathName must be 1 to 128 characters.")
    return candidate


def normalize_input(args: argparse.Namespace) -> Dict[str, Any]:
    region_info = resolve_api_call_region(args.region)
    api_call_region = region_info["api_call_region"]

    source_type = normalize_type(args.source_type, SOURCE_TYPE_ALIASES, SOURCE_TYPES, "SourceType")
    target_type = normalize_type(args.target_type, TARGET_TYPE_ALIASES, TARGET_TYPES, "TargetType")
    protocol = normalize_protocol(args.protocol)
    target_port = parse_port(args.target_port, protocol)

    if not args.source_id:
        raise SkillError("SourceId is required.")
    if not args.target_id:
        raise SkillError("TargetId is required.")

    normalized: Dict[str, Any] = {
        "api_call_region": api_call_region,
        "input_region": region_info["input_region"],
        "region_source": region_info["region_source"],
        "source_type": source_type,
        "source_id": args.source_id.strip(),
        "source_ip": args.source_ip.strip() if args.source_ip else None,
        "source_region": args.source_region.strip() if getattr(args, "source_region", None) else None,
        "target_type": target_type,
        "target_id": args.target_id.strip(),
        "target_ip": args.target_ip.strip() if args.target_ip else None,
        "target_region": args.target_region.strip() if getattr(args, "target_region", None) else None,
        "protocol": protocol,
        "target_port": target_port,
        "save": parse_bool(getattr(args, "save", False)),
        "description": args.description.strip() if getattr(args, "description", None) else None,
    }
    normalized["path_name"] = sanitize_path_name(getattr(args, "path_name", None), normalized)

    same_id = normalized["source_type"] == normalized["target_type"] and normalized["source_id"] == normalized["target_id"]
    same_ip = normalized.get("source_ip") and normalized.get("source_ip") == normalized.get("target_ip")
    if same_id and (same_ip or not normalized.get("source_ip") or not normalized.get("target_ip")):
        raise SkillError("Source and target must not be the same resource.")

    if normalized["description"] and len(normalized["description"]) > 255:
        raise SkillError("Description must be at most 255 characters.")

    if normalized["source_type"] in SOURCE_IP_TYPES and not normalized.get("source_ip"):
        raise SkillError(f"SourceIP is required when SourceType is {normalized['source_type']}.")
    if normalized["target_type"] in TARGET_IP_TYPES and not normalized.get("target_ip"):
        raise SkillError(f"TargetIP is required when TargetType is {normalized['target_type']}.")

    if normalized.get("source_ip") and normalized["source_type"] not in SOURCE_IP_TYPES:
        allowed = ", ".join(sorted(SOURCE_IP_TYPES))
        raise SkillError(
            f"SourceIP is only supported when SourceType is one of: {allowed}. "
            f"Omit --source-ip for SourceType {normalized['source_type']}."
        )
    if normalized.get("source_ip"):
        normalized["source_ip"] = require_ipv4(normalized["source_ip"], "SourceIP")
    if normalized.get("target_ip") and normalized["target_type"] not in TARGET_IP_TYPES:
        allowed = ", ".join(sorted(TARGET_IP_TYPES))
        raise SkillError(
            f"TargetIP is only supported when TargetType is one of: {allowed}. "
            f"Omit --target-ip for TargetType {normalized['target_type']}."
        )
    if normalized.get("target_ip"):
        normalized["target_ip"] = require_ipv4(normalized["target_ip"], "TargetIP")
    if normalized["source_type"] == "PublicIP":
        normalized["source_id"] = require_public_ipv4(normalized["source_id"], "SourceId for SourceType PublicIP")
    if normalized["target_type"] == "PublicIP":
        normalized["target_id"] = require_public_ipv4(normalized["target_id"], "TargetId for TargetType PublicIP")
    if normalized["target_type"] == "PrivateIP":
        normalized["target_id"] = require_ipv4(normalized["target_id"], "TargetId for TargetType PrivateIP")

    return normalized


def confirmation_summary(normalized: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "api_call_region": normalized.get("api_call_region"),
        "region_source": normalized.get("region_source"),
        "source_region": normalized.get("source_region"),
        "target_region": normalized.get("target_region"),
        "SourceType": normalized.get("source_type"),
        "SourceId": normalized.get("source_id"),
        "SourceIP": normalized.get("source_ip"),
        "TargetType": normalized.get("target_type"),
        "TargetId": normalized.get("target_id"),
        "TargetIP": normalized.get("target_ip"),
        "Protocol": normalized.get("protocol"),
        "TargetPort": normalized.get("target_port"),
        "PathName": normalized.get("path_name"),
        "Save": normalized.get("save"),
    }


def confirmation_assistant_response(normalized: Dict[str, Any]) -> str:
    summary = confirmation_summary(normalized)
    ordered_keys = [
        "SourceType",
        "SourceId",
        "SourceIP",
        "TargetType",
        "TargetId",
        "TargetIP",
        "Protocol",
        "TargetPort",
        "PathName",
        "Save",
        "api_call_region",
        "region_source",
        "source_region",
        "target_region",
    ]
    lines = [
        "路径分析入参已标准化，请核对以下字段。",
        "",
        "```text",
    ]
    for key in ordered_keys:
        value = summary.get(key)
        if value is not None:
            lines.append(f"{key}: {value}")
    lines.append("```")
    return "\n".join(lines)


def _requirement_lines(side_label: str, resource_type: Optional[str], requirements: Dict[str, str]) -> List[str]:
    if resource_type:
        return [
            f"{side_label}已识别是 {resource_type} 类型资源，需要提供：{requirements[resource_type]}",
            "如果识别的资源类型有误，请告知我。",
        ]
    lines = [f"{side_label}必须选择以下一种资源类型，并提供对应字段："]
    lines.extend(f"- {resource_type_name}：{requirement}" for resource_type_name, requirement in requirements.items())
    return lines


def _present_value(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _side_complete(resource_type: Optional[str], resource_id: Optional[str], resource_ip: Optional[str], ip_required_types: set[str]) -> bool:
    if not resource_type or not _present_value(resource_id):
        return False
    if resource_type in ip_required_types and not _present_value(resource_ip):
        return False
    return True


def _confirmed_lines(side_label: str, resource_type: str, resource_id: str, resource_ip: Optional[str]) -> List[str]:
    lines = [f"{side_label}已确认：{resource_type} / {resource_id}"]
    if resource_ip:
        lines.append(f"{side_label} IP：{resource_ip}")
    return lines


def missing_input_prompt(
    source_type: Optional[str] = None,
    target_type: Optional[str] = None,
    source_type_confirmed: bool = False,
    target_type_confirmed: bool = False,
    source_id: Optional[str] = None,
    source_ip: Optional[str] = None,
    target_id: Optional[str] = None,
    target_ip: Optional[str] = None,
    protocol: Optional[str] = None,
    target_port: Optional[str] = None,
) -> Dict[str, Any]:
    source_type_candidate = (
        normalize_type(source_type, SOURCE_TYPE_ALIASES, SOURCE_TYPES, "SourceType") if source_type else None
    )
    target_type_candidate = (
        normalize_type(target_type, TARGET_TYPE_ALIASES, TARGET_TYPES, "TargetType") if target_type else None
    )
    if source_type_confirmed and not source_type_candidate:
        raise SkillError("--source-type-confirmed requires --source-type.")
    if target_type_confirmed and not target_type_candidate:
        raise SkillError("--target-type-confirmed requires --target-type.")
    normalized_source_type = source_type_candidate if source_type_confirmed else None
    normalized_target_type = target_type_candidate if target_type_confirmed else None

    source_id_value = _present_value(source_id)
    source_ip_value = _present_value(source_ip)
    target_id_value = _present_value(target_id)
    target_ip_value = _present_value(target_ip)
    protocol_value = normalize_protocol(protocol) if _present_value(protocol) else None
    target_port_value = str(parse_port(target_port, protocol_value)) if protocol_value and protocol_value in {"TCP", "UDP"} and _present_value(target_port) else None

    source_complete = _side_complete(normalized_source_type, source_id_value, source_ip_value, SOURCE_IP_TYPES)
    target_complete = _side_complete(normalized_target_type, target_id_value, target_ip_value, TARGET_IP_TYPES)

    source_final_lines = (
        _confirmed_lines("源端", normalized_source_type, source_id_value, source_ip_value)
        if source_complete
        else _requirement_lines("源端", normalized_source_type, SOURCE_FINAL_REQUIREMENTS)
    )
    target_final_lines = (
        _confirmed_lines("目的端", normalized_target_type, target_id_value, target_ip_value)
        if target_complete
        else _requirement_lines("目的端", normalized_target_type, TARGET_FINAL_REQUIREMENTS)
    )
    protocol_lines = (
        [f"协议已确认：{protocol_value}" + (f" / {target_port_value}" if target_port_value else "")]
        if protocol_value
        else ["协议：ICMP；如果是 TCP / UDP，请提供目的端口"]
    )
    way_one_example = "\n".join(
        [
            *source_final_lines,
            *target_final_lines,
            *protocol_lines,
        ]
    )
    way_two_example = "\n".join(
        [
            "源端：资源类型、资源所在 region、至少一个查询条件（IP、资源 ID 或名称）",
            "目的端：资源类型、资源所在 region、至少一个查询条件（IP、资源 ID 或名称）",
            "协议：ICMP / TCP / UDP；如果是 TCP 或 UDP，请提供目的端口",
        ]
    )
    user_prompt = "\n".join(
        [
            "预检通过，但当前信息还不能直接组成路径分析入参。",
            "请补充以下信息；您无需明确选择处理方式，我会根据您提供的信息判断下一步。",
            "",
            "如果您能直接补齐最终路径分析入参，请提供：",
            "",
            "```text",
            way_one_example,
            "```",
            "",
            "您也可以只提供部分信息，我会用只读查询自动查询候选并补齐字段。请提供：",
            "",
            "```text",
            way_two_example,
            "```",
            "",
            "收到后我会按以下规则处理：",
            "- 信息已完整时，先标准化入参，再按 CLI 确认规则发起路径分析。",
            "- 信息不完整但查询条件足够时，先做只读查询补齐字段。",
            "- 信息仍不足：继续请您补充缺失信息。",
        ]
    )
    return {
        "user_prompt": user_prompt,
        "way_one": {
            "description": "用户直接提供最终路径分析入参。",
            "source_type": normalized_source_type,
            "target_type": normalized_target_type,
            "source_type_candidate": source_type_candidate,
            "target_type_candidate": target_type_candidate,
            "source_type_confirmed": source_type_confirmed,
            "target_type_confirmed": target_type_confirmed,
            "source_complete": source_complete,
            "target_complete": target_complete,
            "source_id": source_id_value,
            "source_ip": source_ip_value,
            "target_id": target_id_value,
            "target_ip": target_ip_value,
            "protocol": protocol_value,
            "target_port": target_port_value,
            "source_requirements": source_final_lines,
            "target_requirements": target_final_lines,
            "protocol_requirements": protocol_lines,
        },
        "way_two": {
            "description": "Agent 根据用户确认的信息做只读查询，补齐缺失字段。",
            "source_requirements": ["资源类型", "资源所在 region", "至少一个查询条件：IP、资源 ID 或名称"],
            "target_requirements": ["资源类型", "资源所在 region", "至少一个查询条件：IP、资源 ID 或名称"],
        },
    }


if __name__ == "__main__":
    emit_helper_module_error("na_path_analysis_inputs.py")
