# SPDX-License-Identifier: MIT
"""Discover exact monthly ECS, disk and EIP codes from the ECS Type-2 template."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from fast_pricing import call_api, _decode_navigation, _read_cache, _write_cache, PricingError

PRODUCTS = ('ECS', 'volume', 'EIP')
FIELDS = ('Product', 'ConfigurationCode', 'ChargeItemCode', 'BillingMethod',
          'Region', 'Unit', 'BillingByUsage', 'ChargeItemRange', 'AvailableZone')


def load_catalog(*, request=call_api, cache_path=None, clock=time.time, refresh=False):
    path = Path(str(cache_path) + '.ecs-calculator') if cache_path else None
    scope = 'ECS:calculator'
    if path and not refresh:
        cached, _ = _read_cache(path, product=scope, ttl=900, now=clock())
        if cached:
            code, entries, _ = cached
            return code, entries

    def find(nodes):
        for node in nodes:
            if node.get('Product') == 'ECS':
                for info in node.get('TemplateInfoList', []):
                    if isinstance(info, dict) and info.get('Type') == 2 and info.get('TemplateCode'):
                        return info['TemplateCode']
            code = find(n for n in node.get('Children', []) if isinstance(n, dict))
            if code:
                return code
        return None

    code = find(_decode_navigation(request('GetNavigationV2', {})))
    if not code:
        raise PricingError('GetNavigationV2: missing ECS Type-2 calculator template')
    payload = request('ListTemplate', {'TemplateCode': code})
    templates = [t for t in payload['Result'].get('List', [])
                 if isinstance(t, dict) and t.get('TemplateCode') == code]
    if len(templates) != 1:
        raise PricingError('ListTemplate: missing or ambiguous ECS calculator template')
    template = templates[0].get('Template')
    if isinstance(template, str):
        try:
            template = json.loads(template)
        except ValueError as exc:
            raise PricingError('ListTemplate: invalid ECS template JSON') from exc
    if not isinstance(template, dict) or not isinstance(template.get('Fields'), dict):
        raise PricingError('ListTemplate: invalid ECS template fields')
    entries = {}

    def walk(value):
        if isinstance(value, dict):
            if (value.get('Product') in PRODUCTS
                    and isinstance(value.get('ConfigurationCode'), str)
                    and isinstance(value.get('ChargeItemCode'), str)):
                item = {k: value.get(k) for k in FIELDS}
                entries[json.dumps(item, sort_keys=True)] = item
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(template['Fields'])
    if not entries:
        raise PricingError('ListTemplate: empty ECS calculator metadata')
    result = list(entries.values())
    if path:
        _write_cache(path, product=scope, template_code=code, tables=result, fetched_at=clock())
    return code, result


def select_entries(entries, *, region, configurations=(), searches=(), product=None):
    """Match exact configuration codes; never derive charge codes from SKU names."""
    return [e for e in entries if e.get('Region') == region
            and e.get('BillingMethod') == 'monthly'
            and e.get('BillingByUsage') is False
            and (product is None or e.get('Product') == product)
            and (e.get('ConfigurationCode') in configurations
                 or any(s in e.get('ConfigurationCode', '') for s in searches))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--region', required=True)
    parser.add_argument('--configuration', action='append', default=[],
                        help='exact configuration code; repeat for compute/disks/EIP')
    parser.add_argument('--search', action='append', default=[],
                        help='configuration substring for discovery; select exact returned pairs')
    parser.add_argument('--product', choices=PRODUCTS)
    parser.add_argument('--cache-file', required=True)
    parser.add_argument('--refresh-cache', action='store_true')
    args = parser.parse_args(argv)
    try:
        if not (args.configuration or args.search) or any(
                not s.strip() for s in args.configuration + args.search):
            raise PricingError('supply nonempty --configuration or --search')
        code, entries = load_catalog(cache_path=args.cache_file, refresh=args.refresh_cache)
        selected = select_entries(entries, region=args.region,
                                  configurations=args.configuration, searches=args.search,
                                  product=args.product)
        missing = sorted(set(args.configuration) - {e['ConfigurationCode'] for e in selected})
        missing_searches = [s for s in args.search
                            if not any(s in e['ConfigurationCode'] for e in selected)]
        incomplete = bool(missing or missing_searches or not selected)
        output = {'status': 'no_match' if incomplete else 'ok', 'quote_scope': 'metadata_only',
                  'template_code': code, 'region': args.region, 'matches': selected,
                  'missing_configurations': missing,
                  'missing_searches': missing_searches,
                  'notes': ['copy exact Product/ConfigurationCode/ChargeItemCode pairs',
                            'metadata is not price, compatibility or stock evidence']}
    except (OSError, ValueError, TypeError, PricingError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 2 if incomplete else 0


if __name__ == '__main__':
    raise SystemExit(main())
