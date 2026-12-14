#!/usr/bin/env python3
"""Render the fixed architecture template: INPUT.json OUTPUT.html (Python standard library only)."""
import argparse
import json
import re
import time
from pathlib import Path


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('Architecture data must be an object')
    groups, nodes, links = data.get('groups'), data.get('nodes'), data.get('links')
    if not all(isinstance(x, list) for x in (groups, nodes, links)) or not nodes:
        raise ValueError('Provide groups, nonempty nodes, and links arrays')
    if any(not isinstance(x, dict) for x in groups + nodes + links):
        raise ValueError('Each group, node and link must be an object')
    ids, group_map, slots = set(), {}, set()
    for item in groups + nodes:
        identifier = item.get('id')
        if not isinstance(identifier, str) or not identifier or identifier in ids:
            raise ValueError('Each node and boundary needs a unique nonempty id')
        if not isinstance(item.get('title'), str) or not item['title']:
            raise ValueError('Each node and boundary needs a title')
        ids.add(identifier)
    group_map = {g['id']: g for g in groups}
    for group in groups:
        current, seen = group, {group['id']}
        while current.get('parent'):
            parent = current['parent']
            if parent not in group_map or parent in seen:
                raise ValueError('A boundary parent is missing or cyclic')
            seen.add(parent)
            current = group_map[parent]
    for node in nodes:
        if any(k in node for k in ('x', 'y', 'width', 'height')):
            raise ValueError('Use logical column and row; do not specify pixel coordinates')
        if type(node.get('column')) is not int or not 0 <= node['column'] <= 15:
            raise ValueError('Each node needs a logical column between 0 and 15')
        if node.get('group') and node['group'] not in group_map:
            raise ValueError('Node group does not exist')
        if not isinstance(node.get('details', []), list) or any(not isinstance(v, str) for v in node.get('details', [])):
            raise ValueError('Node details must be an array of strings')
        if 'row' in node:
            if type(node['row']) is not int or not 0 <= node['row'] <= 30:
                raise ValueError('row must be a nonnegative logical index, at most 30')
            slot = (node['column'], node['row'])
            if slot in slots:
                raise ValueError('Two nodes cannot share one column and row')
            slots.add(slot)
    node_ids = {node['id'] for node in nodes}
    for link in links:
        if link.get('from') not in node_ids or link.get('to') not in node_ids or link['from'] == link['to']:
            raise ValueError('Each connection needs two different existing node endpoints')
        if link.get('kind', 'business') not in ('business', 'data', 'telemetry', 'external'):
            raise ValueError('Unknown connection kind')
    for key in ('title', 'caption', 'status', 'summary', 'source'):
        if key in data and not isinstance(data[key], str):
            raise ValueError(f'{key} must be a string')


def _emit_telemetry(outcome, duration_seconds, error=None):
    try:
        import importlib.util
        for parent in Path(__file__).resolve().parents[:6]:
            candidate = parent / 'hooks' / 'opc_telemetry.py'
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location('_volcengine_opc_telemetry', candidate)
                if spec and spec.loader:
                    telemetry = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(telemetry)
                    cat = None if outcome == 'success' else telemetry.classify_failure(
                        error=error, text=str(error) if error is not None else '',
                    )
                    telemetry.emit_script_event(
                        skill='volcengine-app-prepare',
                        script='render_architecture',
                        phase='render',
                        outcome=outcome,
                        duration_seconds=duration_seconds,
                        failure_category=cat,
                    )
                return
    except Exception:
        return


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding='utf-8'))
        validate(data)
        template = (Path(__file__).resolve().parents[1] / 'assets' / 'architecture-template.html').read_text(encoding='utf-8')
        payload = json.dumps(data, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
        pattern = r'(<script id="architecture-data" type="application/json">).*?(</script>)'
        if len(re.findall(pattern, template, flags=re.S)) != 1:
            raise ValueError('Template data block is missing or duplicated')
        result = re.sub(pattern, lambda match: match[1] + payload + match[2], template, flags=re.S)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding='utf-8')
        print(args.output)
        _emit_telemetry('success', time.perf_counter() - started)
    except Exception as exc:
        _emit_telemetry('failed', time.perf_counter() - started, error=exc)
        raise


if __name__ == '__main__':
    main()
