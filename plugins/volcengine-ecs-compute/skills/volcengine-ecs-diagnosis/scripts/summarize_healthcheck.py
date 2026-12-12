#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a compact, non-sensitive ECS health-check summary from saved JSON."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any


class SummaryError(RuntimeError):
    pass


def load_result(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SummaryError(f"missing evidence file: {path.name}") from exc
    except json.JSONDecodeError as exc:
        raise SummaryError(f"invalid JSON in {path.name}: {exc}") from exc

    metadata = payload.get("ResponseMetadata")
    if not isinstance(metadata, dict):
        raise SummaryError(f"missing ResponseMetadata in {path.name}")
    error = metadata.get("Error")
    if error:
        raise SummaryError(f"API error in {path.name}: {error}")

    result = payload.get("Result")
    if not isinstance(result, dict):
        raise SummaryError(f"missing Result in {path.name}")
    return result


def load_local_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SummaryError(f"missing evidence file: {path.name}") from exc
    except json.JSONDecodeError as exc:
        raise SummaryError(f"invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(payload, dict):
        raise SummaryError(f"expected object in {path.name}")
    return payload


def unique_match(
    rows: Any, key: str, expected: str, label: str
) -> dict[str, Any]:
    if not isinstance(rows, list):
        raise SummaryError(f"{label} is not a list")
    matches = [row for row in rows if isinstance(row, dict) and row.get(key) == expected]
    if len(matches) != 1:
        raise SummaryError(
            f"expected one {label} matching {key}={expected}, found {len(matches)}"
        )
    return matches[0]


def no_next_token(result: dict[str, Any]) -> bool:
    return not bool(result.get("NextToken"))


def finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SummaryError(f"{label} is not numeric")
    number = float(value)
    if not math.isfinite(number):
        raise SummaryError(f"{label} is not finite")
    return number


def metric_summary(path: Path, instance_id: str) -> dict[str, Any]:
    result = load_result(path)
    data = result.get("Data")
    if not isinstance(data, dict):
        raise SummaryError(f"missing metric Data in {path.name}")
    rows = data.get("MetricDataResults")
    if not isinstance(rows, list):
        raise SummaryError(f"missing MetricDataResults in {path.name}")

    target_rows = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        dimensions = row.get("Dimensions")
        if not isinstance(dimensions, list):
            continue
        values = {
            item.get("Value")
            for item in dimensions
            if isinstance(item, dict) and item.get("Name") == "ResourceID"
        }
        if instance_id in values:
            target_rows.append(row)

    avg_rows = [
        row for row in target_rows if str(row.get("StatisticsMethods")).lower() == "avg"
    ]
    if len(avg_rows) != 1:
        raise SummaryError(
            f"expected one avg metric series in {path.name}, found {len(avg_rows)}"
        )

    points = avg_rows[0].get("DataPoints")
    if not isinstance(points, list) or not points:
        raise SummaryError(f"avg metric series has no points in {path.name}")

    parsed_points = []
    for index, point in enumerate(points):
        if not isinstance(point, dict):
            raise SummaryError(f"metric point {index} is not an object in {path.name}")
        timestamp = point.get("Timestamp")
        if not isinstance(timestamp, int):
            raise SummaryError(f"metric point {index} has invalid timestamp in {path.name}")
        parsed_points.append(
            (timestamp, finite_number(point.get("Value"), f"{path.name} point {index}"))
        )
    parsed_points.sort()

    timestamps = [timestamp for timestamp, _ in parsed_points]
    values = [value for _, value in parsed_points]
    irregular_intervals = sum(
        current - previous != 60
        for previous, current in zip(timestamps, timestamps[1:])
    )

    peak = None
    max_rows = [
        row for row in target_rows if str(row.get("StatisticsMethods")).lower() == "max"
    ]
    if len(max_rows) == 1:
        max_points = max_rows[0].get("DataPoints")
        if isinstance(max_points, list) and max_points:
            max_values = [
                finite_number(point.get("Value"), f"{path.name} max point")
                for point in max_points
                if isinstance(point, dict)
            ]
            if max_values:
                peak = max(max_values)

    return {
        "unit": data.get("Unit"),
        "point_count": len(values),
        "first_timestamp": timestamps[0],
        "last_timestamp": timestamps[-1],
        "average": round(statistics.fmean(values), 4),
        "range_min": round(min(values), 4),
        "range_max": round(max(values), 4),
        "peak_from_max_series": round(peak, 4) if peak is not None else None,
        "irregular_interval_count": irregular_intervals,
    }


def build_summary(artifact_dir: Path, instance_id: str, region: str) -> dict[str, Any]:
    instance_result = load_result(artifact_dir / "instance.json")
    instance = unique_match(
        instance_result.get("Instances"), "InstanceId", instance_id, "instances"
    )

    interfaces = instance.get("NetworkInterfaces")
    if not isinstance(interfaces, list):
        raise SummaryError("instance NetworkInterfaces is not a list")
    primary_interfaces = [
        item
        for item in interfaces
        if isinstance(item, dict) and item.get("Type") == "primary"
    ]
    if len(primary_interfaces) != 1:
        raise SummaryError(
            f"expected one primary network interface, found {len(primary_interfaces)}"
        )
    primary_interface = primary_interfaces[0]

    volume_ids = {
        item.get("VolumeId")
        for item in instance.get("Volumes", [])
        if isinstance(item, dict) and isinstance(item.get("VolumeId"), str)
    }
    volume_result = load_result(artifact_dir / "volumes.json")
    volume_rows = volume_result.get("Volumes")
    if not isinstance(volume_rows, list):
        raise SummaryError("volumes is not a list")
    matched_volumes = [
        row
        for row in volume_rows
        if isinstance(row, dict) and row.get("VolumeId") in volume_ids
    ]
    if len(matched_volumes) != len(volume_ids):
        raise SummaryError(
            f"expected {len(volume_ids)} associated volumes, found {len(matched_volumes)}"
        )

    event_result = load_result(artifact_dir / "events.json")
    event_rows = event_result.get("SystemEvents")
    if not isinstance(event_rows, list):
        raise SummaryError("system events is not a list")
    event_summary = [
        {
            "type": row.get("Type"),
            "status": row.get("Status"),
            "impact_level": row.get("ImpactLevel"),
            "created_at": row.get("CreatedAt"),
            "operated_start_at": row.get("OperatedStartAt"),
            "operated_end_at": row.get("OperatedEndAt"),
        }
        for row in event_rows
        if isinstance(row, dict) and row.get("ResourceId") == instance_id
    ]

    eip_data = instance.get("EipAddress")
    allocation_id = (
        eip_data.get("AllocationId") if isinstance(eip_data, dict) else None
    )
    eip_summary: dict[str, Any] = {"present": bool(allocation_id)}
    if allocation_id:
        eip_result = load_result(artifact_dir / "eip.json")
        eip = unique_match(
            eip_result.get("EipAddresses"),
            "AllocationId",
            allocation_id,
            "EIP addresses",
        )
        eip_summary.update(
            {
                "query_complete": no_next_token(eip_result),
                "status": eip.get("Status"),
                "business_status": eip.get("BusinessStatus"),
                "lock_reason": eip.get("LockReason"),
                "binding_matches": eip.get("InstanceId") == instance_id,
            }
        )

    security_groups = primary_interface.get("SecurityGroupIds")
    if not isinstance(security_groups, list):
        security_groups = []
    security_group_summaries = []
    for index, security_group_id in enumerate(security_groups, start=1):
        if not isinstance(security_group_id, str):
            raise SummaryError("security group ID is not a string")
        security_group = load_result(
            artifact_dir / f"security-group-{index}.json"
        )
        if security_group.get("SecurityGroupId") != security_group_id:
            raise SummaryError(
                f"security-group-{index}.json does not match associated security group"
            )
        permissions = security_group.get("Permissions")
        if not isinstance(permissions, list):
            raise SummaryError(
                f"Permissions is not a list in security-group-{index}.json"
            )
        direction_counts: dict[str, int] = {}
        policy_counts: dict[str, int] = {}
        for permission in permissions:
            if not isinstance(permission, dict):
                continue
            direction = str(permission.get("Direction") or "unknown")
            policy = str(permission.get("Policy") or "unknown")
            direction_counts[direction] = direction_counts.get(direction, 0) + 1
            policy_counts[policy] = policy_counts.get(policy, 0) + 1
        security_group_summaries.append({
            "status": security_group.get("Status"),
            "type": security_group.get("Type"),
            "service_managed": security_group.get("ServiceManaged"),
            "rule_count": len(permissions),
            "direction_counts": direction_counts,
            "policy_counts": policy_counts,
        })

    assistant_result = load_result(artifact_dir / "cloud-assistant.json")
    assistant = unique_match(
        assistant_result.get("Instances"),
        "InstanceId",
        instance_id,
        "cloud assistant instances",
    )

    if allocation_id:
        network_probe = load_local_json(artifact_dir / "network-probe.json")
        allowed_probe_results = {
            "reply_received", "no_reply", "timeout", "tool_unavailable",
            "invalid_target", "invalid_timeout", "unsupported_platform",
        }
        if network_probe.get("result") not in allowed_probe_results:
            raise SummaryError("network-probe.json has unknown result")
        network_probe_summary = {
            key: network_probe.get(key)
            for key in (
                "method", "source", "attempted", "result", "reply_received",
                "elapsed_ms", "exit_code",
            )
            if key in network_probe
        }
    else:
        network_probe_summary = {
            "method": "icmp_echo",
            "source": "execution_host",
            "attempted": False,
            "result": "no_direct_eip",
        }

    return {
        "instance": {
            "instance_id": instance_id,
            "region": region,
            "zone_id": instance.get("ZoneId"),
            "status": instance.get("Status"),
            "instance_type_id": instance.get("InstanceTypeId"),
            "cpus": instance.get("Cpus"),
            "memory_mib": instance.get("MemorySize"),
            "os_type": instance.get("OsType"),
            "os_name": instance.get("OsName"),
            "created_at": instance.get("CreatedAt"),
            "updated_at": instance.get("UpdatedAt"),
            "charge_type": instance.get("InstanceChargeType"),
            "expired_at": (
                instance.get("ExpiredAt")
                if instance.get("InstanceChargeType") == "PrePaid"
                else None
            ),
            "stopped_mode": instance.get("StoppedMode"),
            "deletion_protection": instance.get("DeletionProtection"),
            "query_complete": no_next_token(instance_result),
        },
        "network_control_plane": {
            "primary_interface_present": True,
            "vpc_associated": bool(primary_interface.get("VpcId")),
            "subnet_associated": bool(primary_interface.get("SubnetId")),
            "security_group_count": len(security_groups),
            "security_groups": security_group_summaries,
            "eip": eip_summary,
            "connectivity_probe": network_probe_summary,
        },
        "cloud_assistant": {
            "status": assistant.get("Status"),
            "last_heartbeat_time": assistant.get("LastHeartbeatTime"),
            "query_complete": (
                len(assistant_result.get("Instances", []))
                == assistant_result.get("TotalCount")
                if isinstance(assistant_result.get("TotalCount"), int)
                else True
            ),
        },
        "events": {
            "count": len(event_summary),
            "items": event_summary,
            "query_complete": no_next_token(event_result),
        },
        "volumes": {
            "count": len(matched_volumes),
            "items": [
                {
                    "status": row.get("Status"),
                    "kind": row.get("Kind"),
                    "size_gib": row.get("Size"),
                    "volume_type": row.get("VolumeType"),
                    "error_detail": row.get("ErrorDetail"),
                    "binding_matches": row.get("InstanceId") == instance_id,
                }
                for row in matched_volumes
            ],
            "query_complete": (
                len(volume_rows) == volume_result.get("TotalCount")
                if isinstance(volume_result.get("TotalCount"), int)
                else no_next_token(volume_result)
            ),
        },
        "metrics": {
            "cpu": metric_summary(artifact_dir / "metric-cpu.json", instance_id),
            "memory": metric_summary(
                artifact_dir / "metric-memory.json", instance_id
            ),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-dir", required=True, type=Path)
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--region", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        summary = build_summary(args.artifact_dir.resolve(), args.instance_id, args.region)
    except SummaryError as exc:
        print(f"summary error: {exc}", file=sys.stderr)
        return 1
    json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
