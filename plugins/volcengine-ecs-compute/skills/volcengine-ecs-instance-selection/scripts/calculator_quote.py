#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Prepare browser calculator requests and validate their returned quotes.

Use --live for direct anonymous pricing; --response validates captured quotes.
Never export browser cookies to this tool.
Only observed monthly ECS/volume/EIP and RDS compute/storage contracts are supported.
"""
from __future__ import annotations

import argparse
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from fast_pricing import call_api, PricingError
from rds_catalog import load_catalog

RDS_PRODUCTS = ('RDS for MySQL', 'RDS_for_SQL_Server')


class QuoteError(ValueError):
    """The quote cannot be safely used."""


def money(value):
    if not isinstance(value, str) or len(value) > 80:
        raise QuoteError("amount must be an unmasked decimal string")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise QuoteError("invalid amount") from exc
    if not number.is_finite() or number < 0 or number > Decimal('1e18'):
        raise QuoteError("invalid amount range")
    return number


def display_amount(value):
    number = money(value)
    rounded = number.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return format(max(rounded, Decimal('0.01')) if number > 0 else rounded, '.2f')


def positive_int(value, name):
    if type(value) is not int or value <= 0:
        raise QuoteError(f"{name} must be a positive integer")
    return value


def required_string(item, key):
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise QuoteError(f"missing {key}")
    if any(marker in value for marker in ('<', '>', '${', '{{', '}}')) or value.strip().lower() in ('todo', 'tbd', 'placeholder'):
        raise QuoteError(f"unresolved placeholder in {key}; discover codes with ecs_catalog.py (RDS: rds_catalog.py)")
    return value


def build_request(plan):
    if not isinstance(plan, dict):
        raise QuoteError("plan must be an object")
    region = required_string(plan, 'region')
    months = positive_int(plan.get('months'), 'months')
    quantity = positive_int(plan.get('quantity'), 'quantity')
    items = plan.get('components')
    if not isinstance(items, list) or not items:
        raise QuoteError('components are required')
    # Every quote is one candidate. Unselected components must be explicit.
    coverage = plan.get('coverage')
    roles = {'compute', 'system_disk', 'data_disk', 'public_network', 'image', 'disk_performance'}
    product_scope = plan.get('product', 'ECS')
    if product_scope not in ('ECS', *RDS_PRODUCTS):
        raise QuoteError('unsupported plan product')
    is_rds = product_scope in RDS_PRODUCTS
    if is_rds:
        roles = {'compute', 'storage', 'readonly', 'backup', 'proxy', 'storage_performance'}
    if not isinstance(coverage, dict) or set(coverage) != roles:
        raise QuoteError('coverage must explicitly declare all six component roles')
    if any(v not in ('included', 'not_required') for v in coverage.values()):
        raise QuoteError('unknown component coverage')
    if coverage['compute'] != 'included':
        raise QuoteError('compute is required')
    if is_rds and coverage['storage'] != 'included':
        raise QuoteError('RDS storage is required')
    configs, ids, present = [], set(), set()
    allowed = {'compute': 'ECS', 'system_disk': 'volume', 'data_disk': 'volume',
               'public_network': 'EIP'}
    if is_rds:
        allowed = {role: product_scope for role in ('compute', 'storage', 'readonly')}
    for item in items:
        if not isinstance(item, dict):
            raise QuoteError('component must be an object')
        ident = required_string(item, 'id')
        role = required_string(item, 'role')
        product = required_string(item, 'product')
        if ident in ids or allowed.get(role) != product:
            raise QuoteError('duplicate id or unsupported role/product')
        ids.add(ident)
        present.add(role)
        count = positive_int(item.get('count_per_instance', None if is_rds else 1), 'count_per_instance')
        charges = item.get('charge_items')
        if not isinstance(charges, list) or not charges:
            raise QuoteError('charge_items are required')
        output_charges, codes = [], set()
        for charge in charges:
            if not isinstance(charge, dict):
                raise QuoteError('charge item must be an object')
            code = required_string(charge, 'code')
            attr = required_string(charge, 'attr_value')
            if code in codes or money(attr) <= 0:
                raise QuoteError('duplicate charge code or nonpositive attr_value')
            if is_rds and not code.endswith('_' + region):
                raise QuoteError('RDS charge item does not match region')
            codes.add(code)
            entry = {'ChargeItemCode': code, 'AttrValue': attr}
            if 'zone_code' in charge:
                entry['ZoneCode'] = required_string(charge, 'zone_code')
            output_charges.append(entry)
        configs.append({'SerialNO': ident, 'Product': product,
                        'ConfigurationCode': required_string(item, 'configuration_code'),
                        'Period': 'monthly', 'Times': months, 'Quantity': quantity * count,
                        'Region': region, 'SignPay': False,
                        'CalChargeItemList': output_charges})
    if present != {k for k, v in coverage.items() if v == 'included'}:
        raise QuoteError('coverage does not match supplied components; unsupported extras need browser quote')
    return {'CalConfigList': [{'CalConfigurationList': configs}]}


def normalize_quote(plan, payload):
    request = build_request(plan)
    if not isinstance(payload, dict):
        raise QuoteError('response must be an object')
    metadata = payload.get('ResponseMetadata')
    if not isinstance(metadata, dict) or metadata.get('Error') or metadata.get('Action') != 'CalculateV2':
        raise QuoteError('missing/failed CalculateV2 metadata')
    result = payload.get('Result')
    if not isinstance(result, dict):
        raise QuoteError('missing Result')
    base = result.get('BaseResp')
    if not isinstance(base, dict) or type(base.get('StatusCode')) is not int or base['StatusCode'] != 0 or base.get('ErrorCode'):
        raise QuoteError('missing or failed business status')
    if base.get('HTTPStatusCode') not in (None, 0, 200):
        raise QuoteError('failed backend HTTP status')
    groups = result.get('CalResList')
    if not isinstance(groups, list) or len(groups) != 1 or not isinstance(groups[0], dict):
        raise QuoteError('exactly one candidate group is required')
    expected = request['CalConfigList'][0]['CalConfigurationList']
    actual = groups[0].get('CalConfigurationList')
    if not isinstance(actual, list) or len(actual) != len(expected):
        raise QuoteError('missing or extra components')
    by_id = {}
    for component in actual:
        if not isinstance(component, dict) or component.get('SerialNO') in by_id:
            raise QuoteError('invalid or duplicate response component')
        by_id[component.get('SerialNO')] = component
    components = []
    roles_by_id = {item['id']: item['role'] for item in plan['components']}
    for wanted in expected:
        got = by_id.get(wanted['SerialNO'])
        if not isinstance(got, dict) or any(got.get(k) != wanted[k] for k in ('Product', 'ConfigurationCode', 'Period', 'Times', 'Quantity')):
            raise QuoteError('response component does not match requested configuration/term/quantity')
        if type(got.get('Times')) is not int or type(got.get('Quantity')) is not int:
            raise QuoteError('invalid response quantity/term types')
        charges = got.get('CalChargeItemList')
        if not isinstance(charges, list) or len(charges) != len(wanted['CalChargeItemList']):
            raise QuoteError('missing charge items')
        def signature(entries):
            if not all(isinstance(c, dict) for c in entries):
                raise QuoteError('invalid charge item')
            return sorted((str(c.get('ChargeItemCode')), str(c.get('AttrValue'))) for c in entries)
        if signature(charges) != signature(wanted['CalChargeItemList']):
            raise QuoteError('charge items or capacity do not match request')
        for key in ('OriginalAmount', 'DiscountAmount'):
            money(got.get(key))
        components.append({'id': wanted['SerialNO'], 'role': roles_by_id[wanted['SerialNO']],
                           'product': got['Product'],
                           'original_amount': got['OriginalAmount'], 'discount_amount': got['DiscountAmount']})
    for total_key, group_key, component_key in (
        ('TotalOriginalAmount', 'OriginalAmount', 'original_amount'),
        ('TotalDiscountAmount', 'DiscountAmount', 'discount_amount'),
    ):
        total = money(result.get(total_key))
        if money(groups[0].get(group_key)) != total:
            raise QuoteError('group and response totals disagree')
        if sum((money(c[component_key]) for c in components), Decimal(0)) != total:
            raise QuoteError('component and response totals disagree')
    return {'status': 'ok', 'source': 'browser_calculator', 'quote_scope': 'declared_components',
            'region': plan['region'], 'months': plan['months'], 'quantity': plan['quantity'],
            'coverage': plan['coverage'], 'components': components,
            'total_original_amount': result['TotalOriginalAmount'],
            'total_discount_amount': result['TotalDiscountAmount'],
            'display_original_amount': display_amount(result['TotalOriginalAmount']),
            'display_discount_amount': display_amount(result['TotalDiscountAmount']),
            'notes': ['DiscountAmount is payable, not savings',
                      'totals already include quantity and term; never multiply again',
                      'browser session determines discounts; no stock guarantee',
                      '估算值，以实际使用出账为准']}


def query_live(plan, *, request=call_api, cache_path=None):
    """Query one anonymous order; account discounts are never inferred."""
    body = {'CalParams': {'CalModel': 'GetPrice', **build_request(plan)}}
    template_code = None
    if plan.get('product') in RDS_PRODUCTS:
        template_code, entries = load_catalog(
            plan['product'], request=request, cache_path=cache_path)
        for item, config in zip(plan['components'], body['CalParams']['CalConfigList'][0]['CalConfigurationList']):
            for charge in config['CalChargeItemList']:
                matching = [row for row in entries if
                    row.get('Product') == config['Product']
                    and row.get('ConfigurationCode') == config['ConfigurationCode']
                    and row.get('ChargeItemCode') == charge['ChargeItemCode']
                    and row.get('Region') == plan['region']
                    and row.get('BillingMethod') == 'monthly'
                    and row.get('BillingByUsage') is False
                    and row.get('Unit') == ('GiB' if item['role'] == 'storage' else '个')]
                if not matching:
                    raise QuoteError('RDS configuration/charge/role is absent from the monthly calculator template')
                attr = money(charge['AttrValue'])
                if item['role'] != 'storage' and attr != 1:
                    raise QuoteError('RDS node counts belong in count_per_instance, not AttrValue')
                for row in matching:
                    limits = row.get('ChargeItemRange')
                    if isinstance(limits, dict):
                        low, high, step = (money(str(limits[k])) for k in ('min', 'max', 'step'))
                        if step <= 0 or not low <= attr <= high or (attr - low) % step:
                            raise QuoteError('RDS capacity violates calculator range or step')
    payload = request('CalculateV2', body)
    output = normalize_quote(plan, payload)
    output.update(source='volcengine_anonymous_calculator',
                  price_basis='anonymous_quote', account_discount_verified=False)
    if template_code is not None:
        output.update(product=plan['product'], template_code=template_code)
    output['notes'] = [
        'anonymous quote does not include authenticated account discounts',
        'DiscountAmount is payable, not savings; it is not proof of account discounts',
        'totals already include quantity and term; never multiply again',
        'estimate only; no stock guarantee',
        '估算值，以实际使用出账为准',
    ]
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--cache-file', help='RDS task cache prefix; metadata uses .calculator suffix')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--response', help='JSON response captured by the same browser request')
    mode.add_argument('--live', action='store_true', help='query anonymous calculator directly; no browser/account discounts')
    args = parser.parse_args(argv)
    try:
        plan = json.loads(Path(args.plan).read_text(encoding='utf-8'))
        if args.live:
            output = query_live(plan, cache_path=args.cache_file)
        elif args.response:
            output = normalize_quote(plan, json.loads(Path(args.response).read_text(encoding='utf-8')))
        else:
            output = build_request(plan)
    except (OSError, ValueError, TypeError, PricingError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
