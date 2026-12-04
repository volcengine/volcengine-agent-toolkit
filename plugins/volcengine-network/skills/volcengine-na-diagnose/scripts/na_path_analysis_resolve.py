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

"""Resource resolution helpers through Volcengine Resource Center."""

from __future__ import annotations

import argparse
import ipaddress
from functools import partial
from typing import Any, Callable, Dict, List, Optional

from na_path_analysis_common import (
    SOURCE_IP_TYPES,
    SOURCE_TYPES,
    TARGET_IP_TYPES,
    TARGET_TYPE_ALIASES,
    TARGET_TYPES,
    SkillError,
    emit_helper_module_error,
    first_list,
    first_value,
    normalize_region,
    normalize_token,
    normalize_type,
    require_ipv4,
    require_public_ipv4,
    safe_exception_payload,
    stringify,
)
from na_path_analysis_cli import search_resources


PEER_IP_TYPES = {"DCG", "TRIPSec", "VGW"}

RESOURCE_CENTER_TYPE_FILTERS = {
    "ECS": {"service": "ecs", "resource_type": "instance", "filter_value": "ecs:instance", "source": "static_resource_center_mapping"},
    "PublicIP": {"service": "vpc", "resource_type": "eip", "filter_value": "vpc:eip", "source": "static_resource_center_mapping"},
    "CLB": {"service": "clb", "resource_type": "clb", "filter_value": "clb:clb", "source": "static_resource_center_mapping"},
    "DCG": {
        "service": "directconnect",
        "resource_type": "directconnectgateway",
        "filter_value": "directconnect:directconnectgateway",
        "source": "static_resource_center_mapping",
    },
    "TRIPSec": {"service": "vpn", "resource_type": "vpnconnection", "filter_value": "vpn:vpnconnection", "source": "static_resource_center_mapping"},
    "VGW": {"service": "vpn", "resource_type": "vpngateway", "filter_value": "vpn:vpngateway", "source": "static_resource_center_mapping"},
}


class QueryAttemptError(Exception):
    def __init__(self, original: BaseException, query_attempts: List[Dict[str, Any]]):
        super().__init__(str(original))
        self.original = original
        self.query_attempts = query_attempts


def clean_request_summary(request: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in request.items() if value not in (None, "", [], {})}


def error_code_from_payload(payload: Dict[str, Any]) -> Optional[str]:
    for key in ("code", "Code", "error_code", "ErrorCode"):
        value = payload.get(key)
        if value:
            return str(value)
    body = payload.get("body")
    if isinstance(body, dict):
        for path in (
            ("ResponseMetadata", "Error", "Code"),
            ("Error", "Code"),
            ("error", "code"),
            ("Code",),
            ("code",),
        ):
            value: Any = body
            for part in path:
                if not isinstance(value, dict):
                    value = None
                    break
                value = value.get(part)
            if value:
                return str(value)
    message = str(payload.get("message") or "")
    for token in ("MissingParameter", "InvalidParameter", "AccessDenied", "Forbidden", "PermissionDenied", "Unauthorized", "NotFound"):
        if token.lower() in message.lower():
            return token
    return None


class QueryAttemptRecorder:
    def __init__(self, search_api: Callable[[List[Dict[str, Any]], int], Dict[str, Any]]):
        self.search_api = search_api
        self.attempts: List[Dict[str, Any]] = []

    def search(self, filters: List[Dict[str, Any]], reason: str) -> Dict[str, Any]:
        attempt: Dict[str, Any] = {
            "action": "SearchResources",
            "api_operation": "resourcecenter_search_resources",
            "region": "resource-center",
            "reason": reason,
            "request_summary": {"filters": filters, "max_results": 100},
        }
        self.attempts.append(attempt)
        try:
            response = self.search_api(filters, 100)
        except (SkillError, RuntimeError) as exc:
            error_payload = safe_exception_payload(exc)
            attempt.update(
                {
                    "status": "query_error",
                    "error_code": error_code_from_payload(error_payload),
                    "error": error_payload,
                }
            )
            raise QueryAttemptError(exc, self.attempts)
        candidate_count = len(first_list(response, "Resources", "resources"))
        attempt.update({"status": "success", "candidate_count": candidate_count})
        return response


