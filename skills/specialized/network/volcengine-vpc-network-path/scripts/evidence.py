# Copyright (c) 2026 Volcengine
# SPDX-License-Identifier: MIT
# See LICENSE in the Skill root for the full license text.
"""Offline evidence references and structured answer checks. No cloud access."""
import hashlib
import json
from datetime import datetime


def pointer(value, path):
    if not isinstance(path, str) or (path and not path.startswith('/')):
        raise ValueError('Expected JSON pointer')
    for part in path.split('/')[1:] if path else []:
        part = part.replace('~1', '/').replace('~0', '~')
        if isinstance(value, list):
            if not part.isdigit():
                raise ValueError('Invalid array pointer')
            value = value[int(part)]
        elif isinstance(value, dict):
            value = value[part]
        else:
            raise ValueError('Pointer does not address a container')
    return value


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp required')
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('Timestamp requires timezone')
    return stamp


class Evidence:
    def __init__(self, bundle, context, window):
        if not isinstance(bundle, dict) or not isinstance(context, dict):
            raise ValueError('Evidence bundle and context required')
        if not context.get('account') or not context.get('region'):
            raise ValueError('Account and region context required')
        self.bundle, self.context = bundle, context
        self.start, self.end = timestamp(window['start']), timestamp(window['end'])
        if self.start > self.end:
            raise ValueError('Reversed target window')
        self.used = {}

    def read(self, ref):
        if not isinstance(ref, dict):
            raise ValueError('Evidence reference must be an object')
        source = self.bundle[ref['source']]
        if not isinstance(source, dict):
            raise ValueError('Capture must be an object')
        if source.get('context') != self.context:
            raise ValueError('Evidence account/region context mismatch')
        # A current capture cannot be relabelled by changing gate.observed_at.
        # Historical data must carry its independently saved effective interval.
        if source.get('kind') == 'historical_configuration':
            start = timestamp(pointer(source['response'], source['valid_from_pointer']))
            end = timestamp(pointer(source['response'], source['valid_to_pointer']))
            if not start <= self.start <= self.end <= end:
                raise ValueError('Historical configuration does not cover target window')
        elif source.get('kind') == 'current_configuration':
            if not self.start <= timestamp(source['observed_at']) <= self.end:
                raise ValueError('Current observation is outside target window')
        else:
            raise ValueError('Unsupported evidence kind for configuration proof')
        raw = source['response']
        metadata = raw.get('ResponseMetadata', {}) if isinstance(raw, dict) else {}
        if not isinstance(metadata, dict) or not metadata.get('RequestId') or metadata.get('Error') or not source.get('request'):
            raise ValueError('Successful response and original request required')
        request = source['request']
        if not isinstance(request, dict) or request.get('Region') != self.context['region']:
            raise ValueError('Original request region mismatch or missing')
        if metadata.get('Region', self.context['region']) != self.context['region']:
            raise ValueError('Response region mismatch')
        if metadata.get('Action', request.get('Action')) != request.get('Action'):
            raise ValueError('Request/response action mismatch')
        if 'AccountId' in request and str(request['AccountId']) != str(self.context['account']):
            raise ValueError('Original request account mismatch')
        digest = hashlib.sha256(json.dumps(source, sort_keys=True, ensure_ascii=False,
                                          separators=(',', ':')).encode()).hexdigest()
        value = pointer(raw, ref['pointer'])
        paths = self.used.get(ref['source'], {}).get('pointers', [])
        self.used[ref['source']] = {'sha256': digest, 'request_id': metadata['RequestId'],
                                    'action': request.get('Action'),
                                    'pointers': sorted(set(paths + [ref['pointer']])),
                                    'observed_at': source.get('observed_at')}
        return value


