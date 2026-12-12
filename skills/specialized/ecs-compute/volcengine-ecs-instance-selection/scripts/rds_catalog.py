# SPDX-License-Identifier: MIT
"""Load current RDS calculator metadata, separately from incomplete price tables."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from fast_pricing import (
    call_api, _decode_navigation, _read_cache, _write_cache, PricingError,
)

PRODUCTS = ('RDS for MySQL', 'RDS_for_SQL_Server')


def load_catalog(product, *, request=call_api, cache_path=None, clock=time.time, refresh=False):
    if product not in PRODUCTS:
        raise PricingError('unsupported RDS product')
    path = Path(str(cache_path) + '.calculator') if cache_path else None
    scope = product + ':calculator'
    if path and not refresh:
        cached, _ = _read_cache(path, product=scope, ttl=900, now=clock())
        if cached:
            code, entries, _ = cached
            return code, entries
    navigation = request('GetNavigationV2', {})
    def find(nodes):
        for node in nodes:
            if node.get('Product') == product:
                for info in node.get('TemplateInfoList', []):
                    if info.get('Type') == 2 and info.get('TemplateCode'):
                        return info['TemplateCode']
            code = find(node.get('Children', []))
            if code:
                return code
        return None
    code = find(_decode_navigation(navigation))
    if not code:
        raise PricingError('missing RDS calculator template')
    payload = request('ListTemplate', {'TemplateCode': code})
    templates = [t for t in payload['Result'].get('List', []) if t.get('TemplateCode') == code]
    if len(templates) != 1:
        raise PricingError('missing or ambiguous RDS calculator template')
    template = templates[0].get('Template')
    if isinstance(template, str):
        template = json.loads(template)
    if not isinstance(template, dict) or not isinstance(template.get('Fields'), dict):
        raise PricingError('invalid RDS template fields')
    entries = {}
    def walk(value):
        if isinstance(value, dict):
            if value.get('Product') == product and value.get('ConfigurationCode') and value.get('ChargeItemCode'):
                item = {k: value.get(k) for k in (
                    'Product', 'ConfigurationCode', 'ChargeItemCode', 'BillingMethod',
                    'Region', 'Unit', 'BillingByUsage', 'ChargeItemRange')}
                entries[json.dumps(item, sort_keys=True)] = item
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(template['Fields'])
    if not entries:
        raise PricingError('empty RDS calculator metadata')
    result = list(entries.values())
    if path:
        _write_cache(path, product=scope, template_code=code, tables=result, fetched_at=clock())
    return code, result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product', choices=PRODUCTS, required=True)
    parser.add_argument('--region', required=True)
    parser.add_argument('--search', required=True, help='narrow charge-code substring; discovery only')
    parser.add_argument('--period', choices=('monthly', 'hourly'), required=True)
    parser.add_argument('--cache-file', required=True)
    parser.add_argument('--refresh-cache', action='store_true')
    args = parser.parse_args(argv)
    try:
        if not args.search.strip():
            raise PricingError('search must not be empty')
        code, entries = load_catalog(args.product, cache_path=args.cache_file, refresh=args.refresh_cache)
        method = 'monthly' if args.period == 'monthly' else 'configuration_hourly'
        selected = [e for e in entries if e.get('Region') == args.region
                    and e.get('BillingMethod') == method
                    and args.search in e['ChargeItemCode']]
        output = {'status': 'ok' if selected else 'no_match', 'quote_scope': 'metadata_only',
                  'template_code': code, 'matches': selected,
                  'notes': ['metadata is not a quote or compatibility/stock proof; select exact pairs']}
    except (OSError, ValueError, TypeError, PricingError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if selected else 2


if __name__ == '__main__':
    raise SystemExit(main())