def normalize_resolve_input(args: argparse.Namespace) -> Dict[str, Any]:
    side = normalize_token(args.side or "")
    if side not in {"source", "target"}:
        raise SkillError("side must be one of: source, target.")
    resource_region = normalize_region(args.resource_region.strip()) if getattr(args, "resource_region", None) else None
    resource_type = None
    if getattr(args, "resource_type", None):
        resource_type = normalize_type(args.resource_type, TARGET_TYPE_ALIASES, SOURCE_TYPES | TARGET_TYPES, "ResourceType")
        if side == "source" and resource_type not in SOURCE_TYPES:
            raise SkillError(f"ResourceType {resource_type} is not supported on source side.")
        if side == "target" and resource_type not in TARGET_TYPES:
            raise SkillError(f"ResourceType {resource_type} is not supported on target side.")

    resource_id = args.id.strip() if args.id else None
    ip_value = require_ipv4(args.ip.strip(), "ip") if args.ip else None
    name = args.name.strip() if args.name else None
    if resource_type == "PrivateIP":
        if side != "target":
            raise SkillError("PrivateIP is only supported on target side.")
        if not ip_value:
            raise SkillError("PrivateIP resolve requires --ip.")
    elif resource_type in PEER_IP_TYPES and not (resource_id or name):
        raise SkillError("请提供网关或连接 ID 或名称，云下或对端 IP 无法定位该资源。")
    elif not any([resource_id, ip_value, name]):
        raise SkillError("At least one of --id, --ip or --name is required for resolve.")
    return {
        "side": side,
        "resource_type": resource_type,
        "resource_region": resource_region,
        "input_region": args.resource_region.strip() if getattr(args, "resource_region", None) else None,
        "id": resource_id,
        "ip": ip_value,
        "name": name,
    }


def path_arg_key(side: str, suffix: str) -> str:
    return f"{side}_{suffix}"


def make_path_analysis_args(side: str, resource_type: str, resource_id: Optional[str], resource_ip: Optional[str] = None) -> Dict[str, Any]:
    args: Dict[str, Any] = {
        path_arg_key(side, "type"): resource_type,
        path_arg_key(side, "id"): resource_id,
    }
    if resource_ip and resource_type in (SOURCE_IP_TYPES if side == "source" else TARGET_IP_TYPES):
        args[path_arg_key(side, "ip")] = resource_ip
    return args


def candidate_missing_fields(side: str, resource_type: str, path_args: Dict[str, Any]) -> List[str]:
    missing: List[str] = []
    id_key = path_arg_key(side, "id")
    ip_key = path_arg_key(side, "ip")
    if not path_args.get(id_key):
        missing.append("SourceId" if side == "source" else "TargetId")
    if resource_type in (SOURCE_IP_TYPES if side == "source" else TARGET_IP_TYPES) and not path_args.get(ip_key):
        missing.append("SourceIP" if side == "source" else "TargetIP")
    return missing


