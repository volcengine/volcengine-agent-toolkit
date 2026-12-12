#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run independent ECS inventory checks concurrently and emit stable JSON."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

API_VERSION = "2020-04-01"
DEFAULT_TIMEOUT = 20.0
DEFAULT_MAX_WORKERS = 6
MAX_QUERIES = 50
SKILL_NAME = "volcengine-ecs-instance-selection"
ALLOWED_DESTINATION_RESOURCES = frozenset({"InstanceType", "VolumeType"})
ALLOWED_INSTANCE_CHARGE_TYPES = frozenset({"PostPaid", "PrePaid"})
ALLOWED_SPOT_STRATEGIES = frozenset({"NoSpot", "SpotAsPriceGo"})
ALLOWED_VOLUME_TYPES = frozenset({"ESSD_PL0", "ESSD_FlexPL"})

JsonObject = dict[str, Any]
Runner = Callable[..., subprocess.CompletedProcess[str]]


class InventoryError(ValueError):
    """Raised when a query plan is unsafe or malformed."""


def load_plan(path: str | Path) -> list[JsonObject]:
    try:
        with Path(path).open(encoding="utf-8") as plan_file:
            payload = json.load(plan_file)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InventoryError(f"cannot read query plan: {exc}") from exc
    if not isinstance(payload, Mapping) or not isinstance(payload.get("queries"), list):
        raise InventoryError("query plan must contain a queries array")
    queries = payload["queries"]
    if not queries or len(queries) > MAX_QUERIES:
        raise InventoryError(f"queries must contain 1-{MAX_QUERIES} items")

    normalized: list[JsonObject] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(queries):
        if not isinstance(raw, Mapping):
            raise InventoryError(f"queries[{index}] must be an object")
        query_id = raw.get("id")
        region = raw.get("region")
        zone_id = raw.get("zone_id")
        destination = raw.get("destination_resource")
        charge_type = raw.get("instance_charge_type")
        if not all(isinstance(value, str) and value for value in (
            query_id, region, zone_id, destination
        )):
            raise InventoryError(
                f"queries[{index}] requires non-empty id, region, zone_id and "
                "destination_resource"
            )
        if query_id in seen_ids:
            raise InventoryError(f"duplicate query id: {query_id}")
        seen_ids.add(query_id)
        if destination not in ALLOWED_DESTINATION_RESOURCES:
            raise InventoryError(f"{query_id}: unsupported destination_resource")
        if not isinstance(charge_type, str) or not charge_type:
            raise InventoryError(f"{query_id}: instance_charge_type is required")
        if charge_type not in ALLOWED_INSTANCE_CHARGE_TYPES:
            raise InventoryError(f"{query_id}: unsupported instance_charge_type")

        item: JsonObject = {
            "id": query_id,
            "region": region,
            "zone_id": zone_id,
            "destination_resource": destination,
            "instance_charge_type": charge_type,
        }
        if destination == "InstanceType":
            instance_type_id = raw.get("instance_type_id")
            if not isinstance(instance_type_id, str) or not instance_type_id:
                raise InventoryError(f"{query_id}: instance_type_id is required")
            item["instance_type_id"] = instance_type_id
            if charge_type == "PostPaid":
                spot_strategy = raw.get("spot_strategy", "NoSpot")
                if spot_strategy not in ALLOWED_SPOT_STRATEGIES:
                    raise InventoryError(f"{query_id}: unsupported spot_strategy")
                item["spot_strategy"] = spot_strategy
            elif "spot_strategy" in raw:
                raise InventoryError(
                    f"{query_id}: spot_strategy is only valid for PostPaid"
                )
        else:
            volume_type = raw.get("volume_type")
            if not isinstance(volume_type, str) or not volume_type:
                raise InventoryError(f"{query_id}: volume_type is required")
            if volume_type not in ALLOWED_VOLUME_TYPES:
                raise InventoryError(f"{query_id}: unsupported volume_type")
            item["volume_type"] = volume_type
        normalized.append(item)
    return normalized


def build_command(query: Mapping[str, Any], *, ve_bin: str, profile: str | None) -> list[str]:
    command = [
        ve_bin,
        "ecs",
        "DescribeAvailableResource",
        "--region",
        query["region"],
        "--version",
        API_VERSION,
        "--ZoneId",
        query["zone_id"],
        "--DestinationResource",
        query["destination_resource"],
        "--InstanceChargeType",
        query["instance_charge_type"],
        "--output",
        "json",
    ]
    if query["destination_resource"] == "InstanceType":
        command.extend(["--InstanceTypeId", query["instance_type_id"]])
        if query["instance_charge_type"] == "PostPaid":
            command.extend(["--SpotStrategy", query["spot_strategy"]])
    else:
        command.extend(["--VolumeType", query["volume_type"]])
    if profile:
        command.extend(["--profile", profile])
    return command


def _business_error(payload: Mapping[str, Any]) -> JsonObject | None:
    metadata = payload.get("ResponseMetadata")
    if not isinstance(metadata, Mapping):
        return None
    error = metadata.get("Error")
    if not isinstance(error, Mapping):
        return None
    return {
        "code": str(error.get("Code") or "Unknown"),
        "message": str(error.get("Message") or "inventory query failed"),
    }


