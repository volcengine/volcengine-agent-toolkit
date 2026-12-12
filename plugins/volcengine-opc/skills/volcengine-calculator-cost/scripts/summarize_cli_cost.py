#!/usr/bin/env python3
"""Validate a sourced cloud-cost ledger; never query prices or create resources."""
from __future__ import annotations

import argparse
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse


class LedgerError(ValueError):
    pass


CONTEXT_KEYS = ('currency', 'price_basis', 'discount_context', 'tax_basis', 'window_id')
KINDS = {'server_amount', 'calculator_display', 'linear_estimate', 'verified_zero', 'unknown', 'excluded'}
NUMERIC = re.compile(r'^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$')


def require(condition, message):
    if not condition:
        raise LedgerError(message)


def text(value, label):
    require(isinstance(value, str) and bool(value.strip()), f'{label}: non-empty string required')
    return value


def number(value, label):
    require(isinstance(value, str) and len(value) <= 120 and bool(NUMERIC.fullmatch(value)),
            f'{label}: nonnegative plain decimal string required')
    return Fraction(Decimal(value))


def amount_string(value):
    """Render a rational exactly, or reject a non-terminating decimal."""
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    require(denominator == 1, 'non-terminating decimal: obtain an official rate/amount instead of rounding')
    scale = max(twos, fives)
    numerator = value.numerator * (2 ** (scale - twos)) * (5 ** (scale - fives))
    if not scale:
        return str(numerator)
    digits = str(numerator).zfill(scale + 1)
    return (digits[:-scale] + '.' + digits[-scale:]).rstrip('0').rstrip('.')


def timestamp(value, label):
    text(value, label)
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise LedgerError(f'{label}: invalid ISO8601 timestamp') from exc
    require(result.tzinfo is not None and result.utcoffset() is not None, f'{label}: timezone required')
    return result


def official_url(value, label):
    text(value, label)
    parsed = urlparse(value)
    require(parsed.scheme == 'https' and parsed.hostname in
            {'www.volcengine.com', 'docs.volcengine.com', 'console.volcengine.com', 'api.volcengine.com'}
            and not parsed.username and not parsed.password,
            f'{label}: official HTTPS source URL required')
    return value


def unique_strings(values, label):
    require(isinstance(values, list) and len(values) > 0, f'{label}: non-empty list required')
    for value in values:
        text(value, label)
    require(len(values) == len(set(values)), f'{label}: duplicate keys')
    return set(values)


def validate_context(context):
    require(isinstance(context, dict), 'context: object required')
    for key in CONTEXT_KEYS:
        text(context.get(key), f'context.{key}')
    require(context['price_basis'] in {'public', 'account'}, 'invalid price_basis')
    require(context['tax_basis'] in {'inclusive', 'exclusive', 'unknown'}, 'invalid tax_basis')
    require(bool(re.fullmatch('[A-Z]{3}', context['currency'])), 'invalid currency')
    return unique_strings(context.get('regions'), 'context.regions')


