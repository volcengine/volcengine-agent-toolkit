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

"""Shared helpers for Volcengine NA path-analysis scripts."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


SOURCE_TYPE_ALIASES = {
    "ecs": "ECS",
    "云服务器": "ECS",
    "instance": "ECS",
    "publicip": "PublicIP",
    "public-ip": "PublicIP",
    "public ip": "PublicIP",
    "internetip": "PublicIP",
    "internet-ip": "PublicIP",
    "eip": "PublicIP",
    "公网ip": "PublicIP",
    "公网 ip": "PublicIP",
    "公网": "PublicIP",
    "弹性公网ip": "PublicIP",
    "dcg": "DCG",
    "directconnectgateway": "DCG",
    "direct-connect-gateway": "DCG",
    "专线网关": "DCG",
    "tripsec": "TRIPSec",
    "tr-ipsec": "TRIPSec",
    "tr ipsec": "TRIPSec",
    "ipsec": "TRIPSec",
    "ipsec连接": "TRIPSec",
    "vgw": "VGW",
    "vpn": "VGW",
    "vpn网关": "VGW",
}

TARGET_TYPE_ALIASES = {
    **SOURCE_TYPE_ALIASES,
    "clb": "CLB",
    "slb": "CLB",
    "loadbalancer": "CLB",
    "load-balancer": "CLB",
    "负载均衡": "CLB",
    "传统负载均衡": "CLB",
    "privateip": "PrivateIP",
    "private-ip": "PrivateIP",
    "private ip": "PrivateIP",
    "私网ip": "PrivateIP",
    "私网 ip": "PrivateIP",
    "内网ip": "PrivateIP",
}

SOURCE_TYPES = {"ECS", "PublicIP", "DCG", "TRIPSec", "VGW"}
TARGET_TYPES = {"ECS", "CLB", "PublicIP", "DCG", "TRIPSec", "VGW", "PrivateIP"}
DEFAULT_API_CALL_REGION = "cn-beijing"
SOURCE_IP_TYPES = {"ECS", "DCG", "TRIPSec", "VGW"}
TARGET_IP_TYPES = {"ECS", "DCG", "TRIPSec", "VGW"}
PROTOCOLS = {"TCP", "UDP", "ICMP"}
FINISH_STATUS = "Finish"
RUNNING_STATUSES = {"Init", "Running"}
ABNORMAL_RESULT_REFERENCE_REASONS = {
    "ENIDeviceNotSupport": "不支持的 ENI 绑定资源类型",
    "SecurityGroupReject": "安全组拒绝",
    "SecurityGroupRejectDefault": "未匹配任何安全组规则，默认拒绝",
    "SecurityGroupPrefixListNotSupport": "安全组匹配暂不支持前缀列表",
    "TargetNotFoundInSubnet": "未在目的子网内找到目的 ENI",
    "NetworkACLReject": "网络 ACL 拒绝",
    "NetworkACLRejectDefault": "未匹配任何网络 ACL 规则，默认拒绝",
    "StatefulNetworkACLNotSupport": "暂不支持有状态网络 ACL",
    "EIPInstanceTypeNotSupport": "不支持的 EIP 绑定资源类型",
    "CFWDeny": "云防火墙规则拦截",
    "TargetEIPMissing": "目的未绑定 EIP，无法被公网访问",
    "EIPBlocked": "EIP 流量被安全黑洞",
    "EIPMissing": "未绑定 EIP，公网不可达",
    "Unreachable": "路由不可达，请检查路由配置",
    "NextHopNotSupport": "路由表下一跳类型不支持",
    "SystemCIDRNextHopTypeNotSystem": "检测到系统 VPC 网段路由下一跳类型为非系统类型，可能导致网络不通",
    "InvalidDNATReverseRoute": "回程路由下一跳未指向原 NGW 实例，网络不通",
    "NoListener": "未找到与端口对应的监听器",
    "PortMatchProtocolMismatch": "监听器协议不匹配",
    "ListenerACLBlackMatched": "匹配到 ACL 黑名单，连接拒绝",
    "ListenerACLWhiteMismatch": "未匹配到 ACL 白名单，连接拒绝",
    "IPTargetNotSupport": "不支持分析 IP 类型后端服务器的安全组和网络 ACL 规则",
    "NextNodeUnimplemented": "下一跳节点类型未实现",
    "CENCustomRouteNotSupport": "暂不支持 CEN 自定义路由",
    "CENRouteConflict": "CEN 路由冲突，请检查路由配置",
    "CENCbpZeroBandwidthCrossBorder": "跨境访问，出向网络连接带宽为零，限速 0kbps，目的不可达",
    "CENCbpZeroBandwidth": "跨域访问，出向网络连接带宽为零，限速 10kbps，仅能维持基本网络通信",
    "CENCbpBusinessStatusAbnormalCrossBorder": "跨境访问，带宽包到期关停，限速 0kbps，目的不可达",
    "CENCbpBusinessStatusAbnormal": "跨域访问，带宽包到期关停，限速 10kbps，仅能维持基本网络通信",
    "DCGRouteUnAvailable": "专线网关路由不可用",
    "TRNextHopBlackhole": "匹配到 TR 黑洞路由，目的不可达",
    "TRPeerAttachmentZeroBandwitchCrossBorder": "跨境访问，出向网络连接带宽为零，限速 0kbps，目的不可达",
    "TRPeerAttachmentZeroBandwitch": "跨域访问，出向网络连接带宽为零，限速 1kbps，仅能维持基本网络通信",
    "TBPBusinessStatusAbnormalCrossBorder": "跨境访问，出向网络连接带宽包到期关停，限速 0kbps，目的不可达",
    "TBPBusinessStatusAbnormal": "跨域访问，出向网络连接带宽包到期关停，限速 1kbps，仅能维持基本网络通信",
    "AttachmentWithoutRouteTable": "未匹配到 TR 路由表，网络不可达，请检查转发规则和关联转发配置",
    "VpnIPSecNoMatchRoute": "最近IPSec连接无匹配的感兴趣路由，网络不通",
    "RemoteVgcNotFound": "用户网关为云上VPN网关，但未找到对端IPSec连接",
    "SNATEntryNotFound": "未找到匹配的 SNAT 规则，无法访问公网",
    "DNATEntryNotFound": "未找到匹配的 DNAT 规则",
    "EndpointZoneNotFound": "终端节点未配置当前可用区",
    "EndpointZoneInactive": "终端节点服务状态异常",
    "EndpointNotConnected": "终端节点连接状态异常",
    "EndpointServiceResourceNotFound": "当前可用区未匹配到服务资源",
    "ListenerACLBlackMatchedServiceCIDR": "ACL黑名单匹配到云服务地址100.64.0.0/10",
    "ListenerACLWhiteMismatchServiceCIDR": "ACL白名单不包含云服务地址100.64.0.0/10",
    "SecurityGroupRejectServiceCIDR": "安全组拒绝100.64.0.0/10",
    "NetworkACLRejectServiceCIDR": "网络 ACL 拒绝云服务地址100.64.0.0/10",
}
ABNORMAL_RESULT_REFERENCE_REASONS_EN = {
    "ENIDeviceNotSupport": "Unsupported ENI Attach Type",
    "SecurityGroupReject": "Denied by security groups",
    "SecurityGroupRejectDefault": "No security group rules matched. Denied by default.",
    "SecurityGroupPrefixListNotSupport": "Security group matching does not support prefix lists.",
    "TargetNotFoundInSubnet": "Destination ENI is not found in Destination Subnet.",
    "NetworkACLReject": "Denied by Network ACL",
    "NetworkACLRejectDefault": "No Network ACL rules matched. Denied by default.",
    "StatefulNetworkACLNotSupport": "Stateful Network ACL unsupported",
    "EIPInstanceTypeNotSupport": "Unsupported EIP Attach Type",
    "CFWDeny": "Blocked by Cloud firewall rules",
    "TargetEIPMissing": "Destination is unassociated EIP. Failed to access internet.",
    "EIPBlocked": "EIP traffic is blackholed by security policies.",
    "EIPMissing": "EIP unassociated. Internet unreachable.",
    "Unreachable": "Route unreachable. Check route configurations.",
    "NextHopNotSupport": "Route table Next Hop type unsupported",
    "SystemCIDRNextHopTypeNotSystem": "The VPC CIDR block system route's Next Hop is detected as a non-system type, which may cause network failure.",
    "InvalidDNATReverseRoute": "The return route's Next Hop does not point to the original NAT gateway instance. Network unreachable.",
    "NoListener": "No listener for port found",
    "PortMatchProtocolMismatch": "Listener protocol mismatch",
    "ListenerACLBlackMatched": "Matched to ACL denylist. Connection denied.",
    "ListenerACLWhiteMismatch": "No ACL allowlist matched. Connection denied.",
    "IPTargetNotSupport": "Security groups and Network ACL rules for IP-type backend servers are not supported.",
    "NextNodeUnimplemented": "Next Hop node type not implemented",
    "CENCustomRouteNotSupport": "CEN custom routes are not supported.",
    "CENRouteConflict": "CEN route conflicts. Check route configurations.",
    "CENCbpZeroBandwidthCrossBorder": "Cross-Border Access: The outbound internet connection bandwidth is zero with rate limited to 0 kbps. Destination unreachable.",
    "CENCbpZeroBandwidth": "Cross-Region Access: The outbound internet connection bandwidth is zero with rate limited to 10 kbps, maintaining only basic network communication.",
    "CENCbpBusinessStatusAbnormalCrossBorder": "Cross-Border Access: The bandwidth package is expiration suspended with rate limited to 0 kbps. Destination unreachable.",
    "CENCbpBusinessStatusAbnormal": "Cross-Region Access: The bandwidth package is expiration suspended with rate limited to 10 kbps, maintaining only basic network communication.",
    "DCGRouteUnAvailable": "DC gateway route unavailable",
    "TRNextHopBlackhole": "Matched to TR blackhole route. Destination unreachable",
    "TRPeerAttachmentZeroBandwitchCrossBorder": "Cross-Border Access: The outbound internet connection bandwidth is zero with rate limited to 0 kbps. Destination unreachable.",
    "TRPeerAttachmentZeroBandwitch": "Cross-Region Access: The outbound internet connection bandwidth is zero with rate limited to 1 kbps, maintaining only basic network communication.",
    "TBPBusinessStatusAbnormalCrossBorder": "Cross-Border Access: The outbound internet connection bandwidth package is expiration suspended with rate limited to 0 kbps. Destination unreachable.",
    "TBPBusinessStatusAbnormal": "Cross-Region Access: The outbound internet connection bandwidth package is expiration suspended with rate limited to 1 kbps, maintaining only basic network communication.",
    "AttachmentWithoutRouteTable": "No TR route table matched. Network unreachable. Check forwarding rules and association forwarding configurations.",
    "VpnIPSecNoMatchRoute": "The closest VPN connection has no matching Protected Data Flows. Network unreachable.",
    "RemoteVgcNotFound": "The customer gateway is a VPN gateway, but without any peer VPN connections found.",
    "SNATEntryNotFound": "No matching SNAT entries found. Failed to access Internet.",
    "DNATEntryNotFound": "No matching DNAT entries found.",
    "EndpointZoneNotFound": "Endpoint not configured for the current availability zone",
    "EndpointZoneInactive": "Endpoint service status exception",
    "EndpointNotConnected": "Endpoint connection status exception",
    "EndpointServiceResourceNotFound": "No service resource matched in the current availability zone",
    "ListenerACLBlackMatchedServiceCIDR": "ACL blocklist matches Cloud Service address 100.64.0.0/10",
    "ListenerACLWhiteMismatchServiceCIDR": "ACL allowlist does not include Cloud Service address 100.64.0.0/10",
    "SecurityGroupRejectServiceCIDR": "Security groups deny 100.64.0.0/10",
    "NetworkACLRejectServiceCIDR": "Network ACL denies Cloud Service address 100.64.0.0/10",
}
TOPOLOGY_RESOURCE_TYPE_LABELS = {
    "ECS": "ECS",
    "ENI": "弹性网卡",
    "Subnet": "子网",
    "Route": "VPC路由表",
    "VGW": "VPN网关",
    "VGC": "IPsecVPN连接",
    "PublicIP": "公网IP",
    "CLB": "负载均衡",
    "PrivateIP": "私网IP",
    "SecurityGroup": "安全组",
    "NACL": "网络ACL",
    "NetworkAcl": "网络ACL",
    "DCG": "专线网关",
    "TRIPSec": "TR IPsec连接",
}
TOPOLOGY_RESOURCE_ID_FIELDS = {
    "ECS": ("EcsId", "InstanceId"),
    "ENI": ("EniId", "NetworkInterfaceId"),
    "Subnet": ("SubnetId",),
    "Route": ("RouteTableId",),
    "CEN": ("CenId",),
    "DCG": ("DcgId",),
    "PrivateIP": ("PrivateIP", "PrivateIpAddress"),
    "PublicIP": ("PublicIP", "PublicIpAddress", "EipAddress"),
    "CLB": ("LoadBalancerId", "ClbId"),
    "VGW": ("VgwId", "VpnGatewayId"),
    "VGC": ("VgcId", "VpnConnectionId", "TransitRouterAttachmentId"),
    "TRIPSec": ("TransitRouterAttachmentId", "VpnConnectionId", "VgcId"),
    "SecurityGroup": ("SecurityGroupId",),
    "NACL": ("NACLId", "NetworkAclId"),
    "NetworkAcl": ("NACLId", "NetworkAclId"),
}
REGION_IDS = {
    "cn-beijing",
    "cn-beijing2",
    "cn-datong",
    "cn-wulanchabu",
    "cn-shanghai",
    "cn-guangzhou",
    "cn-hongkong",
    "cn-hongkong-pop",
    "ap-southeast-1",
    "ap-southeast-3",
}
REGION_ALIASES = {
    **{region_id: region_id for region_id in REGION_IDS},
    "华北2（北京）": "cn-beijing",
    "华北2(北京)": "cn-beijing",
    "华北2北京": "cn-beijing",
    "华北2": "cn-beijing",
    "华北3（北京）": "cn-beijing2",
    "华北3(北京)": "cn-beijing2",
    "华北3北京": "cn-beijing2",
    "华北3": "cn-beijing2",
    "华北4（大同）": "cn-datong",
    "华北4(大同)": "cn-datong",
    "华北4大同": "cn-datong",
    "华北4": "cn-datong",
    "大同": "cn-datong",
    "华北5（乌兰察布）": "cn-wulanchabu",
    "华北5(乌兰察布)": "cn-wulanchabu",
    "华北5乌兰察布": "cn-wulanchabu",
    "华北5": "cn-wulanchabu",
    "乌兰察布": "cn-wulanchabu",
    "华东2（上海）": "cn-shanghai",
    "华东2(上海)": "cn-shanghai",
    "华东2上海": "cn-shanghai",
    "华东2": "cn-shanghai",
    "上海": "cn-shanghai",
    "华南1（广州）": "cn-guangzhou",
    "华南1(广州)": "cn-guangzhou",
    "华南1广州": "cn-guangzhou",
    "华南1": "cn-guangzhou",
    "广州": "cn-guangzhou",
    "中国香港": "cn-hongkong",
    "中国-香港": "cn-hongkong",
    "中国香港接入点": "cn-hongkong-pop",
    "中国-香港-接入点": "cn-hongkong-pop",
    "中国-香港-接入点1": "cn-hongkong-pop",
    "中国香港接入点1": "cn-hongkong-pop",
    "亚太东南（柔佛）": "ap-southeast-1",
    "亚太东南(柔佛)": "ap-southeast-1",
    "亚太东南柔佛": "ap-southeast-1",
    "柔佛": "ap-southeast-1",
    "亚太东南（雅加达）": "ap-southeast-3",
    "亚太东南(雅加达)": "ap-southeast-3",
    "亚太东南雅加达": "ap-southeast-3",
    "雅加达": "ap-southeast-3",
}
AMBIGUOUS_REGION_ALIASES = {
    "北京": ["cn-beijing", "cn-beijing2"],
    "香港": ["cn-hongkong", "cn-hongkong-pop"],
}

class SkillError(Exception):
    """Expected user-fixable error."""


def emit(payload: Dict[str, Any], exit_code: int = 0) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    raise SystemExit(exit_code)


def normalize_token(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).lower()


def normalize_region_token(value: str) -> str:
    return re.sub(r"\s+", "", value.strip()).lower()


def normalize_region(value: str) -> str:
    if not value:
        return DEFAULT_API_CALL_REGION
    token = normalize_region_token(value)
    if token in AMBIGUOUS_REGION_ALIASES:
        candidates = ", ".join(AMBIGUOUS_REGION_ALIASES[token])
        raise SkillError(f"api_call_region {value!r} 存在多个候选，请先确认其中一个：{candidates}。")
    canonical = REGION_ALIASES.get(token)
    if canonical:
        return canonical
    raise SkillError(
        f"api_call_region {value!r} 无法识别。请使用官方 RegionID，例如 cn-beijing，"
        "或使用脚本支持的中文地域名。"
    )


def api_region_input(region_override: Optional[str]) -> Dict[str, Optional[str]]:
    script_region = region_override.strip() if region_override else ""
    if script_region:
        return {"input_region": script_region, "region_source": "cli"}
    env_region = (os.getenv("VOLCENGINE_REGION") or "").strip()
    if env_region:
        return {"input_region": env_region, "region_source": "env"}
    return {"input_region": "", "region_source": "default"}


def resolve_api_call_region(region_override: Optional[str]) -> Dict[str, Optional[str]]:
    region_input = api_region_input(region_override)
    input_region = region_input["input_region"] or ""
    api_call_region = normalize_region(input_region)
    return {
        "api_call_region": api_call_region,
        "input_region": input_region if input_region and input_region != api_call_region else None,
        "region_source": region_input["region_source"],
    }


def normalize_type(value: str, aliases: Dict[str, str], allowed: Iterable[str], field: str) -> str:
    if not value:
        raise SkillError(f"{field} is required.")
    stripped = value.strip()
    canonical = aliases.get(normalize_token(stripped), stripped)
    if canonical not in set(allowed):
        raise SkillError(f"{field} must be one of {sorted(allowed)}, got {value!r}.")
    return canonical


def normalize_protocol(value: str) -> str:
    if not value:
        raise SkillError("Protocol is required.")
    protocol = value.strip().upper()
    if protocol not in PROTOCOLS:
        raise SkillError(f"Protocol must be one of {sorted(PROTOCOLS)}, got {value!r}.")
    return protocol


def parse_port(value: Optional[str], protocol: str) -> Optional[int]:
    if protocol == "ICMP":
        if value not in (None, ""):
            raise SkillError("TargetPort must be omitted when Protocol is ICMP.")
        return None
    if value in (None, ""):
        raise SkillError("TargetPort is required when Protocol is TCP or UDP.")
    try:
        port = int(value)
    except ValueError as exc:
        raise SkillError("TargetPort must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise SkillError("TargetPort must be between 1 and 65535.")
    return port


def require_ipv4(value: str, field_name: str) -> str:
    try:
        parsed = ipaddress.ip_address(value)
    except ValueError as exc:
        raise SkillError(f"{field_name} must be a valid IPv4 address.") from exc
    if parsed.version != 4:
        raise SkillError(f"{field_name} must be an IPv4 address.")
    return str(parsed)


def require_public_ipv4(value: str, field_name: str) -> str:
    normalized = require_ipv4(value, field_name)
    parsed = ipaddress.ip_address(normalized)
    if not parsed.is_global:
        raise SkillError(f"{field_name} must be a public IPv4 address.")
    return normalized


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    raise SkillError(f"Invalid boolean value: {value!r}.")


def compact_key(value: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", value.lower())


def first_value(data: Any, *names: str) -> Any:
    if not isinstance(data, dict):
        return None
    lookup = {compact_key(str(key)): value for key, value in data.items()}
    for name in names:
        value = lookup.get(compact_key(name))
        if value not in (None, ""):
            return value
    return None


def first_list(data: Any, *names: str) -> List[Any]:
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    result = first_value(data, "Result", "result") or data
    if isinstance(result, list):
        return result
    if not isinstance(result, dict):
        return []
    for name in names:
        value = first_value(result, name)
        if isinstance(value, list):
            return value
    for value in result.values():
        if isinstance(value, list):
            return value
    return []


def stringify(value: Any) -> Optional[str]:
    if value in (None, ""):
        return None
    return str(value)


def input_payload(args: argparse.Namespace, resource_type: Optional[str] = None, resource_region: Optional[str] = None) -> Dict[str, Any]:
    return {
        "side": getattr(args, "side", None),
        "resource_type": resource_type or getattr(args, "resource_type", None),
        "resource_region": resource_region or getattr(args, "resource_region", None),
        "id": getattr(args, "id", None),
        "ip": getattr(args, "ip", None),
        "name": getattr(args, "name", None),
    }


def shell_join(parts: Iterable[str]) -> str:
    return " ".join(shlex.quote(str(part)) for part in parts)


def cli_entry_path() -> Path:
    return Path(__file__).resolve().with_name("na_path_analysis.py")


def field(data: Dict[str, Any], snake_name: str, api_name: str) -> Any:
    return data.get(snake_name, data.get(api_name))


def parse_json_field(value: Any, field_name: str) -> Any:
    if value in (None, ""):
        return None
    if isinstance(value, (dict, list)):
        return value
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {"_parse_error": f"{field_name} is not valid JSON", "raw": value}

def safe_exception_payload(exc: Exception) -> Dict[str, Any]:
    payload = {"type": exc.__class__.__name__, "message": str(exc)}
    if getattr(exc, "code", None):
        payload["code"] = exc.code
    return payload


def emit_helper_module_error(module_name: str) -> None:
    forwarded_args = sys.argv[1:]
    corrected_command = shell_join([sys.executable, str(cli_entry_path()), *forwarded_args])
    emit(
        {
            "ok": False,
            "operation": "helper-module",
            "module": module_name,
            "error": f"{module_name} is a helper module and does not accept direct script subcommands.",
            "correct_command": corrected_command,
            "next_action": "请改用 correct_command 中的命令。路径分析脚本入口为 scripts/na_path_analysis.py。",
        },
        2,
    )


if __name__ == "__main__":
    emit_helper_module_error(Path(__file__).name)
