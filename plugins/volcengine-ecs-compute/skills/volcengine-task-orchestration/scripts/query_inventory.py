#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read a bounded inventory using a reviewed product query contract."""

import argparse
import json
import re
import subprocess
from pathlib import Path


def field(value, path):
    if not isinstance(path, list) or not path:
        raise ValueError("Invalid response path")
    for key in path:
        if not isinstance(key, str) or not isinstance(value, dict) or key not in value:
            raise ValueError("Required response field missing")
        value = value[key]
    return value


def validate(contract, region, max_pages, timeout):
    if not isinstance(contract, dict):
        raise ValueError("Invalid contract")
    if not re.fullmatch(r"[a-z][a-z0-9]*", contract.get("service", "")):
        raise ValueError("Invalid service")
    if not re.fullmatch(r"(?:Describe|List)[A-Za-z0-9]+", contract.get("action", "")):
        raise ValueError("Only reviewed inventory queries are permitted")
    if not re.fullmatch(r"[a-z][a-z0-9-]+", region):
        raise ValueError("Explicit region required")
    if not 1 <= max_pages <= 1000 or not 0 < timeout <= 60:
        raise ValueError("Invalid query budget")
    for key in ("id_field", "name_field"):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", contract.get(key, "")):
            raise ValueError("Invalid identity field")
    if not isinstance(contract.get("prefix"), str) or not contract["prefix"].strip():
        raise ValueError("Explicit nonempty name prefix required")
    pagination = contract.get("pagination")
    if not isinstance(pagination, dict) or pagination.get("kind") not in ("token", "page"):
        raise ValueError("Explicit pagination contract required")
    parameters = contract.get("parameters", {})
    if not isinstance(parameters, dict):
        raise ValueError("Invalid query parameters")
    reserved = {"region", "Region", "body", "config", "profile", "endpoint", "output"}
    pagination_keys = [pagination.get("size_parameter"), pagination.get(
        "token_parameter" if pagination["kind"] == "token" else "page_parameter")]
    for key in list(parameters) + pagination_keys:
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9.]*", key) or key in reserved:
            raise ValueError("Invalid query parameter")
    if set(parameters) & set(pagination_keys) or len(set(pagination_keys)) != 2:
        raise ValueError("Conflicting pagination parameters")
    if any(not isinstance(value, (str, int, bool)) or isinstance(value, str) and value.startswith("-")
           for value in parameters.values()):
        raise ValueError("Unsafe query parameter value")


def scan(contract, region, max_pages=100, timeout=15):
    validate(contract, region, max_pages, timeout)
    pagination = contract["pagination"]
    seen_tokens = set()
    seen_ids = set()
    resource_ids = set()
    receipts = []
    scanned = 0
    token = None
    expected_total = None
    result = {"status": "unknown", "resource_ids": [], "pages": receipts,
              "scope": "reviewed_contract_name_prefix_only",
              "note": "Name matches are candidates, not proof of task ownership or permission to delete."}
    for page in range(1, max_pages + 1):
        command = ["ve", contract["service"], contract["action"], "--region", region]
        for key, value in contract.get("parameters", {}).items():
            command.extend(["--" + key, str(value)])
        command.extend(["--" + pagination["size_parameter"], "100"])
        if pagination["kind"] == "page":
            command.extend(["--" + pagination["page_parameter"], str(page)])
        elif token:
            command.extend(["--" + pagination["token_parameter"], token])
        receipt = {"page": page, "status": "unknown"}
        receipts.append(receipt)
        try:
            response = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
            receipt["exit_code"] = response.returncode
            if response.returncode != 0 or len(response.stdout) > 8 * 1024 * 1024:
                raise ValueError("Query failed")
            payload = json.loads(response.stdout)
            if not isinstance(payload, dict):
                raise ValueError("Invalid response")
            metadata = payload.get("ResponseMetadata", {})
            if not isinstance(metadata, dict) or metadata.get("Error"):
                raise ValueError("API error")
            items = field(payload, contract["items_path"])
            if not isinstance(items, list):
                raise ValueError("Invalid inventory")
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("Invalid item")
                name = item.get(contract["name_field"])
                identifier = item.get(contract["id_field"])
                if not isinstance(name, str) or not isinstance(identifier, str) or not identifier:
                    raise ValueError("Missing item identity")
                if identifier in seen_ids:
                    raise ValueError("Repeated inventory item")
                seen_ids.add(identifier)
                if name.startswith(contract["prefix"]):
                    resource_ids.add(identifier)
            scanned += len(items)
            complete = False
            if pagination["kind"] == "token":
                token = field(payload, pagination["token_path"])
                if token is not None and not isinstance(token, str):
                    raise ValueError("Invalid cursor")
                complete = not token
                if token:
                    if token in seen_tokens:
                        raise ValueError("Repeated cursor")
                    seen_tokens.add(token)
            else:
                total = field(payload, pagination["total_path"])
                if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                    raise ValueError("Invalid total")
                if expected_total is not None and total != expected_total:
                    raise ValueError("Inventory changed during pagination")
                expected_total = total
                if scanned > total or not items and scanned < total:
                    raise ValueError("Incomplete page")
                complete = scanned == total
            receipt.update(status="read", item_count=len(items))
            if complete:
                result.update(status="residual" if resource_ids else "clean",
                              resource_ids=sorted(resource_ids), scanned=scanned)
                return result
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
            result.update(reason="query_failed_or_contract_incomplete",
                          resource_ids=sorted(resource_ids), scanned=scanned)
            return result
    result.update(reason="page_budget_exhausted", resource_ids=sorted(resource_ids), scanned=scanned)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True, type=Path)
    parser.add_argument("--region", required=True)
    parser.add_argument("--max-pages", type=int, default=100)
    parser.add_argument("--timeout", type=float, default=15)
    args = parser.parse_args()
    try:
        if args.contract.stat().st_size > 1024 * 1024:
            raise ValueError("Contract too large")
        contract = json.loads(args.contract.read_text())
        result = scan(contract, args.region, args.max_pages, args.timeout)
    except (OSError, ValueError):
        parser.exit(2, "Invalid or unreadable inventory contract; no response values emitted.\n")
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit({"clean": 0, "residual": 1, "unknown": 2}[result["status"]])


if __name__ == "__main__":
    main()
