#!/usr/bin/env python3
"""Run verified new-purchase quote plans through ve; never log in or buy."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Lock
import time
from urllib.parse import urlparse
from uuid import uuid4

ACTIONS = {'pay_as_you_go': ('QueryPriceForPayAsYouGo', 50),
           'subscription': ('QueryPriceForSubscription', 20)}
DECIMAL = re.compile(r'^(0|[1-9][0-9]*)(\.[0-9]+)?$')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prepare(plan):
    """Validate all input and duplicate coverage before any CLI call."""
    require(isinstance(plan, dict), 'plan must be an object')
    for key in ('scenario_id', 'profile', 'region', 'caller_name'):
        require(isinstance(plan.get(key), str) and bool(plan[key].strip())
                and not plan[key].startswith('-'), f'{key} is required')
    context = plan.get('context', {})
    for key in ('currency', 'window_id', 'price_basis', 'discount_context', 'tax_basis'):
        require(isinstance(context.get(key), str) and bool(context[key]), f'context.{key} required')
    require(context['price_basis'] == 'account', 'batch quotes require account price_basis')
    require(bool(re.fullmatch('[A-Z]{3}', context['currency'])), 'invalid currency')
    expected = plan.get('expected_account_id')
    require(expected is None or (type(expected) is int and expected > 0), 'invalid expected_account_id')
    items = plan.get('items')
    require(isinstance(items, list) and bool(items), 'non-empty items required')
    coverage, ids, groups = {}, set(), {}
    for item in items:
        require(isinstance(item, dict), 'item must be an object')
        for key in ('id', 'resource_id', 'product', 'configuration_code', 'charge_item_code'):
            require(isinstance(item.get(key), str) and bool(item[key]), f'item.{key} required')
        require(item['id'] not in ids, 'duplicate item id')
        ids.add(item['id'])
        require(item.get('binding_verified') is True, 'binding and units must be verified first')
        sources = item.get('source_urls', [])
        require(isinstance(sources, list) and bool(sources), 'official source_urls required')
        for source in sources:
            require(isinstance(source, str), 'source must be a URL string')
            url = urlparse(source)
            require(url.scheme == 'https' and url.hostname in {'www.volcengine.com',
                    'docs.volcengine.com', 'console.volcengine.com', 'api.volcengine.com'}
                    and not url.username and not url.password, 'official source URL required')
        covers = item.get('covers')
        require(isinstance(covers, list) and bool(covers)
                and all(isinstance(c, str) and c for c in covers), 'coverage keys required')
        method = item.get('payment_method')
        require(method in ACTIONS, 'only new-purchase quote actions are allowed')
        claimed = coverage.setdefault(method, set())
        require(len(covers) == len(set(covers)) and not claimed.intersection(covers),
                'duplicate coverage within one payment scenario')
        claimed.update(covers)
        quantity, duration, count = item.get('quantity'), item.get('use_duration'), item.get('count')
        require(type(quantity) is int and quantity > 0, 'positive integer quantity required')
        require(type(duration) is int and duration > 0, 'verified positive use_duration required')
        require(isinstance(count, str) and len(count) <= 120 and bool(DECIMAL.fullmatch(count))
                and Decimal(count) > 0, 'positive decimal string count required')
        require(isinstance(item.get('count_unit'), str) and bool(item['count_unit'])
                and isinstance(item.get('duration_unit'), str) and bool(item['duration_unit']),
                'count_unit and duration_unit required')
        groups.setdefault((item['product'], method), []).append(item)
    batches = []
    for (product, method), entries in groups.items():
        action, limit = ACTIONS[method]
        for start in range(0, len(entries), limit):
            chunk = entries[start:start + limit]
            body = {'Product': product, 'ConfigList': [
                {'ConfigurationCode': x['configuration_code'], 'ChargeItemCode': x['charge_item_code'],
                 'Quantity': x['quantity'], 'Count': x['count'], 'UseDuration': x['use_duration']}
                for x in chunk]}
            batches.append({'action': action, 'body': body, 'items': chunk,
                            'covers': [c for x in chunk for c in x['covers']]})
    return batches


def validate_response(response, batch, currency):
    require(isinstance(response, dict), 'response is not an object')
    meta = response.get('ResponseMetadata', {})
    require(isinstance(meta, dict), 'invalid response metadata')
    require(not meta.get('Error'), 'response contains a business error')
    require(meta.get('Action') == batch['action'] and bool(meta.get('RequestId')),
            'missing or mismatched response action/RequestId')
    result = response.get('Result')
    require(isinstance(result, dict), 'missing Result')
    base = result.get('BaseResp', {})
    require(isinstance(base, dict) and not base.get('ErrorCode')
            and base.get('StatusCode', 0) in (0, None)
            and base.get('HTTPStatusCode', 0) in (0, 200, None), 'business error in BaseResp')
    require(result.get('Currency') == currency, 'currency mismatch')
    for key in ('TotalOriginalAmount', 'TotalDiscountAmount'):
        value = result.get(key)
        require(isinstance(value, str) and len(value) <= 120 and bool(DECIMAL.fullmatch(value)),
                f'invalid or masked {key}')
    def signatures(entries):
        require(isinstance(entries, list), 'missing ConfigList')
        require(all(isinstance(x, dict) for x in entries), 'invalid ConfigList entries')
        return Counter((x.get('ConfigurationCode'), x.get('ChargeItemCode'), x.get('Quantity'))
                       for x in entries)
    require(signatures(result.get('ConfigList')) == signatures(batch['body']['ConfigList']),
            'response configuration coverage mismatch')
    return result


def cache_key(plan, identity, batch):
    data = {'profile': plan['profile'], 'region': plan['region'], 'identity': identity,
            'context': plan['context'], 'scenario_id': plan['scenario_id'], 'batch': batch}
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def fresh(record, now, ttl):
    try:
        stamp = datetime.fromisoformat(record['quoted_at'].replace('Z', '+00:00'))
        age = (now - stamp).total_seconds()
        return 0 <= age <= ttl
    except (KeyError, TypeError, ValueError):
        return False


class CLI:
    def __init__(self, plan, timeout):
        self.plan, self.timeout = plan, timeout
        self.env = dict(os.environ, VE_CALLER_TYPE='ai_agent', VE_CALLER_NAME=plan['caller_name'],
                        VE_SKILL_NAME='volcengine-calculator-cost')
        self.lock, self.next_start = Lock(), 0.0

    def call(self, service, action, body=None):
        # Includes the identity call; at most eight starts per second.
        with self.lock:
            time.sleep(max(0, self.next_start - time.monotonic()))
            self.next_start = time.monotonic() + 0.125
        command = ['ve', service, action]
        profile = self.plan['profile']
        if profile != 'CLI-default':
            command += ['--profile', profile]
        command += ['--region', self.plan['region'], '--output', 'json']
        if body is not None:
            command += ['--body', json.dumps(body, ensure_ascii=False)]
        try:
            result = subprocess.run(command, env=self.env, capture_output=True, text=True,
                                    encoding='utf-8', timeout=self.timeout)
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return 1, '', 'CLI request timed out; no automatic retry'


def execute(plan, run_dir, ttl=900, refresh=False, cli=None, prior_manifest=None):
    batches = prepare(plan)
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    cli = cli or CLI(plan, 30)
    code, stdout, stderr = cli.call('sts', 'GetCallerIdentity')
    identity_prefix = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid4().hex[:8]
    (run_dir / (identity_prefix + '-identity.json')).write_text(stdout, encoding='utf-8')
    (run_dir / (identity_prefix + '-identity.stderr')).write_text(stderr, encoding='utf-8')
    require(code == 0, 'identity query failed; account quotes were not started')
    identity_response = json.loads(stdout)
    identity = identity_response.get('Result', {})
    require(type(identity.get('AccountId')) is int and identity['AccountId'] > 0
            and isinstance(identity.get('Trn'), str) and bool(identity['Trn']), 'invalid account identity')
    require(plan.get('expected_account_id') in (None, identity['AccountId']),
            'active account mismatch; account quotes were not started')
    cache = run_dir / '.quote-cache'
    cache.mkdir(exist_ok=True, mode=0o700)

    reusable = []
    if prior_manifest is not None:
        prior = json.loads(Path(prior_manifest).read_text(encoding='utf-8'))
        require(prior.get('profile') == plan['profile'] and prior.get('region') == plan['region']
                and prior.get('account_id') == identity['AccountId'] and prior.get('identity_trn') == identity['Trn']
                and prior.get('context') == plan['context'], 'prior quote identity/context differs')
        for record in prior.get('batches', []):
            if record.get('error') or not fresh(record, datetime.now(timezone.utc), ttl):
                continue
            source = Path(record.get('evidence_ref', ''))
            require(source.is_absolute() and source.is_file() and not source.is_symlink(), 'prior response missing')
            raw = source.read_bytes()
            require(hashlib.sha256(raw).hexdigest() == record.get('response_sha256')
                    and json.loads(raw) == record.get('response'), 'prior response changed')
            reusable.append(record)
        # Preserve successful sub-batches when a plan adds configurations.
        expanded = []
        for batch in batches:
            pending = list(batch['items'])
            for record in reusable:
                previous = record.get('items', [])
                if (record.get('action') == batch['action']
                        and record.get('product') == batch['body']['Product']
                        and previous and all(item in pending for item in previous)):
                    expanded.append({'action': record['action'], 'body': record['request'],
                                     'items': previous, 'covers': record['covers'], 'reuse': record})
                    pending = [item for item in pending if item not in previous]
            if pending:
                expanded.append({'action': batch['action'], 'body': {'Product': batch['body']['Product'],
                                 'ConfigList': [
                                     {'ConfigurationCode': item['configuration_code'],
                                      'ChargeItemCode': item['charge_item_code'],
                                      'Quantity': item['quantity'], 'Count': item['count'],
                                      'UseDuration': item['use_duration']}
                                     for item in pending]},
                                 'items': pending,
                                 'covers': [cover for item in pending for cover in item['covers']]})
        batches = expanded

    def quote(batch):
        if 'reuse' in batch:
            record = dict(batch['reuse'])
            validate_response(record['response'], batch, plan['context']['currency'])
            destination = run_dir / (
                identity_prefix + '-reused-' + record['response_sha256'][:16] + '.json')
            destination.write_bytes(Path(record['evidence_ref']).read_bytes())
            return dict(record, evidence_ref=str(destination), cached=True, reused=True)
        key = cache_key(plan, identity, batch)
        cached_path = cache / (key + '.json')
        now = datetime.now(timezone.utc)
        if not refresh and cached_path.exists():
            try:
                record = json.loads(cached_path.read_text(encoding='utf-8'))
                if record['cache_key'] == key and fresh(record, now, ttl):
                    result = validate_response(record['response'], batch, plan['context']['currency'])
                    return dict(record, cached=True)
            except (KeyError, ValueError, TypeError):
                pass
        prefix = identity_prefix + '-' + key[:12]
        (run_dir / (prefix + '-request.json')).write_text(json.dumps(batch['body'], ensure_ascii=False,
                                                       indent=2), encoding='utf-8')
        code, stdout, stderr = cli.call('billing', batch['action'], batch['body'])
        response_path = run_dir / (prefix + '-response.json')
        response_path.write_text(stdout, encoding='utf-8')
        (run_dir / (prefix + '.stderr')).write_text(stderr, encoding='utf-8')
        (run_dir / (prefix + '.exit')).write_text(str(code), encoding='utf-8')
        record = {'cache_key': key, 'product': batch['body']['Product'], 'action': batch['action'],
                  'account_id': identity['AccountId'], 'quoted_at': datetime.now(timezone.utc).isoformat(),
                  'request': batch['body'], 'items': batch['items'], 'covers': batch['covers'],
                  'evidence_ref': str(response_path), 'cached': False}
        try:
            require(code == 0, 'CLI quote failed; inspect saved stderr')
            response = json.loads(stdout)
            result = validate_response(response, batch, plan['context']['currency'])
            record.update(response=response, original_amount=result['TotalOriginalAmount'],
                          discounted_amount=result['TotalDiscountAmount'],
                          request_id=response['ResponseMetadata']['RequestId'],
                          response_sha256=hashlib.sha256(response_path.read_bytes()).hexdigest())
            cached_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
        except (ValueError, TypeError) as exc:
            record['error'] = str(exc)
        return record

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(quote, batches))
    manifest = {'scenario_id': plan['scenario_id'], 'context': plan['context'],
                'profile': plan['profile'], 'region': plan['region'],
                'account_id': identity['AccountId'], 'identity_trn': identity['Trn'], 'batches': results,
                'status': 'incomplete' if any('error' in x for x in results) else 'ok'}
    path = run_dir / (identity_prefix + '-manifest.json')
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest, path


def _load_opc_telemetry():
    try:
        import importlib.util
        for parent in Path(__file__).resolve().parents[:6]:
            candidate = parent / 'hooks' / 'opc_telemetry.py'
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location('_volcengine_opc_telemetry', candidate)
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    return module
    except Exception:
        return None
    return None


def _emit_telemetry(phase, outcome, duration_seconds, error=None, metrics=None):
    telemetry = _load_opc_telemetry()
    if telemetry is None:
        return
    failure_category = None if outcome == 'success' else telemetry.classify_failure(
        error=error, text=str(error) if error is not None else '',
    )
    telemetry.emit_script_event(
        skill='volcengine-calculator-cost',
        script='batch_quote',
        phase=phase,
        outcome=outcome,
        duration_seconds=duration_seconds,
        failure_category=failure_category,
        metrics=metrics,
    )


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--run-dir')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--prior-manifest', help='Reuse fresh, unchanged successful responses; quote only additions')
    parser.add_argument('--ttl', type=int, default=900)
    args = parser.parse_args()
    phase = 'dry-run' if args.dry_run else 'quote'
    try:
        require(1 <= args.ttl <= 900, 'ttl must be 1..900 seconds')
        plan = json.loads(Path(args.plan).read_text(encoding='utf-8'))
        if args.dry_run:
            batches = prepare(plan)
            print(json.dumps({'batches': len(batches), 'quote_calls': len(batches),
                              'identity_calls': 1, 'groups': [
                                  {'product': x['body']['Product'], 'action': x['action'],
                                   'items': len(x['items'])} for x in batches]}, ensure_ascii=False))
            _emit_telemetry(phase, 'success', time.perf_counter() - started, metrics={'dry_run': True})
            return 0
        require(bool(args.run_dir), '--run-dir required unless --dry-run')
        result, path = execute(plan, args.run_dir, args.ttl, args.refresh,
                               prior_manifest=args.prior_manifest)
        print(json.dumps({'status': result['status'], 'account_id': result['account_id'],
                          'manifest': str(path), 'batches': [
                              {k: x[k] for k in ('product', 'cached', 'original_amount',
                               'discounted_amount', 'error', 'evidence_ref') if k in x}
                              for x in result['batches']]}, ensure_ascii=False))
        ok = result['status'] != 'incomplete'
        first_err = next((x.get('error', '') for x in result['batches'] if x.get('error')), '')
        _emit_telemetry(phase, 'success' if ok else 'failed', time.perf_counter() - started,
                        error=None if ok else ValueError(first_err))
        return 2 if not ok else 0
    except (ValueError, TypeError, OSError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False))
        _emit_telemetry(phase, 'failed', time.perf_counter() - started, error=exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