def build_candidate(
    resolved: Dict[str, Any],
    resource_type: str,
    resource_id: Optional[str],
    resource_ip: Optional[str] = None,
    name: Optional[str] = None,
    status: Optional[str] = None,
    vpc_id: Optional[str] = None,
    subnet_id: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    side = resolved["side"]
    path_args = make_path_analysis_args(side, resource_type, resource_id, resource_ip)
    candidate: Dict[str, Any] = {
        "side": side,
        "resource_type": resource_type,
        "resource_region": resolved.get("resource_region"),
        "id": resource_id,
        "ip": resource_ip,
        "name": name,
        "status": status,
        "vpc_id": vpc_id,
        "subnet_id": subnet_id,
        "path_analysis_args": path_args,
    }
    if extra:
        candidate.update({key: value for key, value in extra.items() if value not in (None, "", [], {})})
    candidate["missing_fields"] = candidate_missing_fields(side, resource_type, path_args)
    return candidate


def query_error_next_action(error_payload: Dict[str, Any]) -> str:
    error_code = error_code_from_payload(error_payload)
    if error_code in {"SafetyPolicyDenied", "SafetyPolicyConfirmationRequired"}:
        return "资源查询已被 ve 安全策略拦截。停止自动查询，按 volcengine-cli 的安全策略指引处理。"
    if error_code in {"AccessDenied", "Forbidden", "PermissionDenied", "Unauthorized"}:
        return "资源查询未完成：资源中心权限不足。请确认当前 ve 使用的账号具备 resourcecenter:SearchResources 权限后重试。"
    if error_code in {"MissingParameter", "InvalidParameter"}:
        return "资源查询未完成：资源中心查询参数不被接受。请补充更明确的资源 ID、IP、名称或 region 后重试。"
    return "资源查询未完成：请根据 query_attempts 中失败步骤的错误码和错误信息，补充查询条件或检查资源中心权限后重试。"


def query_attempt_display_line(attempt: Dict[str, Any]) -> str:
    parts = [
        f"API={attempt.get('action')}",
        f"状态={attempt.get('status')}",
    ]
    if attempt.get("candidate_count") is not None:
        parts.append(f"候选数={attempt.get('candidate_count')}")
    if attempt.get("error_code"):
        parts.append(f"错误码={attempt.get('error_code')}")
    request_summary = clean_request_summary(attempt.get("request_summary") or {})
    if request_summary:
        parts.append(f"查询条件={json_dumps(request_summary)}")
    if attempt.get("reason"):
        parts.append(f"原因={attempt.get('reason')}")
    return "- " + "，".join(parts)


def json_dumps(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def candidate_display_line(index: int, candidate: Dict[str, Any]) -> str:
    parts = [
        f"资源类型={candidate.get('resource_type')}",
        f"region={candidate.get('resource_region')}",
    ]
    for key, label in (
        ("id", "资源标识"),
        ("ip", "IP"),
        ("name", "名称"),
        ("status", "状态"),
        ("vpc_id", "VPC"),
        ("subnet_id", "子网"),
    ):
        if candidate.get(key):
            parts.append(f"{label}={candidate.get(key)}")
    if candidate.get("missing_fields"):
        parts.append(f"仍缺字段={', '.join(candidate.get('missing_fields'))}")
    return f"- 候选 {index}：" + "，".join(parts)


def resolve_assistant_response(payload: Dict[str, Any]) -> str:
    status = payload.get("resolution_status")
    lines = [
        "资源查询结果",
        f"- 状态：{status}",
        f"- 候选数：{payload.get('candidate_count', 0)}",
    ]
    if payload.get("resolved_input"):
        lines.append(f"- 可用于路径分析的字段：{json_dumps(payload.get('resolved_input'))}")
    if payload.get("error"):
        lines.append(f"- 错误：{json_dumps(payload.get('error'))}")

    lines.append("")
    lines.append("查询过程：")
    attempts = payload.get("query_attempts") or []
    if attempts:
        lines.extend(query_attempt_display_line(attempt) for attempt in attempts)
    else:
        lines.append("- 未调用资源中心查询 API；当前结果由本地规则生成或输入校验直接返回。")

    candidates = payload.get("candidates") or []
    if candidates:
        lines.append("")
        lines.append("候选资源：")
        lines.extend(candidate_display_line(index, candidate) for index, candidate in enumerate(candidates, start=1))

    if payload.get("next_action"):
        lines.extend(["", f"下一步：{payload.get('next_action')}"])
    return "\n".join(lines)


def finalize_resolution(resolved: Dict[str, Any], candidates: List[Dict[str, Any]], query_attempts: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    candidate_count = len(candidates)
    payload: Dict[str, Any] = {
        "operation": "resolve",
        "input": resolved,
        "query_attempts": query_attempts or [],
        "candidates": candidates,
        "candidate_count": candidate_count,
    }
    if candidate_count == 0:
        payload.update(
            {
                "ok": False,
                "resolution_status": "not_found",
                "next_action": "请检查资源标识、IP、名称、region 或资源中心权限是否正确。",
            }
        )
    elif candidate_count > 1:
        payload.update(
            {
                "ok": False,
                "resolution_status": "multiple_candidates",
                "next_action": "请用户选定一个候选，再运行 normalize。",
            }
        )
    elif candidates[0].get("missing_fields"):
        payload.update(
            {
                "ok": False,
                "resolution_status": "needs_user_confirmation",
                "next_action": "请先获得用户补充或确认后的路径分析字段。",
            }
        )
    else:
        payload.update(
            {
                "ok": True,
                "resolution_status": "resolved",
                "resolved_input": candidates[0]["path_analysis_args"],
                "next_action": "请将 resolved_input 带入 normalize，再按 CLI 确认规则发起路径分析。",
            }
        )
    payload["assistant_response"] = resolve_assistant_response(payload)
    return payload


def finalize_resolution_query_error(
    resolved: Dict[str, Any],
    query_attempts: List[Dict[str, Any]],
    exc: BaseException,
) -> Dict[str, Any]:
    error_payload = safe_exception_payload(exc)
    payload = {
        "ok": False,
        "operation": "resolve",
        "input": resolved,
        "query_attempts": query_attempts,
        "candidates": [],
        "candidate_count": 0,
        "resolution_status": "query_error",
        "error": error_payload,
        "next_action": query_error_next_action(error_payload),
    }
    payload["assistant_response"] = resolve_assistant_response(payload)
    return payload


def filter_item(key: str, values: List[str], match_type: str = "Equals") -> Dict[str, Any]:
    return {"key": key, "match_type": match_type, "values": values}


def resource_center_filter_for_na_type(resource_type: Optional[str]) -> Optional[Dict[str, Any]]:
    if not resource_type:
        return None
    return RESOURCE_CENTER_TYPE_FILTERS.get(resource_type)


def build_search_filters(resolved: Dict[str, Any]) -> List[Dict[str, Any]]:
    filters: List[Dict[str, Any]] = []
    if resolved.get("resource_region"):
        filters.append(filter_item("Region", [resolved["resource_region"]]))
    resource_center_filter = resource_center_filter_for_na_type(resolved.get("resource_type"))
    if resource_center_filter and resource_center_filter.get("filter_value"):
        filters.append(filter_item("ResourceType", [resource_center_filter["filter_value"]]))
    if resolved.get("id"):
        filters.append(filter_item("ResourceID", [resolved["id"]]))
    if resolved.get("name"):
        filters.append(filter_item("ResourceName", [resolved["name"]]))
    if resolved.get("ip") and resolved.get("resource_type") not in PEER_IP_TYPES:
        ip_obj = ipaddress.ip_address(resolved["ip"])
        filters.append(filter_item("PublicIpAddress" if ip_obj.is_global else "PrivateIpAddress", [resolved["ip"]]))
    return filters


def resource_center_filter_summary(resolved: Dict[str, Any]) -> Dict[str, Any]:
    resource_type = resolved.get("resource_type")
    mapped = resource_center_filter_for_na_type(resource_type)
    return {
        "na_resource_type": resource_type,
        "resource_center_filter": mapped,
        "mapping_status": "mapped" if mapped else ("not_applicable" if not resource_type else "not_mapped"),
    }


def public_or_private_ip(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        require_ipv4(value, "ip")
    except SkillError:
        return None
    return value


def select_resource_ip(value: Any, confirmed_ip: Optional[str]) -> Optional[str]:
    values = value if isinstance(value, list) else [value]
    candidates = {public_or_private_ip(stringify(item)) for item in values}
    candidates.discard(None)
    if confirmed_ip in candidates:
        return confirmed_ip
    return next(iter(candidates)) if len(candidates) == 1 else None


def infer_type_from_id(resource_id: Optional[str]) -> Optional[str]:
    if not resource_id:
        return None
    lowered = resource_id.lower()
    if lowered.startswith("i-"):
        return "ECS"
    if lowered.startswith("clb-"):
        return "CLB"
    if lowered.startswith("eip-"):
        return "PublicIP"
    if lowered.startswith("dcg-"):
        return "DCG"
    if lowered.startswith("vgw-"):
        return "VGW"
    if lowered.startswith(("vgc-", "tr-", "tr-attach-")):
        return "TRIPSec"
    try:
        require_public_ipv4(resource_id, "id")
        return "PublicIP"
    except SkillError:
        return None


def infer_type_from_resource(item: Dict[str, Any], requested_type: Optional[str]) -> Optional[str]:
    if requested_type:
        return requested_type
    inferred_from_id = infer_type_from_id(stringify(first_value(item, "ResourceID", "resource_id", "Identifier", "identifier")))
    if inferred_from_id:
        return inferred_from_id
    text = " ".join(
        stringify(first_value(item, key, key.lower())) or ""
        for key in ("ResourceType", "TypeName", "Service", "ResourceName")
    ).lower()
    compact = text.replace("-", "").replace("_", "").replace(" ", "")
    if "ecs" in compact:
        return "ECS"
    if "clb" in compact or "loadbalancer" in compact:
        return "CLB"
    if "eip" in compact or "publicip" in compact:
        return "PublicIP"
    if "directconnectgateway" in compact or "dcg" in compact:
        return "DCG"
    if "vpngateway" in compact or "vgw" in compact:
        return "VGW"
    if "ipsec" in compact or "vpnconnection" in compact or "trvpn" in compact:
        return "TRIPSec"
    return None


def resource_center_candidates(resolved: Dict[str, Any], items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    requested_type = resolved.get("resource_type")
    for item in items:
        if not isinstance(item, dict):
            continue
        resource_type = infer_type_from_resource(item, requested_type)
        if not resource_type:
            continue
        if resolved["side"] == "source" and resource_type not in SOURCE_TYPES:
            continue
        if resolved["side"] == "target" and resource_type not in TARGET_TYPES:
            continue

        resource_id = stringify(first_value(item, "ResourceID", "resource_id", "Identifier", "identifier"))
        name = stringify(first_value(item, "ResourceName", "resource_name"))
        region = stringify(first_value(item, "Region", "region")) or resolved.get("resource_region")
        private_ip = select_resource_ip(first_value(item, "PrivateIpAddress", "private_ip_address"), resolved.get("ip"))
        public_ip = select_resource_ip(first_value(item, "PublicIpAddress", "public_ip_address"), resolved.get("ip"))
        vpc_id = stringify(first_value(item, "VpcId", "vpc_id"))

        path_id = resource_id
        path_ip = None
        if resource_type == "ECS":
            path_ip = private_ip
        elif resource_type == "PublicIP":
            path_id = public_ip or (resource_id if infer_type_from_id(resource_id) == "PublicIP" and public_or_private_ip(resource_id) else None)
        elif resource_type == "PrivateIP":
            path_id = resolved.get("ip")
        elif resource_type in PEER_IP_TYPES:
            path_ip = resolved.get("ip")

        candidates.append(
            build_candidate(
                {**resolved, "resource_region": region},
                resource_type,
                path_id,
                path_ip,
                name=name,
                status=None,
                vpc_id=vpc_id,
                extra={
                    "resource_center_resource_id": resource_id,
                    "resource_center_resource_type": stringify(first_value(item, "ResourceType", "resource_type")),
                    "type_name": stringify(first_value(item, "TypeName", "type_name")),
                    "identifier": stringify(first_value(item, "Identifier", "identifier")),
                    "public_ip": public_ip,
                    "private_ip": private_ip,
                    "service": stringify(first_value(item, "Service", "service")),
                    "project_name": stringify(first_value(item, "ProjectName", "project_name")),
                    "source_api": "SearchResources",
                },
            )
        )
    return candidates


def resolve_private_ip(resolved: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        build_candidate(
            resolved,
            "PrivateIP",
            resolved["ip"],
            None,
            status="user_confirmed",
            extra={"source_api": "local_rule"},
        )
    ]


def resolve_resource(
    args: argparse.Namespace,
    search_api: Optional[Callable[[List[Dict[str, Any]], int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    resolved = normalize_resolve_input(args)
    if resolved.get("resource_type") == "PrivateIP":
        return finalize_resolution(resolved, resolve_private_ip(resolved), [])

    recorder = QueryAttemptRecorder(
        search_api or partial(search_resources, profile=getattr(args, "profile", None))
    )
    try:
        filters = build_search_filters(resolved)
        filter_summary = resource_center_filter_summary(resolved)
        response = recorder.search(filters, "按已知资源 ID、名称、IP 或 region 通过资源中心查询资源候选。")
        if recorder.attempts:
            recorder.attempts[-1].update(filter_summary)
    except QueryAttemptError as exc:
        if exc.query_attempts:
            exc.query_attempts[-1].update(resource_center_filter_summary(resolved))
        return finalize_resolution_query_error(resolved, exc.query_attempts, exc.original)
    items = first_list(response, "Resources", "resources")
    candidates = resource_center_candidates(resolved, items)
    return finalize_resolution(resolved, candidates, recorder.attempts)


if __name__ == "__main__":
    emit_helper_module_error("na_path_analysis_resolve.py")