def summarize(ledger):
    require(isinstance(ledger, dict), 'ledger: object required')
    require(type(ledger.get('schema_version')) is int and ledger['schema_version'] == 1, 'schema_version must be 1')
    text(ledger.get('scenario_id'), 'scenario_id')
    context = ledger.get('context')
    regions = validate_context(context)
    as_of = timestamp(ledger.get('as_of'), 'as_of')
    ttl = ledger.get('freshness_seconds', 900)
    require(type(ttl) is int and 1 <= ttl <= 3600, 'freshness_seconds must be 1..3600')
    require(type(ledger.get('coverage_reviewed')) is bool, 'coverage_reviewed must be boolean')
    required = unique_strings(ledger.get('required_coverage'), 'required_coverage')
    lines = ledger.get('lines')
    require(isinstance(lines, list), 'lines: array required')
    seen_ids, claimed = set(), set()
    unknown, excluded, normalized = [], [], []
    total = Fraction(0)
    cashflow = {key: Fraction(0) for key in ('upfront', 'usage', 'one_off')}
    estimate = display = False
    for line in lines:
        require(isinstance(line, dict), 'line: object required')
        for key in ('id', 'resource_id', 'product', 'role', 'region'):
            text(line.get(key), f'line.{key}')
        identifier = line['id']
        require(identifier not in seen_ids, f'{identifier}: duplicate line id')
        seen_ids.add(identifier)
        require(line['region'] in regions, f'{identifier}: unexpected region')
        require(line.get('payment_method') in {'subscription', 'pay_as_you_go', 'other'}, f'{identifier}: invalid payment_method')
        require(line.get('cashflow') in cashflow, f'{identifier}: invalid cashflow')
        kind = line.get('kind')
        require(kind in KINDS, f'{identifier}: invalid kind')
        covers = unique_strings(line.get('covers'), f'{identifier}.covers')
        require(covers <= required, f'{identifier}: covers contains an undeclared requirement')
        require(not covers & claimed, f'{identifier}: duplicate fee coverage {sorted(covers & claimed)}')
        claimed |= covers
        output = dict(line)
        if kind in {'unknown', 'excluded'}:
            text(line.get('reason'), f'{identifier}.reason')
            for key in ('amount', 'rate', 'usage', 'divisor'):
                require(line.get(key) is None, f'{identifier}: unknown/excluded must not contain {key}')
            output['computed_amount'] = None
            if kind == 'unknown':
                unknown.append({'id': identifier, 'covers': sorted(covers), 'reason': line['reason']})
            else:
                require(line.get('confirmed') is True, f'{identifier}: exclusion must be confirmed')
                excluded.append({'id': identifier, 'covers': sorted(covers), 'reason': line['reason']})
            normalized.append(output)
            continue
        line_context = line.get('context')
        require(isinstance(line_context, dict) and all(line_context.get(k) == context[k] for k in CONTEXT_KEYS),
                f'{identifier}: currency/discount/tax/window context mismatch')
        sources = line.get('source_urls')
        require(isinstance(sources, list) and bool(sources), f'{identifier}: source_urls required')
        for source in sources:
            official_url(source, f'{identifier}.source_url')
        retrieved = timestamp(line.get('retrieved_at'), f'{identifier}.retrieved_at')
        age = (as_of - retrieved).total_seconds()
        require(0 <= age <= ttl, f'{identifier}: stale or future price evidence')
        text(line.get('evidence_ref'), f'{identifier}.evidence_ref')
        require(isinstance(line.get('config'), dict) and bool(line['config']), f'{identifier}: confirmed config required')
        expected_account = context['price_basis'] == 'account'
        require(line.get('account_discount_verified') is expected_account,
                f'{identifier}: account/public price verification mismatch')
        if kind in {'server_amount', 'calculator_display'}:
            value = number(line.get('amount'), f'{identifier}.amount')
            text(line.get('amount_field'), f'{identifier}.amount_field')
            # Original amount and its trailing precision remain untouched in output.
            multiplier = number(line.get('budget_multiplier', '1'), f'{identifier}.budget_multiplier')
            require(multiplier > 0 and (multiplier == 1 or (line['product'] == 'RDS'
                    and line['payment_method'] == 'pay_as_you_go')),
                    f'{identifier}: only verified hourly RDS rates use a budget multiplier')
            value *= multiplier
            output['computed_amount'] = line['amount'] if multiplier == 1 else amount_string(value)
            display |= kind == 'calculator_display'
        elif kind == 'verified_zero':
            text(line.get('reason'), f'{identifier}.reason')
            require(line.get('amount') in (None, '0'), f'{identifier}: verified_zero has nonzero amount')
            value = Fraction(0)
            output['computed_amount'] = '0'
        else:
            rate = number(line.get('rate'), f'{identifier}.rate')
            usage = number(line.get('usage'), f'{identifier}.usage')
            divisor = number(line.get('divisor'), f'{identifier}.divisor')
            require(divisor > 0, f'{identifier}: divisor must be positive')
            text(line.get('rate_unit'), f'{identifier}.rate_unit')
            require(line.get('rate_unit') == line.get('usage_unit'), f'{identifier}: unit mismatch')
            official_url(line.get('rule_url'), f'{identifier}.rule_url')
            require(line['rule_url'] in sources, f'{identifier}: rule_url must appear in source_urls')
            assumptions = line.get('assumptions')
            require(isinstance(assumptions, list) and bool(assumptions), f'{identifier}: explicit assumptions required')
            for assumption in assumptions:
                text(assumption, f'{identifier}.assumptions')
            value = rate * usage / divisor
            output['computed_amount'] = amount_string(value)
            estimate = True
        total += value
        cashflow[line['cashflow']] += value
        normalized.append(output)
    missing = sorted(required - claimed)
    complete = not unknown and not missing and ledger['coverage_reviewed']
    classification = ('complete_budget' if estimate else 'complete_reference' if display else 'complete_quote') if complete else 'incomplete'
    return {
        'status': 'ok' if complete else 'incomplete',
        'scenario_id': ledger['scenario_id'], 'context': context, 'as_of': ledger['as_of'],
        'result_class': classification,
        'known_subtotal': amount_string(total),
        'full_total': amount_string(total) if complete else None,
        'cashflow_subtotals': {key: amount_string(value) for key, value in cashflow.items()},
        'unknown_items': unknown, 'missing_coverage': missing, 'excluded_items': excluded,
        'coverage_reviewed': ledger['coverage_reviewed'], 'coverage_complete': complete,
        'budget_comparable': complete and context['tax_basis'] != 'unknown',
        'lines': normalized,
        'notes': ['合计是跨产品账本汇总，不是官方套餐报价。',
                  '含假设用量或页面展示价时，不构成未经舍入的精确整单询价。',
                  '所列基础云资源价格仅供参考，不包含其他服务费用，不构成正式报价，实际费用以平台下单及结算结果为准。']
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True)
    parser.add_argument('--output')
    args = parser.parse_args(argv)
    try:
        with Path(args.input).open(encoding='utf-8') as stream:
            ledger = json.load(stream)
        result = summarize(ledger)
        code = 0 if result['status'] == 'ok' else 2
    except (LedgerError, OSError, json.JSONDecodeError, UnicodeError, TypeError, KeyError, OverflowError) as exc:
        result = {'status': 'error', 'error': str(exc)}
        code = 1
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        try:
            destination = Path(args.output)
            require(destination.resolve() != Path(args.input).resolve(), 'output must not overwrite input')
            require(not destination.exists(), 'output exists; use a new run-scoped output path')
            with destination.open('x', encoding='utf-8') as stream:
                stream.write(rendered + '\n')
        except (LedgerError, OSError) as exc:
            print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False))
            return 1
    print(rendered)
    return code


if __name__ == '__main__':
    sys.exit(main())
