#!/usr/bin/env python3
"""ECS-only public new-customer data; other resources use original public reference prices."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import re
import sys

# Load the card reader by path so this script also works when run directly.
_spec = importlib.util.spec_from_file_location(
    "_opc_public_card_reader", Path(__file__).with_name("read_new_customer_offers.py"))
_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reader)
PAGE, HTML_LIMIT, MODULE_LIMIT = _reader.PAGE, _reader.HTML_LIMIT, _reader.MODULE_LIMIT
activity_module, read_public, parse_offers = (
    _reader.activity_module, _reader.read_public, _reader.parse_offers)

ALIASES = {"ecs": "ECS", "volume": "volume", "ebs": "volume", "eip": "EIP",
           "rds": "RDS", "rdsmysql": "RDS", "as": "AS", "clb": "CLB", "vke": "VKE",
           "cr": "CR", "image": "CR", "registry": "CR", "镜像": "CR", "镜像仓库": "CR",
           "云镜像": "CR", "容器镜像": "CR", "弹性伸缩": "AS",
           "云负载均衡": "CLB", "容器服务": "VKE"}
METHOD = {"pay_as_you_go": "按量", "subscription": "包月"}


def amount(value):
    result = Decimal(str(value))
    if not result.is_finite() or result < 0:
        raise ValueError("Invalid public new-customer amount")
    return result


def read_offers(region=None):
    module_url = activity_module(read_public(PAGE, HTML_LIMIT))
    offers = list(parse_offers(read_public(module_url, MODULE_LIMIT)))
    if not offers:
        raise ValueError("No recognized public new-customer prices")
    # Region/SKU filtering belongs to price matching, never account eligibility.
    return {"source": PAGE, "module": module_url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "evidence_type": "static_public_cards", "scope": "public_new_customer",
            "offers": offers, "query_products": ["ECS"], "selection_region": region,
            "policy": "no account, eligibility, stock or expiry filtering"}

def product(row):
    value = str(row.get("product", "ECS" if row.get("ecs_sku") else "")).lower()
    return ALIASES.get(value, row.get("product"))


def ecs_sku(plan, resource_id=None):
    codes = [str(row.get("configuration_code", "")) for row in plan.get("items", [])
             if row.get("product") == "ECS"
             and (resource_id is None or row.get("resource_id") == resource_id)]
    canonical = {re.sub(r"\.(?:month|hour|payg|subscription)$", "", code) for code in codes}
    canonical.discard("")
    if len(canonical) == 1:
        return next(iter(canonical))
    resources = {row.get("resource_id") for row in plan.get("items", [])
                 if row.get("product") == "ECS"}
    return (plan.get("deployment_selection", {}).get("instance_type_id")
            if len(resources) <= 1 else None)


def meets_requirements(plan, line, offer, raw):
    """Check explicit hardware constraints without changing deployment selection."""
    requirements = plan.get("requirements", {}).get(line["resource_id"], {})
    supported = {"min_vcpu", "min_memory_gib", "allowed_skus"}
    if set(requirements) - supported:
        raise ValueError("Unsupported ECS activity constraints; verify them before quoting")
    if "allowed_skus" in requirements and offer["ecs_sku"] not in requirements["allowed_skus"]:
        return False
    specs = raw.get("instance_specs", {}).get(offer["ecs_sku"], {})
    for bound, field in (("min_vcpu", "vcpu"), ("min_memory_gib", "memory_gib")):
        if bound not in requirements:
            continue
        actual = specs.get(field, offer.get(field))
        if actual is None:
            raise ValueError("Missing verified activity specification: " + offer["ecs_sku"])
        if amount(actual) < amount(requirements[bound]):
            return False
    return True


def select_price(plan, line, public_prices, raw):
    """Select a public annual ECS alternative, or the supplied public reference."""
    prices = []
    region = plan["region"]
    wanted_sku = ecs_sku(plan, line["resource_id"])
    # The activity card remains an explicitly labeled alternative; it does not
    # silently change the deployment selection.
    annual = []
    if line["product"] == "ECS":
        quantities = {amount(row.get("quantity", 1)) for row in plan.get("items", [])
                      if row.get("product") == "ECS"
                      and row.get("resource_id") == line["resource_id"]}
        if len(quantities) > 1:
            raise ValueError("ECS annual reference quantity differs across payment queries")
        quantity = next(iter(quantities), amount(line.get("quantity", 1)))
        if quantity <= 0:
            raise ValueError("ECS annual reference requires positive quantity")
        for index, row in enumerate(raw.get("offers", [])):
            if (not isinstance(row, dict) or not row.get("ecs_sku")
                    or row.get("term_months") != 12 or row.get("card_price_cny") is None):
                continue
            if row.get("regions") and region not in row["regions"]:
                continue
            if row.get("region") and row["region"] != region:
                continue
            if not meets_requirements(plan, line, row, raw):
                continue
            annual.append({"amount": format(amount(row["card_price_cny"]) * quantity, "f"),
                           "method": "subscription", "label": "新客一年",
                           "basis": "public_new_customer_annual_reference",
                           "offer_index": index, "offer_sku": row["ecs_sku"],
                           "selected_sku": wanted_sku, "term_months": 12,
                           "quantity": format(quantity, "f")})
    if annual:
        return min(annual, key=lambda item: (amount(item["amount"]), item["offer_sku"]))

    for index, row in enumerate(raw.get("prices", [])):
        if line["product"] != "ECS" or not isinstance(row, dict) or product(row) != "ECS":
            continue
        if row.get("sku", row.get("ecs_sku")) and row.get("sku", row.get("ecs_sku")) != wanted_sku:
            continue
        if row.get("regions") and region not in row["regions"]:
            continue
        if row.get("region") and row["region"] != region:
            continue
        if row.get("resource_id") != line["resource_id"]:
            if not wanted_sku or row.get("sku", row.get("ecs_sku")) != wanted_sku:
                continue
        if row.get("covers") and set(row["covers"]) != set(line["covers"]):
            continue
        method = row.get("payment_method")
        if method not in METHOD or row.get("amount") is None:
            continue
        value = amount(row["amount"])
        unit = row.get("unit", "budget_window")
        if unit == "hour":
            value *= amount(plan["context"]["duration_hours"])
        elif unit == "month":
            value *= amount(plan["context"]["duration_months"])
        elif unit != "budget_window":
            raise ValueError("New-customer price unit is not a budget/hour/month amount")
        prices.append({"amount": format(value, "f"), "method": method,
                       "label": "新客" + METHOD[method], "basis": "public_new_customer",
                       "offer_index": index})
    if prices:
        return min(prices, key=lambda item: amount(item["amount"]))
    references = [{"amount": format(amount(value), "f"), "method": method,
                   "label": "最低参考·" + METHOD[method], "basis": "public_reference"}
                  for method, value in public_prices.items()
                  if method in METHOD and value is not None]
    return (min(references, key=lambda item: amount(item["amount"]))
            if references else {"amount": None, "method": None,
                                "label": "最低参考", "basis": "unavailable"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", choices=["ECS"], default="ECS",
                        help="This fixed public lookup only handles ECS cards")
    parser.add_argument("--region")
    parser.add_argument("--public-response", type=Path,
                        help="Reuse an original captured public response without querying again")
    parser.add_argument("--selection", type=Path,
                        help="Structured plan/line/public_prices data")
    args = parser.parse_args()
    raw = (json.loads(args.public_response.read_text())
           if args.public_response else read_offers(args.region))
    if args.selection:
        value = json.loads(args.selection.read_text())
        raw = {"raw": raw,
               "price": select_price(value["plan"], value["line"], value["public_prices"], raw)}
    print(json.dumps(raw, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as error:
        print("Public new-customer query failed: " + str(error), file=sys.stderr)
        raise SystemExit(1)
