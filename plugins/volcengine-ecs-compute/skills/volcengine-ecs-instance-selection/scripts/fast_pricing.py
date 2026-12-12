#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Query Volcengine anonymous pricing tables for exact ECS list prices."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

API_URL = "https://www.volcengine.com/anonymous-api/trade/price"
API_VERSION = "2020-01-01"
DEFAULT_TIMEOUT = 15.0
DEFAULT_RETRIES = 1
DEFAULT_CACHE_TTL = 900
CACHE_SCHEMA_VERSION = 1
HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Origin": "https://www.volcengine.com",
    "Referer": "https://www.volcengine.com/pricing?product=ECS&tab=2",
    "User-Agent": "volcengine-ecs-instance-selection-fast-pricing/1.0",
}

JsonObject = dict[str, Any]
RequestFunction = Callable[[str, Mapping[str, Any]], Mapping[str, Any]]
ClockFunction = Callable[[], float]


class PricingError(RuntimeError):
    """Raised when the anonymous pricing response cannot be trusted."""


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    """Keep bounded diagnostics without echoing common credential fields."""
    limit = 65536
    try:
        raw = exc.read(limit + 1)
        text = raw[:limit].decode("utf-8", errors="replace")
    except (OSError, ValueError, http.client.HTTPException):
        text = "(response body unreadable)"
        raw = b""
    finally:
        exc.close()
    if exc.headers:
        request_id = exc.headers.get("X-Tt-Logid") or exc.headers.get("X-Request-Id")
        if request_id:
            text = f"RequestId={request_id}; {text}"
    sensitive = r"(?:authorization|(?:set[-_])?cookie|(?:access|secret)[-_]?key(?:[-_]?id)?|(?:session[-_]?)?token|password|signature)"
    # Handle JSON strings first, then plain text/header-style diagnostics.
    text = re.sub(
        rf'("{sensitive}"\s*:\s*)"(?:\\.|[^"\\])*"',
        r'\1"[REDACTED]"', text, flags=re.I,
    )
    text = re.sub(
        rf"(\b{sensitive}\b\s*[:=]\s*)(?!\"\[REDACTED\]\")[^\r\n,;}}]+",
        r"\1[REDACTED]", text, flags=re.I,
    )
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    truncated = len(raw) > limit or len(text) > 2048
    text = text[:2048] + (" …[truncated]" if truncated else "")
    return text or "(empty response body)"


def _business_error(payload: Mapping[str, Any]) -> str | None:
    metadata = payload.get("ResponseMetadata")
    if isinstance(metadata, Mapping):
        error = metadata.get("Error")
        if isinstance(error, Mapping):
            code = error.get("Code") or "Unknown"
            message = error.get("Message") or "anonymous pricing request failed"
            return f"{code}: {message}"

    result = payload.get("Result")
    if isinstance(result, Mapping):
        base_resp = result.get("BaseResp")
        if isinstance(base_resp, Mapping):
            status = base_resp.get("StatusCode")
            if status not in (None, 0, "0"):
                message = base_resp.get("StatusMessage") or "anonymous pricing request failed"
                return f"StatusCode={status}: {message}"
    return None


