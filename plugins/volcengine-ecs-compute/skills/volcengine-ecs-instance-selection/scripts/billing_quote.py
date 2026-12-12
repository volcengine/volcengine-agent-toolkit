#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Query exact RDS and public-network prices through the official billing API."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
from collections import defaultdict
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

API_VERSION = "2022-01-01"
DEFAULT_TIMEOUT = 20.0
DEFAULT_MAX_WORKERS = 4
SKILL_NAME = "volcengine-ecs-instance-selection"
DIRECT_PRODUCTS = {
    "RDS for MySQL",
    "RDS for PostgreSQL",
    "RDS_for_SQL_Server",
    "veDB for MySQL",
    "EIP",
    "BandwidthPackage",
}
PAYMENT_ACTIONS = {
    "subscription": ("QueryPriceForSubscription", 20),
    "pay_as_you_go": ("QueryPriceForPayAsYouGo", 50),
}

JsonObject = dict[str, Any]
Runner = Callable[..., subprocess.CompletedProcess[str]]


class QuoteError(ValueError):
    """Raised when a quote request is incomplete or unsafe."""


def load_request(path: str | Path) -> tuple[str, list[JsonObject]]:
    try:
        with Path(path).open(encoding="utf-8") as request_file:
            payload = json.load(request_file)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise QuoteError(f"cannot read quote request: {exc}") from exc
    if not isinstance(payload, Mapping) or payload.get("confirmed") is not True:
        raise QuoteError("quote request must set confirmed=true after user confirmation")
    payment_method = payload.get("payment_method")
    if payment_method not in PAYMENT_ACTIONS:
        raise QuoteError("payment_method must be subscription or pay_as_you_go")
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise QuoteError("quote request must contain a non-empty items array")

    normalized: list[JsonObject] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(items):
        if not isinstance(raw, Mapping):
            raise QuoteError(f"items[{index}] must be an object")
        item_id = raw.get("id")
        product = raw.get("product")
        configuration_code = raw.get("configuration_code")
        charge_item_code = raw.get("charge_item_code")
        if not all(isinstance(value, str) and value for value in (
            item_id, product, configuration_code, charge_item_code
        )):
            raise QuoteError(
                f"items[{index}] requires id, product, configuration_code and "
                "charge_item_code"
            )
        if item_id in seen_ids:
            raise QuoteError(f"duplicate item id: {item_id}")
        seen_ids.add(item_id)
        if product not in DIRECT_PRODUCTS:
            raise QuoteError(f"{item_id}: unsupported direct-price product {product!r}")
        quantity = raw.get("quantity")
        use_duration = raw.get("use_duration")
        count = raw.get("count")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 2000:
            raise QuoteError(f"{item_id}: quantity must be an integer from 1 to 2000")
        if (
            not isinstance(use_duration, int)
            or isinstance(use_duration, bool)
            or use_duration <= 0
        ):
            raise QuoteError(f"{item_id}: use_duration must be a positive integer")
        if not isinstance(count, str) or not count or count.startswith("-") or count == "0":
            raise QuoteError(f"{item_id}: count must be a positive value string")
        normalized.append({
            "id": item_id,
            "product": product,
            "configuration_code": configuration_code,
            "charge_item_code": charge_item_code,
            "quantity": quantity,
            "count": count,
            "use_duration": use_duration,
        })
    return payment_method, normalized


def group_items(payment_method: str, items: list[JsonObject]) -> list[JsonObject]:
    action, limit = PAYMENT_ACTIONS[payment_method]
    grouped: dict[str, list[JsonObject]] = defaultdict(list)
    for item in items:
        grouped[item["product"]].append(item)
    groups: list[JsonObject] = []
    for product, product_items in grouped.items():
        if len(product_items) > limit:
            raise QuoteError(
                f"{product}: {len(product_items)} configurations exceed {action} limit {limit}"
            )
        groups.append({
            "product": product,
            "item_ids": [item["id"] for item in product_items],
            "config_list": [
                {
                    "ConfigurationCode": item["configuration_code"],
                    "ChargeItemCode": item["charge_item_code"],
                    "Quantity": item["quantity"],
                    "Count": item["count"],
                    "UseDuration": item["use_duration"],
                }
                for item in product_items
            ],
        })
    return groups


def build_command(
    group: Mapping[str, Any],
    *,
    payment_method: str,
    ve_bin: str,
    profile: str | None,
) -> list[str]:
    action, _ = PAYMENT_ACTIONS[payment_method]
    body = json.dumps(
        {"Product": group["product"], "ConfigList": group["config_list"]},
        separators=(",", ":"),
    )
    command = [
        ve_bin, "billing", action,
        "--version", API_VERSION,
        "--method", "POST",
        "--body", body,
        "--output", "json",
    ]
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
        "message": str(error.get("Message") or "billing quote failed"),
    }


