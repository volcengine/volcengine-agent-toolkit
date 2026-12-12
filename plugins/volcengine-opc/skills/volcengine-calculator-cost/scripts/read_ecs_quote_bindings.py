#!/usr/bin/env python3
"""Discover ECS and attached PL0 disk quote bindings via anonymous GET."""
import argparse
import json
import re
import sys
from urllib.parse import urlencode

from read_new_customer_offers import read_public

CATALOG = "https://www.volcengine.com/pricing?product=volume&tab=2"
TEMPLATE_API = "https://www.volcengine.com/anonymous-api/trade/price"


def objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from objects(child)


def ecs_template_code(html):
    marker = re.search(r"\b_ROUTER_DATA\s*=\s*(?=\{)", html)
    if marker is None:
        raise ValueError("No public routing data in the pricing page")
    router, _ = json.JSONDecoder().raw_decode(html[marker.end():])
    nav = router["loaderData"]["__ssr_without_user/pricing/page"]["navData"]
    if isinstance(nav, str):
        nav = json.loads(nav)
    codes = {
        entry["TemplateCode"]
        for item in objects(nav) if item.get("Product") == "ECS"
        for entry in item.get("TemplateInfoList", [])
        if entry.get("Type") == 2 and "web" in entry.get("Platform", "").split(",")
    }
    if len(codes) != 1 or not re.fullmatch(r"CLT[A-Za-z0-9]+", next(iter(codes))):
        raise ValueError("Expected exactly one ECS web calculator template")
    return next(iter(codes))


def select_bindings(template, region, sku, include_data_disk=False):
    disk_roles = {"系统盘": "system_disk"}
    if include_data_disk:
        disk_roles["数据盘"] = "data_disk"
    matches = {}
    for row in objects(template):
        product = row.get("Product")
        name = row.get("ConfigurationName", "")
        pay = row.get("PayType")
        if row.get("Region") != region or pay not in {"pre", "post"}:
            continue
        if product == "ECS" and name in {sku, sku + ".month"}:
            role = "compute"
        elif product == "volume":
            parts = name.split("-")
            if len(parts) < 3 or parts[0] not in disk_roles or parts[-2] != "PL0":
                continue
            role = disk_roles[parts[0]]
        else:
            continue
        if row.get("BillingMethod") != {"pre": "monthly", "post": "configuration_hourly"}[pay]:
            continue
        key = (role, pay)
        fields = ("Product", "ConfigurationCode", "ChargeItemCode", "Unit", "BillingMethod",
                  "ChargeItemRange", "AvailableZone", "DisplayName")
        binding = {field: row[field] for field in fields if field in row}
        if not all(binding.get(field) for field in fields[:5]):
            continue
        matches.setdefault(key, {})[(binding["Product"], binding["ConfigurationCode"], binding["ChargeItemCode"])] = binding

    rows = []
    missing = []
    for role in ("compute", *disk_roles.values()):
        for pay in ("pre", "post"):
            method = "subscription" if pay == "pre" else "pay_as_you_go"
            candidates = matches.get((role, pay), {})
            if len(candidates) != 1:
                missing.append({"role": role, "payment_method": method, "matches": len(candidates)})
                continue
            rows.append({"role": role, "payment_method": method, **next(iter(candidates.values()))})
    return rows, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--sku", required=True)
    parser.add_argument("--include-data-disk", action="store_true", help="Also extract attached PL0 data disk bindings")
    args = parser.parse_args()
    try:
        code = ecs_template_code(read_public(CATALOG, 8 * 1024 * 1024))
        url = TEMPLATE_API + "?" + urlencode(
            {"Action": "ListTemplate", "Version": "2020-01-01", "TemplateCode": code}
        )
        response = json.loads(read_public(url, 32 * 1024 * 1024))
        metadata = response["ResponseMetadata"]
        if metadata.get("Error"):
            raise ValueError("Anonymous template API returned a business error")
        candidates = [row for row in response["Result"]["List"] if row["TemplateCode"] == code]
        if len(candidates) != 1:
            raise ValueError("No unique matching public calculator template returned")
        rows, missing = select_bindings(
            json.loads(candidates[0]["Template"]), args.region, args.sku, args.include_data_disk
        )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Cannot read public ECS bindings: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "catalog_url": CATALOG, "template_url": url, "request_id": metadata.get("RequestId"),
        "region": args.region, "sku": args.sku, "bindings": rows, "missing": missing,
    }, ensure_ascii=False))
    return 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