def exact_value(expected, actual):
    """JSON structural equality without Python's True == 1 coercion at any depth."""
    if type(expected) is not type(actual):
        return False
    if isinstance(expected, dict):
        return expected.keys() == actual.keys() and all(exact_value(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        return len(expected) == len(actual) and all(exact_value(a, b) for a, b in zip(expected, actual))
    return expected == actual


def verify_claims(result, claims):
    """Check declared structured claims, not arbitrary prose or product semantics."""
    if not isinstance(claims, list):
        raise ValueError('answer_claims must be a list')
    errors = []
    for i, claim in enumerate(claims):
        try:
            expected = pointer(result, claim['field'])
            actual = claim['value']
            # bool is not a numeric count; preserve exact structured values.
            matches = exact_value(expected, actual)
            if not matches:
                errors.append({'index': i, 'field': claim['field'], 'expected': expected})
        except (KeyError, TypeError, ValueError, IndexError):
            errors.append({'index': i, 'reason': 'Unknown or invalid answer field'})
    return {'status': 'consistent' if claims and not errors else ('mismatch' if errors else 'not_checked'),
            'checked': len(claims), 'errors': errors,
            'boundary': 'Declared fields only; unlisted prose is not verified'}


def delivery_evidence(data, bundle):
    """Extract final-answer facts; no prose parsing or scope/product inference."""
    import ipaddress
    evidence = Evidence(bundle, data['context'], data['window'])
    facts = []
    for item in data['items']:
        row = {'status': 'unknown'}
        try:
            kind = item['kind']
            if kind == 'field':
                row['value'] = evidence.read(item['ref'])
                if row['value'] is None:
                    raise ValueError('Null is not a verified resource fact')
            elif kind == 'sum':
                # Every page must report the same total. Reject duplicates rather
                # than silently double-counting or concealing overlapping pages.
                seen, total, values = set(), None, []
                for page in item['pages']:
                    objects = evidence.read(page['items_ref'])
                    page_total = evidence.read(page['total_ref'])
                    if not isinstance(objects, list) or type(page_total) is not int or page_total < 0:
                        raise ValueError('List and nonnegative total required')
                    if total is not None and total != page_total:
                        raise ValueError('Inconsistent pagination totals')
                    total = page_total
                    for obj in objects:
                        ident = pointer(obj, item['id_pointer'])
                        if not isinstance(ident, str) or not ident or ident in seen:
                            raise ValueError('Missing or duplicate object ID')
                        value = pointer(obj, item['value_pointer'])
                        if type(value) is not int or value < 0:
                            raise ValueError('Counter must be a nonnegative integer')
                        seen.add(ident)
                        values.append({'id': ident, 'value': value})
                if total is None or len(seen) != total:
                    raise ValueError('Incomplete inventory; cannot report total')
                row.update(value=sum(x['value'] for x in values), object_count=len(seen), terms=values)
            elif kind == 'ipv4_change':
                before, after = evidence.read(item['before_ref']), evidence.read(item['after_ref'])
                # Preserve host bits in interface addresses; do not normalize away a change.
                if not isinstance(before, str) or not isinstance(after, str):
                    raise ValueError('IPv4 address strings required')
                a, b = ipaddress.IPv4Interface(before), ipaddress.IPv4Interface(after)
                row.update(before=before, after=after,
                           changed_octets=[{'position': i + 1, 'before': x, 'after': y}
                                           for i, (x, y) in enumerate(zip(a.ip.packed, b.ip.packed)) if x != y],
                           prefix_before=a.network.prefixlen, prefix_after=b.network.prefixlen,
                           prefix_changed=a.network.prefixlen != b.network.prefixlen)
            else:
                raise ValueError('Unsupported delivery fact kind')
            row['status'] = 'verified'
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            row = {'status': 'unknown', 'reason': str(exc)}
        facts.append(row)
    result = {'items': facts, 'evidence': evidence.used,
              'boundary': 'Saved fields and arithmetic only; caller must verify scope, counter semantics and prose coverage'}
    result['answer_check'] = verify_claims(result, data.get('answer_claims', []))
    return result