def _availability(payload: Mapping[str, Any], query: Mapping[str, Any]) -> str:
    result = payload.get("Result")
    zones = result.get("AvailableZones") if isinstance(result, Mapping) else None
    if not isinstance(zones, list):
        return "unknown"
    target_value = query.get("instance_type_id") or query.get("volume_type")
    for zone in zones:
        if not isinstance(zone, Mapping) or zone.get("ZoneId") != query["zone_id"]:
            continue
        resources = zone.get("AvailableResources")
        if not isinstance(resources, list):
            return "unknown"
        for resource in resources:
            if (
                not isinstance(resource, Mapping)
                or resource.get("Type") != query["destination_resource"]
            ):
                continue
            supported = resource.get("SupportedResources")
            if not isinstance(supported, list):
                continue
            for item in supported:
                if not isinstance(item, Mapping) or item.get("Value") != target_value:
                    continue
                status = item.get("Status")
                if status == "Available":
                    return "available"
                if status == "SoldOut":
                    return "sold_out"
                return "unknown"
    return "unknown"


def run_one(
    query: Mapping[str, Any],
    *,
    caller_name: str,
    ve_bin: str,
    profile: str | None,
    timeout: float,
    runner: Runner = subprocess.run,
    base_env: Mapping[str, str] | None = None,
) -> JsonObject:
    command = build_command(query, ve_bin=ve_bin, profile=profile)
    environment = dict(base_env if base_env is not None else os.environ)
    environment.update({
        "VE_CALLER_TYPE": "ai_agent",
        "VE_CALLER_NAME": caller_name,
        "VE_SKILL_NAME": SKILL_NAME,
    })
    request = dict(query)
    try:
        completed = runner(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=environment,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request, "error": {"code": "Timeout", "message": "query timed out"}}
    except OSError as exc:
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request,
                "error": {"code": exc.__class__.__name__, "message": str(exc)}}

    if completed.returncode != 0:
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request,
                "error": {"code": "ProcessError",
                          "message": completed.stderr.strip() or "ve exited non-zero"}}
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request,
                "error": {"code": "InvalidJson", "message": "ve output is not valid JSON"}}
    if not isinstance(payload, Mapping):
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request,
                "error": {"code": "InvalidResponse", "message": "response root is not an object"}}
    error = _business_error(payload)
    if error:
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request, "error": error}
    result = payload.get("Result")
    if not isinstance(result, Mapping) or not isinstance(
        result.get("AvailableZones"), list
    ):
        return {"id": query["id"], "status": "error", "availability": "unknown",
                "request": request,
                "error": {"code": "InvalidResponse",
                          "message": "missing Result.AvailableZones array"}}
    return {
        "id": query["id"],
        "status": "ok",
        "availability": _availability(payload, query),
        "request": request,
        "request_id": (
            payload.get("ResponseMetadata", {}).get("RequestId")
            if isinstance(payload.get("ResponseMetadata"), Mapping)
            else None
        ),
    }


def run_batch(
    queries: list[JsonObject],
    *,
    caller_name: str,
    ve_bin: str = "ve",
    profile: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_workers: int = DEFAULT_MAX_WORKERS,
    runner: Runner = subprocess.run,
    base_env: Mapping[str, str] | None = None,
) -> JsonObject:
    workers = min(max_workers, len(queries))
    results_by_id: dict[str, JsonObject] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(
                run_one,
                query,
                caller_name=caller_name,
                ve_bin=ve_bin,
                profile=profile,
                timeout=timeout,
                runner=runner,
                base_env=base_env,
            ): query["id"]
            for query in queries
        }
        for future in concurrent.futures.as_completed(futures):
            results_by_id[futures[future]] = future.result()
    results = [results_by_id[query["id"]] for query in queries]
    success_count = sum(result["status"] == "ok" for result in results)
    return {
        "status": "ok" if success_count == len(results) else (
            "partial" if success_count else "error"
        ),
        "source": "ve_ecs_describe_available_resource",
        "parallel": True,
        "max_workers": workers,
        "results": results,
        "notes": [
            "availability is scoped to each request and query time",
            "available does not guarantee requested quantity or reserved capacity",
        ],
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run multiple independent ECS inventory queries concurrently."
    )
    parser.add_argument("--plan", required=True, help="JSON file containing queries[]")
    parser.add_argument("--caller-name", required=True)
    parser.add_argument("--profile")
    parser.add_argument("--ve-bin", default="ve")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--max-workers", type=int, default=DEFAULT_MAX_WORKERS)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.max_workers < 1 or args.max_workers > 10:
        parser.error("--max-workers must be between 1 and 10")
    try:
        queries = load_plan(args.plan)
        output = run_batch(
            queries,
            caller_name=args.caller_name,
            ve_bin=args.ve_bin,
            profile=args.profile,
            timeout=args.timeout,
            max_workers=args.max_workers,
        )
    except InventoryError as exc:
        output = {"status": "error", "error": str(exc)}
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return {"ok": 0, "partial": 4, "error": 1}[output["status"]]


if __name__ == "__main__":
    sys.exit(main())