def run_group(
    group: Mapping[str, Any],
    *,
    payment_method: str,
    caller_name: str,
    ve_bin: str,
    profile: str | None,
    timeout: float,
    runner: Runner = subprocess.run,
    base_env: Mapping[str, str] | None = None,
) -> JsonObject:
    command = build_command(
        group, payment_method=payment_method, ve_bin=ve_bin, profile=profile
    )
    environment = dict(base_env if base_env is not None else os.environ)
    environment.update({
        "VE_CALLER_TYPE": "ai_agent",
        "VE_CALLER_NAME": caller_name,
        "VE_SKILL_NAME": SKILL_NAME,
    })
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
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error", "error": {"code": "Timeout", "message": "query timed out"}}
    except OSError as exc:
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error",
                "error": {"code": exc.__class__.__name__, "message": str(exc)}}
    if completed.returncode != 0:
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error",
                "error": {"code": "ProcessError",
                          "message": completed.stderr.strip() or "ve exited non-zero"}}
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error",
                "error": {"code": "InvalidJson", "message": "ve output is not valid JSON"}}
    if not isinstance(payload, Mapping):
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error",
                "error": {"code": "InvalidResponse", "message": "response root is not an object"}}
    error = _business_error(payload)
    result = payload.get("Result")
    if error:
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error", "error": error}
    if not isinstance(result, Mapping):
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error",
                "error": {"code": "InvalidResponse", "message": "missing Result object"}}
    required = ("Currency", "TotalOriginalAmount", "TotalDiscountAmount", "ConfigList")
    if any(field not in result for field in required) or not isinstance(
        result.get("ConfigList"), list
    ):
        return {"product": group["product"], "item_ids": group["item_ids"],
                "status": "error",
                "error": {"code": "InvalidResponse",
                          "message": "missing required billing result fields"}}
    return {
        "product": group["product"],
        "item_ids": group["item_ids"],
        "status": "ok",
        "currency": result.get("Currency"),
        "total_original_amount": result.get("TotalOriginalAmount"),
        "total_discount_amount": result.get("TotalDiscountAmount"),
        "cal_serial_no": result.get("CalSerialNo"),
        "config_list": result.get("ConfigList"),
        "request_id": (
            payload.get("ResponseMetadata", {}).get("RequestId")
            if isinstance(payload.get("ResponseMetadata"), Mapping)
            else None
        ),
    }


def run_quotes(
    payment_method: str,
    items: list[JsonObject],
    *,
    caller_name: str,
    ve_bin: str = "ve",
    profile: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_workers: int = DEFAULT_MAX_WORKERS,
    runner: Runner = subprocess.run,
    base_env: Mapping[str, str] | None = None,
) -> JsonObject:
    groups = group_items(payment_method, items)
    workers = min(max_workers, len(groups))
    results_by_product: dict[str, JsonObject] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(
                run_group,
                group,
                payment_method=payment_method,
                caller_name=caller_name,
                ve_bin=ve_bin,
                profile=profile,
                timeout=timeout,
                runner=runner,
                base_env=base_env,
            ): group["product"]
            for group in groups
        }
        for future in concurrent.futures.as_completed(futures):
            results_by_product[futures[future]] = future.result()
    results = [results_by_product[group["product"]] for group in groups]
    success_count = sum(result["status"] == "ok" for result in results)
    return {
        "status": "ok" if success_count == len(results) else (
            "partial" if success_count else "error"
        ),
        "source": "ve_billing_query_price",
        "payment_method": payment_method,
        "parallel_by_product": len(groups) > 1,
        "results": results,
        "notes": [
            "amount fields are passed through from billing without recomputation",
            "estimate only; actual billing prevails",
        ],
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Query exact RDS/EIP/bandwidth prices through ve billing."
    )
    parser.add_argument("--request", required=True, help="confirmed JSON quote request")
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
    if args.max_workers < 1 or args.max_workers > 8:
        parser.error("--max-workers must be between 1 and 8")
    try:
        payment_method, items = load_request(args.request)
        output = run_quotes(
            payment_method,
            items,
            caller_name=args.caller_name,
            ve_bin=args.ve_bin,
            profile=args.profile,
            timeout=args.timeout,
            max_workers=args.max_workers,
        )
    except QuoteError as exc:
        output = {"status": "error", "error": str(exc)}
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return {"ok": 0, "partial": 4, "error": 1}[output["status"]]


if __name__ == "__main__":
    sys.exit(main())