def call_api(
    action: str,
    body: Mapping[str, Any],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    urlopen: Callable[..., Any] = urllib.request.urlopen,
    sleep: Callable[[float], None] = time.sleep,
) -> Mapping[str, Any]:
    """Call one anonymous pricing action and validate its common envelope."""

    query = urllib.parse.urlencode(
        [("Action", action), ("Version", API_VERSION)]
    )
    request = urllib.request.Request(
        f"{API_URL}?{query}",
        data=json.dumps(dict(body), separators=(",", ":")).encode("utf-8"),
        headers=HEADERS,
        method="POST",
    )

    attempts = retries + 1
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=timeout) as response:
                status = getattr(response, "status", 200)
                if status < 200 or status >= 300:
                    raise PricingError(f"{action}: unexpected HTTP status {status}")
                payload = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            transient = exc.code == 429 or 500 <= exc.code < 600
            detail = _http_error_detail(exc)
            if not transient or attempt + 1 >= attempts:
                raise PricingError(f"{action}: HTTP {exc.code}; {detail}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            if attempt + 1 >= attempts:
                raise PricingError(f"{action}: network failure: {exc}") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise PricingError(f"{action}: response is not valid JSON") from exc
        sleep(0.25 * (2**attempt))
    else:  # pragma: no cover - loop always breaks or raises
        raise PricingError(f"{action}: request failed")

    if not isinstance(payload, Mapping):
        raise PricingError(f"{action}: response root is not an object")
    error = _business_error(payload)
    if error:
        raise PricingError(f"{action}: {error}")
    if not isinstance(payload.get("Result"), Mapping):
        raise PricingError(f"{action}: missing Result object")
    return payload


def _decode_navigation(payload: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    result = payload["Result"]
    navigation = result.get("Navigation")
    if isinstance(navigation, str):
        try:
            navigation = json.loads(navigation)
        except json.JSONDecodeError as exc:
            raise PricingError("GetNavigationV2: Navigation is not valid JSON") from exc
    if isinstance(navigation, Mapping):
        navigation = navigation.get("List") or navigation.get("Children")
    if not isinstance(navigation, list):
        raise PricingError("GetNavigationV2: Navigation is not a list")
    return [node for node in navigation if isinstance(node, Mapping)]


def find_template_code(
    payload: Mapping[str, Any], product: str
) -> str:
    """Find the Type-1 calculator template for a product."""

    def walk(nodes: Iterable[Mapping[str, Any]]) -> str | None:
        for node in nodes:
            if node.get("Product") == product:
                templates = node.get("TemplateInfoList")
                if isinstance(templates, list):
                    for template in templates:
                        if (
                            isinstance(template, Mapping)
                            and template.get("Type") == 1
                            and isinstance(template.get("TemplateCode"), str)
                        ):
                            return template["TemplateCode"]
            children = node.get("Children")
            if isinstance(children, list):
                code = walk(child for child in children if isinstance(child, Mapping))
                if code:
                    return code
        return None

    code = walk(_decode_navigation(payload))
    if not code:
        raise PricingError(f"GetNavigationV2: no Type-1 template for {product!r}")
    return code


def _table_list(payload: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    tables = payload["Result"].get("TableList")
    if not isinstance(tables, list):
        raise PricingError("GetTable: missing TableList")
    return [table for table in tables if isinstance(table, Mapping)]


def _matches_region(charge_item_code: str, region: str) -> bool:
    return charge_item_code.endswith(f"_{region}")


def _is_disk_configuration(configuration_code: str) -> bool:
    return configuration_code.startswith(("EBS_", "system-EBS_"))


def _price_basis(configuration_code: str, attr_value: Any) -> str:
    if _is_disk_configuration(configuration_code) and str(attr_value) == "1":
        return "per_gib_for_period"
    return "row_price_for_period"


def validate_times(times: int | None) -> None:
    if times is not None and (type(times) is not int or times <= 0):
        raise PricingError("times must be a positive integer")


def filter_prices(
    tables: Iterable[Mapping[str, Any]],
    *,
    sku: str,
    region: str,
    period: str | None,
    attr_value: str | None = None,
    times: int | None = None,
    fuzzy: bool,
) -> list[JsonObject]:
    """Filter validated table rows without deriving or guessing prices."""

    validate_times(times)
    matches: list[JsonObject] = []
    for table in tables:
        rows = table.get("Rows")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            configuration_code = row.get("ConfigurationCode")
            charge_item_code = row.get("ChargeItemCode")
            if not isinstance(configuration_code, str) or not isinstance(
                charge_item_code, str
            ):
                continue
            sku_matches = (
                sku in configuration_code if fuzzy else sku == configuration_code
            )
            if not sku_matches or not _matches_region(charge_item_code, region):
                continue

            prices = row.get("PriceInfoList")
            if not isinstance(prices, list):
                continue
            for price_info in prices:
                if not isinstance(price_info, Mapping):
                    continue
                if times is not None and str(price_info.get("Times")) != str(times):
                    continue
                price_period = price_info.get("Period")
                if period and price_period != period:
                    continue
                if (
                    attr_value is not None
                    and str(price_info.get("AttrValue")) != attr_value
                ):
                    continue
                if (
                    not isinstance(price_period, str)
                    or price_info.get("Times") is None
                    or price_info.get("Price") is None
                ):
                    continue
                matches.append(
                    {
                        "table_code": table.get("TableCode"),
                        "configuration_code": configuration_code,
                        "charge_item_code": charge_item_code,
                        "period": price_period,
                        "times": price_info["Times"],
                        "price": str(price_info["Price"]),
                        "attr_value": price_info.get("AttrValue"),
                        "price_basis": _price_basis(
                            configuration_code, price_info.get("AttrValue")
                        ),
                    }
                )
    return matches


def _format_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def _read_cache(
    path: Path,
    *,
    product: str,
    ttl: int,
    now: float,
) -> tuple[tuple[str, list[Mapping[str, Any]], float] | None, str]:
    try:
        with path.open(encoding="utf-8") as cache_file:
            payload = json.load(cache_file)
    except FileNotFoundError:
        return None, "not_found"
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None, "invalid"

    if not isinstance(payload, Mapping):
        return None, "invalid"
    if (
        payload.get("schema_version") != CACHE_SCHEMA_VERSION
        or payload.get("product") != product
    ):
        return None, "mismatch"

    template_code = payload.get("template_code")
    fetched_at = payload.get("fetched_at")
    tables = payload.get("table_list")
    if (
        not isinstance(template_code, str)
        or not isinstance(fetched_at, (int, float))
        or isinstance(fetched_at, bool)
        or not isinstance(tables, list)
        or not all(isinstance(table, Mapping) for table in tables)
    ):
        return None, "invalid"

    age = now - float(fetched_at)
    if age < 0 or age > ttl:
        return None, "expired"
    return (template_code, list(tables), float(fetched_at)), "hit"


def _write_cache(
    path: Path,
    *,
    product: str,
    template_code: str,
    tables: list[Mapping[str, Any]],
    fetched_at: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": CACHE_SCHEMA_VERSION,
        "product": product,
        "template_code": template_code,
        "fetched_at": fetched_at,
        "table_list": tables,
    }
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_name = temporary.name
            json.dump(payload, temporary, ensure_ascii=False, separators=(",", ":"))
            temporary.write("\n")
        os.chmod(temporary_name, 0o600)
        os.replace(temporary_name, path)
        temporary_name = None
    finally:
        if temporary_name:
            Path(temporary_name).unlink(missing_ok=True)


def load_pricing_tables(
    *,
    product: str,
    request: RequestFunction = call_api,
    cache_path: str | Path | None = None,
    cache_ttl: int = DEFAULT_CACHE_TTL,
    refresh_cache: bool = False,
    clock: ClockFunction = time.time,
) -> tuple[str, list[Mapping[str, Any]], JsonObject]:
    """Load one product table, optionally reusing a short-lived session cache."""

    now = clock()
    cache_file = Path(cache_path) if cache_path is not None else None
    miss_reason = "disabled"
    if cache_file is not None and not refresh_cache:
        cached, miss_reason = _read_cache(
            cache_file,
            product=product,
            ttl=cache_ttl,
            now=now,
        )
        if cached is not None:
            template_code, tables, fetched_at = cached
            return template_code, tables, {
                "status": "hit",
                "age_seconds": round(now - fetched_at, 3),
                "ttl_seconds": cache_ttl,
                "fetched_at": _format_timestamp(fetched_at),
            }
    elif refresh_cache:
        miss_reason = "refresh_requested"

    navigation = request("GetNavigationV2", {})
    template_code = find_template_code(navigation, product)
    table_payload = request("GetTable", {"templateCode": template_code})
    tables = _table_list(table_payload)
    fetched_at = clock()
    cache_metadata: JsonObject = {
        "status": "miss" if cache_file is not None else "disabled",
        "reason": miss_reason,
        "ttl_seconds": cache_ttl,
        "fetched_at": _format_timestamp(fetched_at),
    }
    if cache_file is not None:
        try:
            _write_cache(
                cache_file,
                product=product,
                template_code=template_code,
                tables=tables,
                fetched_at=fetched_at,
            )
        except OSError as exc:
            cache_metadata["write_error"] = exc.__class__.__name__
    return template_code, tables, cache_metadata


def _price_result(
    *,
    tables: Iterable[Mapping[str, Any]],
    template_code: str,
    product: str,
    region: str,
    sku: str,
    period: str | None,
    attr_value: str | None,
    times: int | None = None,
    fuzzy: bool,
) -> JsonObject:
    matches = filter_prices(
        tables,
        sku=sku,
        region=region,
        period=period,
        attr_value=attr_value,
        fuzzy=fuzzy,
        times=times,
    )
    configuration_codes = sorted(
        {item["configuration_code"] for item in matches}
    )
    status = "ok"
    if not matches:
        status = "no_match"
    elif fuzzy and len(configuration_codes) > 1:
        status = "ambiguous"

    return {
        "status": status,
        "source": "volcengine_anonymous_pricing_table",
        "product": product,
        "region": region,
        "sku": sku,
        "match_mode": "fuzzy" if fuzzy else "exact",
        "period": period,
        "times": times,
        "quote_scope": "component_list_price",
        "attr_value": attr_value,
        "template_code": template_code,
        "configuration_codes": configuration_codes,
        "matches": matches,
        "notes": [
            "no_match applies only to the ECS Type-1 table and requested filters; "
            "it does not mean the website cannot quote this product",
            "monthly Price is the total for its Times term; do not multiply by Times",
            "anonymous list price excludes account discounts and does not prove stock",
        ],
    }


def validate_sku_periods(
    skus: Iterable[str],
    *,
    period: str | None,
    attr_value: str | None,
    fuzzy: bool,
) -> None:
    """Reject misplaced network queries before loading the ECS table."""

    for sku in skus:
        keyword = sku.strip().casefold()
        if (
            keyword == "eip"
            or keyword.startswith("eip.")
            or keyword.startswith("eip_")
            or "bandwidth" in keyword
            or keyword in {"公网", "带宽", "弹性公网ip"}
        ):
            raise PricingError(
                f"{sku}: --sku matches ConfigurationCode in the ECS Type-1 table, "
                "not product names or EIP bandwidth. For a monthly ECS order use "
                "calculator_quote.py --plan <ecs-plan.json> --live with ECS, volume "
                "and EIP components; set EIP AttrValue to the actual Mbps. "
                "This is a query scope error, not unavailable website pricing."
            )
        if fuzzy:
            continue
        if sku.startswith("ecs.") and period in {"monthly", "hourly"}:
            if period == "monthly" and not sku.endswith(".month"):
                raise PricingError(
                    f"{sku}: monthly ECS pricing requires the .month configuration code"
                )
            if period == "hourly" and sku.endswith(".month"):
                raise PricingError(
                    f"{sku}: hourly ECS pricing requires the bare configuration code"
                )
        if _is_disk_configuration(sku) and attr_value != "1":
            raise PricingError(
                f"{sku}: anonymous disk pricing requires --attr-value 1 "
                "for the per-GiB price"
            )


def lookup_many_prices(
    *,
    product: str,
    region: str,
    skus: Iterable[str],
    period: str | None = None,
    attr_value: str | None = None,
    times: int | None = None,
    fuzzy: bool = False,
    request: RequestFunction = call_api,
    cache_path: str | Path | None = None,
    cache_ttl: int = DEFAULT_CACHE_TTL,
    refresh_cache: bool = False,
    clock: ClockFunction = time.time,
) -> JsonObject:
    """Load one table and filter every requested SKU without more network calls."""

    validate_times(times)
    if times is not None and period is None:
        raise PricingError("--times requires --period")
    if product != "ECS":
        raise PricingError(
            "fast pricing is restricted to ECS; use official billing for other products"
        )
    unique_skus = list(dict.fromkeys(skus))
    if not unique_skus:
        raise PricingError("at least one SKU is required")
    validate_sku_periods(
        unique_skus,
        period=period,
        attr_value=attr_value,
        fuzzy=fuzzy,
    )

    template_code, tables, cache_metadata = load_pricing_tables(
        product=product,
        request=request,
        cache_path=cache_path,
        cache_ttl=cache_ttl,
        refresh_cache=refresh_cache,
        clock=clock,
    )
    results = [
        _price_result(
            tables=tables,
            template_code=template_code,
            product=product,
            region=region,
            sku=sku,
            period=period,
            attr_value=attr_value,
            fuzzy=fuzzy,
            times=times,
        )
        for sku in unique_skus
    ]
    statuses = {result["status"] for result in results}
    if statuses == {"ok"}:
        status = "ok"
    elif "ok" in statuses:
        status = "partial"
    elif "ambiguous" in statuses:
        status = "ambiguous"
    else:
        status = "no_match"

    return {
        "status": status,
        "source": "volcengine_anonymous_pricing_table",
        "product": product,
        "region": region,
        "skus": unique_skus,
        "match_mode": "fuzzy" if fuzzy else "exact",
        "period": period,
        "times": times,
        "quote_scope": "component_list_price",
        "attr_value": attr_value,
        "template_code": template_code,
        "cache": cache_metadata,
        "results": results,
        "notes": [
            "one loaded table is filtered for every requested SKU",
            "no_match applies only to the ECS Type-1 table and requested filters; "
            "it does not mean the website cannot quote this product",
            "monthly Price is the total for its Times term; do not multiply by Times",
            "anonymous list price excludes account discounts and does not prove stock",
        ],
    }


def lookup_prices(
    *,
    product: str,
    region: str,
    sku: str,
    period: str | None = None,
    attr_value: str | None = None,
    times: int | None = None,
    fuzzy: bool = False,
    request: RequestFunction = call_api,
    cache_path: str | Path | None = None,
    cache_ttl: int = DEFAULT_CACHE_TTL,
    refresh_cache: bool = False,
    clock: ClockFunction = time.time,
) -> JsonObject:
    """Preserve the single-SKU result while sharing the table-loading path."""

    batch = lookup_many_prices(
        product=product,
        region=region,
        skus=[sku],
        period=period,
        attr_value=attr_value,
        fuzzy=fuzzy,
        times=times,
        request=request,
        cache_path=cache_path,
        cache_ttl=cache_ttl,
        refresh_cache=refresh_cache,
        clock=clock,
    )
    result = dict(batch["results"][0])
    result["cache"] = batch["cache"]
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fast exact lookup in Volcengine anonymous ECS pricing tables."
    )
    parser.add_argument("--product", choices=("ECS",), default="ECS")
    parser.add_argument("--region", required=True)
    parser.add_argument(
        "--sku",
        action="append",
        required=True,
        help=(
            "exact ConfigurationCode; repeat for one-table batch lookup "
            "(ECS monthly uses .month, hourly uses the bare code); "
            "not a product keyword. ECS/disk/bandwidth orders use calculator_quote.py"
        ),
    )
    parser.add_argument("--period", choices=("monthly", "hourly"))
    parser.add_argument("--times", type=int, help="exact table term; no interpolation")
    parser.add_argument(
        "--attr-value",
        help=(
            "exact AttrValue filter; anonymous disk per-GiB price rows use 1, "
            "not the requested capacity"
        ),
    )
    parser.add_argument(
        "--fuzzy",
        action="store_true",
        help="allow substring matching; ambiguous configurations are not selected",
    )
    parser.add_argument(
        "--cache-file",
        help="session-scoped ECS table cache; reuse it for later ECS lookups",
    )
    parser.add_argument(
        "--cache-ttl",
        type=int,
        default=DEFAULT_CACHE_TTL,
        help=f"cache lifetime in seconds (default: {DEFAULT_CACHE_TTL})",
    )
    parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="ignore an existing cache and fetch a fresh table",
    )
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--retries", type=int, default=DEFAULT_RETRIES)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.timeout <= 0:
        _parser().error("--timeout must be positive")
    if args.retries < 0 or args.retries > 3:
        _parser().error("--retries must be between 0 and 3")
    if args.cache_ttl < 1 or args.cache_ttl > 3600:
        _parser().error("--cache-ttl must be between 1 and 3600 seconds")

    def request(action: str, body: Mapping[str, Any]) -> Mapping[str, Any]:
        return call_api(
            action,
            body,
            timeout=args.timeout,
            retries=args.retries,
        )

    try:
        common = {
            "product": args.product,
            "region": args.region,
            "period": args.period,
            "times": args.times,
            "attr_value": args.attr_value,
            "fuzzy": args.fuzzy,
            "request": request,
            "cache_path": args.cache_file,
            "cache_ttl": args.cache_ttl,
            "refresh_cache": args.refresh_cache,
        }
        if len(args.sku) == 1:
            result = lookup_prices(sku=args.sku[0], **common)
        else:
            result = lookup_many_prices(skus=args.sku, **common)
    except PricingError as exc:
        result = {"status": "error", "error": str(exc)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"ok": 0, "no_match": 2, "ambiguous": 3, "partial": 4}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
