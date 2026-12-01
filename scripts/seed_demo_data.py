#!/usr/bin/env python3
"""Offline dry-run by default. Explicit, non-overwriting initial dev seed only."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.generate_demo_data import export

PROFILE = 'novamind'
REGION = 'us-east-1'
STACK = 'novamind-retail-dev'
TABLE = STACK + '-data'
SHA256 = 'c882dfa60303f640b5c0f6d2831f39fe53c9009b6c0ddc69b6c3630dbdfb695e'
ITEM_COUNT = 11763
CONFIRM = 'SEED-NOVAMIND-DEV'


def load_dataset(directory):
    """Compare the entire export and manifest against the frozen generator."""
    directory = Path(directory)
    data = (directory / 'items.jsonl').read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError('dataset does not match the frozen SHA-256')
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as tmp:
        reference = Path(tmp) / 'reference'
        expected = export(reference, date(2026, 12, 1), 2026)
        if manifest != expected or data != (reference / 'items.jsonl').read_bytes():
            raise ValueError('manifest or generator does not match frozen export')
    rows = [json.loads(line) for line in data.splitlines()]
    if len(rows) != ITEM_COUNT or len({(r['pk'], r['sk']) for r in rows}) != ITEM_COUNT:
        raise ValueError('invalid item count or duplicate key')
    return manifest, rows


def wire_rows(rows):
    from boto3.dynamodb.types import TypeSerializer
    serializer = TypeSerializer()
    return {(r['pk'], r['sk']): {k: serializer.serialize(v) for k, v in r.items()} for r in rows}


def verify_target(sts, cfn, ddb, lamb, events, account, stack_id):
    if not re.fullmatch(r'\d{12}', account):
        raise ValueError('expected account must be a 12-digit AWS account ID')
    prefix = f'arn:aws:cloudformation:{REGION}:{account}:stack/{STACK}/'
    if not stack_id.startswith(prefix) or not re.fullmatch(r'[0-9a-fA-F-]{36}', stack_id[len(prefix):]):
        raise ValueError('expected exact dev CloudFormation stack ARN')
    if sts.get_caller_identity()['Account'] != account:
        raise ValueError('AWS account mismatch')
    stacks = cfn.describe_stacks(StackName=stack_id)['Stacks']
    if len(stacks) != 1:
        raise ValueError('expected one stack')
    s = stacks[0]
    if s['StackId'] != stack_id or s['StackName'] != STACK or s['StackStatus'] not in {'CREATE_COMPLETE', 'UPDATE_COMPLETE'}:
        raise ValueError('unexpected stack identity or status')
    tags = {t['Key']: t['Value'] for t in s.get('Tags', [])}
    if tags.get('project') != 'novamind-retail' or tags.get('stage') != 'dev':
        raise ValueError('stack tags do not identify NovaMind dev')
    outputs = {o['OutputKey']: o['OutputValue'] for o in s.get('Outputs', [])}
    if outputs.get('TableName') != TABLE:
        raise ValueError('unexpected table output')
    table = ddb.describe_table(TableName=TABLE)['Table']
    arn = f'arn:aws:dynamodb:{REGION}:{account}:table/{TABLE}'
    if table['TableArn'] != arn or table['TableStatus'] != 'ACTIVE':
        raise ValueError('unexpected table identity or state')
    if {k['KeyType']: k['AttributeName'] for k in table['KeySchema']} != {'HASH': 'pk', 'RANGE': 'sk'}:
        raise ValueError('unexpected table key schema')
    if {k['AttributeName']: k['AttributeType'] for k in table['AttributeDefinitions']}.get('pk') != 'S' or {k['AttributeName']: k['AttributeType'] for k in table['AttributeDefinitions']}.get('sk') != 'S':
        raise ValueError('unexpected table key types')
    found = []
    for page in cfn.get_paginator('list_stack_resources').paginate(StackName=stack_id):
        found.extend(r for r in page['StackResourceSummaries'] if r['ResourceType'] in {'AWS::DynamoDB::GlobalTable', 'AWS::DynamoDB::Table'} and r.get('PhysicalResourceId') == TABLE and r['ResourceStatus'] in {'CREATE_COMPLETE', 'UPDATE_COMPLETE'})
    if len(found) != 1:
        raise ValueError('table not verified as an owned stack resource')
    for name in ('commandpublisher', 'dispatcher'):
        mappings = []
        for page in lamb.get_paginator('list_event_source_mappings').paginate(FunctionName=f'{STACK}-{name}'):
            mappings.extend(page['EventSourceMappings'])
        if len(mappings) != 1 or mappings[0]['State'] != 'Disabled':
            raise ValueError(f'{name} event mapping must be disabled')
    if events.describe_rule(Name=f'{STACK}-reconcile')['State'] != 'DISABLED':
        raise ValueError('reconciler must be disabled')
    return arn


def existing_keys(ddb, expected):
    """Reject ANY foreign or modified item, including live memberships/commands."""
    from boto3.dynamodb.types import TypeDeserializer
    deserialize = TypeDeserializer().deserialize
    seen = set()
    for page in ddb.get_paginator('scan').paginate(TableName=TABLE, ConsistentRead=True):
        for item in page['Items']:
            key = (item['pk']['S'], item['sk']['S'])
            if key in seen or key not in expected:
                raise ValueError('unexpected or duplicate table record; seed stopped')
            if {k: deserialize(v) for k, v in item.items()} != {k: deserialize(v) for k, v in expected[key].items()}:
                raise ValueError('existing record differs from frozen seed; seed stopped')
            seen.add(key)
    return seen


def seed(ddb, expected, arn):
    """Resume only an exact partial import. Never replace existing records."""
    seen = existing_keys(ddb, expected)
    missing = sorted(expected.keys() - seen)
    print(f'PRECHECK: {len(seen)} identical existing; {len(missing)} missing', flush=True)
    for i in range(0, len(missing), 25):
        batch = missing[i:i+25]
        token = hashlib.sha256(json.dumps([arn, SHA256, batch], separators=(',', ':')).encode()).hexdigest()[:36]
        ddb.transact_write_items(ClientRequestToken=token, TransactItems=[
            {'Put': {'TableName': TABLE, 'Item': expected[key],
                     'ConditionExpression': 'attribute_not_exists(pk) AND attribute_not_exists(sk)'}}
            for key in batch])
        if (i // 25 + 1) % 40 == 0 or i + 25 >= len(missing):
            print(f'INSERTED: {min(i+25, len(missing))}/{len(missing)}', flush=True)
    if existing_keys(ddb, expected) != set(expected):
        raise ValueError('post-import verification incomplete')
    return len(missing)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', type=Path, default=ROOT / '_audit/data/retail-demo')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--expected-account')
    p.add_argument('--stack-id')
    p.add_argument('--confirm')
    a = p.parse_args()
    if a.apply and (not a.expected_account or not a.stack_id or a.confirm != CONFIRM):
        p.error('apply requires explicit expected account, stack ARN and confirmation')
    if not a.apply and any((a.expected_account, a.stack_id, a.confirm)):
        p.error('cloud target arguments require --apply')
    manifest, rows = load_dataset(a.dataset)
    print(json.dumps(manifest, indent=2))
    if not a.apply:
        print('DRY RUN PASSED: offline; zero AWS calls, zero writes')
        return
    import boto3
    from botocore.config import Config
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    config = Config(retries={'mode': 'standard', 'total_max_attempts': 5}, ignore_configured_endpoint_urls=True)
    def client(service):
        return session.client(service, region_name=REGION, config=config)
    ddb = client('dynamodb')
    arn = verify_target(client('sts'), client('cloudformation'), ddb, client('lambda'), client('events'), a.expected_account, a.stack_id)
    count = seed(ddb, wire_rows(rows), arn)
    print(f'IMPORT VERIFIED: {ITEM_COUNT} exact items; {count} inserted this run')


if __name__ == '__main__':
    main()
