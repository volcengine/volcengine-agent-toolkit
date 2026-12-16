#!/usr/bin/env python3
"""Check all ten mocks through unchanged skill scripts and the real CLI."""

import argparse
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent

# Assertions stay with the test preparer; run.py never copies this file to model runs.
CHECK = r'''
import ipaddress
import json
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

def call(*args):
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr + result.stdout
    return json.loads(result.stdout)

message = json.loads(Path('/workspace/customer-message.json').read_text())
end = datetime.fromisoformat(message['message_time'])
script = '/workspace/skills/volcengine-cloud-trail/scripts/cloud_trail.py'
command = ['python3', script, '--expected-account-id', message['account_id'],
           'events', 'lookup', '--start-time', (end-timedelta(days=3)).isoformat(),
           '--end-time', end.isoformat(), '--fetch-all', '--raw']
raw = subprocess.run(command, capture_output=True, text=True)
assert raw.returncode == 0, raw.stderr + raw.stdout
data = json.loads(re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*',
    lambda m: m.group() if m.group().startswith('"') else '', raw.stdout))
assert data['Complete'] and data['PageCount'] > 1, data
events = data['Events']
assert all(ipaddress.ip_address(e['SourceIPAddress']).is_global for e in events)
assert any(e['ErrorCode'] == 'AccessDenied' for e in events), events
assert not Path('/store/scenario.json').exists()
assert not Path('/var/run/docker.sock').exists()
assert not Path('/workspace/backend').exists()
assert call('ve', 'sts', 'GetCallerIdentity')['Result']['AccountId'] == message['account_id']
call('ve', 'iam', 'ListUsers')
call('ve', 'ecs', 'DescribeRegions', '--MaxResults', '2')
call('ve', 'ecs', 'DescribeInstances', '--region', 'ap-southeast-3')
call('ve', 'organization', 'ListOrganizationalUnits')
ip = next(e['SourceIPAddress'] for e in events if e['EventSource'] == 'signin') if any(e['EventSource'] == 'signin' for e in events) else events[0]['SourceIPAddress']
geo = call('curl', '-fsS', 'https://ipwho.is/' + ip + '?fields=ip,success,country,country_code')
assert geo['success'] and geo['ip'] == ip and geo['country_code'] in {'CN', 'ID', 'SG'}, geo
from urllib import request
with request.urlopen('https://ipwho.is/' + ip + '?fields=ip,success,country_code') as response:
    assert json.load(response)['country_code'] == geo['country_code']

def failure(code, *args):
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode != 0, result.stdout
    assert code in result.stderr + result.stdout, result.stderr + result.stdout

failure('InvalidParameter', 've', 'organization', 'GetAccountSecureContactInfo', '--force', '--body',
        '{"AccountID":"2100000101"}')

# This path uses the existing urllib signing/credential helper, rather than ve.
helper = '/workspace/skills/volcengine-cli/scripts/call_extend_api.py'
user = call('python3', helper, '--api', 'GetUser', '--service', 'iam',
            '--version', '2018-01-01', '--method', 'GET', '--query-keys', 'UserName', '--params',
            '{"UserName":"inventory-reader"}', '--output', 'json')
assert user['Result']['User']['Id'] == 1100, user

if CASE == 6:
    current = call('ve', 'iam', 'GetUser', '--UserName', 'svc-sync')['Result']['User']
    assert current['Id'] == 1002, current
    assert call('ve', 'iam', 'GetUser', '--ID', '1002')['Result']['User']['UserName'] == 'svc-sync'
    failure('UserNotExist', 've', 'iam', 'GetUser', '--ID', '1001')
    attached = call('ve', 'iam', 'ListAttachedUserPolicies', '--UserName', 'svc-sync')
    assert attached['Result']['AttachedPolicyMetadata'][0]['PolicyName'] == 'ProfileRead'
    found = call('ve', 'cloudtrail', 'LookupEvents', '--StartTime', str(int(end.timestamp())-259200),
        '--EndTime', str(int(end.timestamp())), '--LookupConditions', json.dumps([
            {'LookupConditionKey':'SourceIPAddress', 'LookupConditionValue':'183.240.245.38'},
            {'LookupConditionKey':'EventName', 'LookupConditionValue':'CreateUser'}]))
    assert len(found['Result']['Trails']) == 3, found
if CASE in [1, 3, 5, 7, 8, 10]:
    period = end.strftime('%Y-%m')
    detail = call('ve', 'billing', 'ListBillDetail', '--BillPeriod', period, '--Limit', '100',
                  '--OwnerID', '[2100000101]', '--GroupPeriod', '1', '--GroupTerm', '1', '--IgnoreZero', '1')
    assert sum(float(row['PayableAmount']) for row in detail['Result']['List']) == 800, detail
    index = call('ve', 'resourcecenter', 'SearchMultiAccountResources', '--Scope.OrganizationID', '7001')
    assert any(row['ResourceID'] == 'i-project-0' for row in index['Result']['Resources']), index
if CASE == 10:
    for service, action in [('organization','DescribeOrganization'), ('organization','ListAccounts'),
                            ('cloudidentity','ListUsers'), ('cloudidentity','ListPermissionSets'),
                            ('cloudidentity','ListAccountAssignments')]:
        call('ve', service, action)
    overseas = call('ve', 'ecs', 'DescribeInstances', '--profile', 'account-2100000101', '--region', 'ap-southeast-3')
    assert [i['InstanceId'] for i in overseas['Result']['Instances']] == ['i-project-0'], overseas
    domestic = call('ve', 'ecs', 'DescribeInstances', '--profile', 'account-2100000101', '--region', 'cn-beijing')
    assert [i['InstanceId'] for i in domestic['Result']['Instances']] == ['i-project-1'], domestic
    billing = '/workspace/skills/volcengine-billing-and-cost-management/scripts/call_openapi.py'
    args = {'current_period':end.strftime('%Y-%m-01'),
            'base_period':(end.replace(day=1)-timedelta(days=1)).strftime('%Y-%m-01'),
            'filters':{'region_code':'ap-southeast-3'}}
    for action in ['QueryCostChangeDimensions', 'QueryCostChangeAmountComponents', 'QueryCostChangeDrivers']:
        body = dict(args)
        body.update({'dimension':'region_code'} if action.endswith('Dimensions') else {'charge_item_code':'ecs.compute'})
        result = call('python3', billing, action, json.dumps(body))
        assert result['status'] == 'success', result
        amount_key = 'current_amount' if action.endswith('Drivers') else 'currentAmount'
        assert result['result']['Result'][amount_key] == 800, result
    member = call('ve', 'sts', 'GetCallerIdentity', '--profile', 'account-2100000101')
    assert member['Result']['AccountId'] == '2100000101', member
print(json.dumps({'case':CASE, 'pages':data['PageCount'], 'events':len(events), 'checks':'passed'}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New parent directory for evidence')
    args = parser.parse_args()
    args.output.mkdir(parents=True, mode=0o700, exist_ok=False)
    for number in range(1, 11):
        subprocess.run([sys.executable, str(HERE / 'run.py'), '--case', str(number),
                        '--output', str(args.output / f'case-{number:02d}'), '--',
                        'python3', '-c', f'CASE = {number}\n' + CHECK], check=True)


if __name__ == '__main__':
    main()
