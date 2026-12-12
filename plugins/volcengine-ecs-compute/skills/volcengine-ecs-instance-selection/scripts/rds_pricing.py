#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Discover or query exact MySQL/SQL Server charge items from one cached table."""
from __future__ import annotations

import argparse
import json

from calculator_quote import money, QuoteError
from fast_pricing import call_api, load_pricing_tables, PricingError, validate_times

PRODUCTS = ('RDS for MySQL', 'RDS_for_SQL_Server')


def select_prices(tables, *, product, region, period, times=None,
                  charge_items=(), configuration=None, search=None):
    """Keep configuration and charge codes together; never select by family alone."""
    if product not in PRODUCTS or period not in ('monthly', 'hourly'):
        raise PricingError('unsupported product or period')
    validate_times(times)
    if bool(charge_items) == (search is not None):
        raise PricingError('provide exact charge_items or a discovery search')
    if search is not None and not search.strip():
        raise PricingError('search must not be empty')
    targets = list(dict.fromkeys(charge_items)) if charge_items else [search]
    results = []
    for target in targets:
        matches = {}
        for table in tables:
            for row in table.get('Rows', []):
                if not isinstance(row, dict) or row.get('Product') != product:
                    continue
                code, config = row.get('ChargeItemCode'), row.get('ConfigurationCode')
                if not isinstance(code, str) or not isinstance(config, str):
                    continue
                if not code.endswith('_' + region):
                    continue
                if (search is None and code != target) or (search is not None and target not in code):
                    continue
                if configuration is not None and config != configuration:
                    continue
                for price in row.get('PriceInfoList', []):
                    if price.get('Period') != period or (times is not None and price.get('Times') != times):
                        continue
                    validate_times(price.get('Times'))
                    if price.get('Times') is None:
                        raise PricingError('missing table term')
                    for field in ('Price', 'OriginalAmount', 'DiscountAmount'):
                        money(price.get(field))
                    item = {
                        'configuration_code': config, 'charge_item_code': code,
                        'period': period, 'times': price['Times'],
                        'price': price['Price'], 'original_amount': price['OriginalAmount'],
                        'discount_amount': price['DiscountAmount'],
                        'attr_value': price.get('AttrValue'), 'used_amount': price.get('UsedAmount'),
                        'pricing_function': price.get('PricingFunction'),
                    }
                    # Repeated storage rows in different tables are not extra charges.
                    matches[json.dumps(item, sort_keys=True)] = item
        values = list(matches.values())
        identities = {(v['configuration_code'], v['charge_item_code']) for v in values}
        price_keys = [(v['configuration_code'], v['charge_item_code'], v['period'],
                       v['times'], v['attr_value'], str(v['used_amount'])) for v in values]
        ambiguous = len(identities) > 1 or len(price_keys) != len(set(price_keys))
        status = 'no_match' if not values else ('ambiguous' if ambiguous else 'ok')
        results.append({'query': target, 'status': status, 'matches': values})
    statuses = {r['status'] for r in results}
    status = next(iter(statuses)) if len(statuses) == 1 else ('partial' if 'ok' in statuses else 'ambiguous')
    return {
        'status': status, 'product': product, 'region': region,
        'source': 'volcengine_anonymous_pricing_table',
        'quote_scope': 'discovery' if search is not None else 'component_price',
        'account_discount_verified': False, 'results': results,
        'notes': [
            'Price may include public term discounts; preserve OriginalAmount and DiscountAmount',
            'table amounts cover Times; do not multiply by term again',
            'AttrValue/UsedAmount describe the price basis, not an entire database',
            'discovery and ambiguous matches require selection before quoting',
            'no stock or account discount guarantee',
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product', choices=PRODUCTS, required=True)
    parser.add_argument('--region', required=True)
    parser.add_argument('--period', choices=('monthly', 'hourly'), required=True)
    parser.add_argument('--times', type=int)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--charge-item', action='append', help='exact regional charge code; repeat to batch')
    mode.add_argument('--search', help='charge-code substring for discovery only')
    parser.add_argument('--configuration', help='exact configuration code to resolve ambiguity')
    parser.add_argument('--cache-file', required=True, help='one task cache per product, TTL 900 seconds')
    parser.add_argument('--refresh-cache', action='store_true')
    args = parser.parse_args(argv)
    try:
        validate_times(args.times)
        template, tables, cache = load_pricing_tables(
            product=args.product, cache_path=args.cache_file, refresh_cache=args.refresh_cache)
        output = select_prices(
            tables, product=args.product, region=args.region, period=args.period,
            times=args.times, charge_items=args.charge_item or (),
            configuration=args.configuration, search=args.search)
        output.update(template_code=template, cache=cache)
    except (PricingError, QuoteError, ValueError, TypeError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return {'ok': 0, 'no_match': 2, 'ambiguous': 3, 'partial': 4}[output['status']]


if __name__ == '__main__':
    raise SystemExit(main())
