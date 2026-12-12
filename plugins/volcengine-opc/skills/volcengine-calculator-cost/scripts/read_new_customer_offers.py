#!/usr/bin/env python3
"""Read public ECS promotion card data without executing website scripts."""
import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import re
import sys
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PAGE = "https://www.volcengine.com/activity/new"
CDN_HOSTS = {"lf6-cdn2-tos.bytegoofy.com", "lf-static-dr.bytegoofy.com"}
HTML_LIMIT = 2 * 1024 * 1024
MODULE_LIMIT = 64 * 1024 * 1024
CARD = re.compile(r"createElement\(ProductCard,\{(?P<props>[^\n]{1,180000}?)\}\),/\*#__PURE__\*/")
PRICE = re.compile(r"priceConfig:\{discountAmount:'([0-9]+(?:\.[0-9]+)?)',originalAmount:'([0-9]+(?:\.[0-9]+)?)',unit:'([^']+)'\}")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RuleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"p", "li", "div", "br"}:
            self.parts.append("\n")


def read_public(url, limit):
    request = Request(url, headers={"Accept": "*/*"})
    with build_opener(NoRedirect()).open(request, timeout=20) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Public response exceeds size limit")
    return data.decode("utf-8")


def activity_module(page):
    marker = "window.gfdatav1="
    _, found, payload = page.partition(marker)
    if not found:
        raise ValueError("Activity module manifest is missing")
    data, _ = json.JSONDecoder().raw_decode(payload.lstrip())
    modules = data["garrModules"]["data"]
    for entry in modules:
        if entry["name"] != "activity/new":
            continue
        url = entry["source_url"]
        if url.startswith("//"):
            url = "https:" + url
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.netloc not in CDN_HOSTS
                or not parsed.path.startswith(("/gftar/", "/obj/goofy/gftar/"))
                or not parsed.path.endswith("/bundles/js/main.js")
                or parsed.query or parsed.fragment):
            raise ValueError("Unexpected public activity module URL")
        return url
    raise ValueError("New customer activity module is missing")


def parse_offers(module):
    for card in CARD.finditer(module):
        props = card["props"]
        price = PRICE.search(props)
        if not price or "drawerType:'ECS'" not in props or "disableCalcPrice:true" not in props:
            continue
        name = re.search(r"\],name:'([^']+)'", props)
        code = re.search(r"\bactivityCode:'([^']+)'", props)
        rules = re.search(r"\bruleContent:'([^']*)'", props)
        fields = re.split(r"\{fieldKey:'([^']+)'", props)
        fields = dict(zip(fields[1::2], fields[2::2]))
        sku = re.search(r"defaultValueString:'(ecs\.[^']+)'", fields.get("configuration", ""))
        if not (name and code and sku and rules):
            continue
        configuration = fields.get("configuration", "")
        option = re.search(
            r"\{label:'([^']+)',value:'" + re.escape(sku[1]) + r"'\}", configuration)
        dimensions = (re.match(r"^(\d+)核(\d+(?:\.\d+)?)(?:GiB|G)(?:\s|$)", option[1])
                      if option else None)
        specs = ({"vcpu": int(dimensions[1]), "memory_gib": dimensions[2],
                  "configuration_label": option[1]}
                 if dimensions else {})
        rule_text = RuleText()
        rule_text.feed(rules[1])
        terms = "".join(rule_text.parts).strip()
        regions = sorted(set(re.findall(r"value:'(cn-[a-z]+)'", fields.get("region", "").split("description:")[0])))
        numeric_fields = {"system_disk_gib": "volume", "bandwidth_mbps": "bandWidth", "term_months": "period"}
        defaults = {}
        for label, field in numeric_fields.items():
            value = re.search(r"defaultValueNumber:(\d+)", fields.get(field, ""))
            defaults[label] = int(value[1]) if value else None
        if not regions or any(value is None for value in defaults.values()):
            continue
        stock_text = re.search(r"\bstockEmptyText:'([^']+)'", props)
        yield {
            "name": name[1], "activity_code": code[1], "ecs_sku": sku[1], "regions": regions,
            **defaults, **specs, "card_price_cny": price[1], "card_list_price_cny": price[2],
            "price_unit": price[3], "card_rules": terms,
            "sold_out_message_template": stock_text[1] if stock_text else None,
            "live_stock": None, "account_eligibility": None,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", help="Filter the regions listed by public cards")
    args = parser.parse_args()
    try:
        module_url = activity_module(read_public(PAGE, HTML_LIMIT))
        offers = list(parse_offers(read_public(module_url, MODULE_LIMIT)))
        if not offers:
            raise ValueError("No recognized fixed-price ECS cards; activity layout may have changed")
        print(json.dumps({
            "source": PAGE, "module": module_url, "evidence_type": "static_public_cards",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "offers": [offer for offer in offers if not args.region or args.region in offer["regions"]],
        }, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Cannot read public new customer cards: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
