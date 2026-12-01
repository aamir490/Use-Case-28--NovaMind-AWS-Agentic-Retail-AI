from datetime import date
import json
import pytest
from scripts.generate_demo_data import export
from scripts import seed_demo_data as loader


@pytest.fixture(scope='module')
def dataset(tmp_path_factory):
    path = tmp_path_factory.mktemp('seed') / 'data'
    export(path, date(2026, 12, 1), 2026)
    return path


def test_frozen_export(dataset):
    manifest, rows = loader.load_dataset(dataset)
    assert manifest['sha256'] == loader.SHA256
    assert len(rows) == 11763
    assert manifest['sales'] == 5000


def test_changed_bytes_rejected(dataset, tmp_path):
    (tmp_path / 'items.jsonl').write_bytes((dataset / 'items.jsonl').read_bytes() + b'\n')
    with pytest.raises(ValueError, match='SHA-256'):
        loader.load_dataset(tmp_path)


def test_changed_manifest_rejected(dataset, tmp_path):
    (tmp_path / 'items.jsonl').write_bytes((dataset / 'items.jsonl').read_bytes())
    manifest = json.loads((dataset / 'manifest.json').read_text())
    manifest['sales'] = 5001
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='manifest'):
        loader.load_dataset(tmp_path)


class FakeDdb:
    def __init__(self, existing=None):
        self.rows = dict(existing or {})
        self.calls = []
    def get_paginator(self, name):
        assert name == 'scan'
        return self
    def paginate(self, **kwargs):
        assert kwargs == {'TableName': loader.TABLE, 'ConsistentRead': True}
        rows = list(self.rows.values())
        yield {'Items': rows[:1]}
        yield {'Items': rows[1:]}
    def transact_write_items(self, **kwargs):
        assert len(kwargs['ClientRequestToken']) == 36
        puts = kwargs['TransactItems']
        assert 1 <= len(puts) <= 25
        for entry in puts:
            put = entry['Put']
            assert put['ConditionExpression'] == 'attribute_not_exists(pk) AND attribute_not_exists(sk)'
            assert put['TableName'] == loader.TABLE
            row = put['Item']
            key = row['pk']['S'], row['sk']['S']
            assert key not in self.rows
        for entry in puts:
            row = entry['Put']['Item']
            self.rows[(row['pk']['S'], row['sk']['S'])] = row
        self.calls.append(kwargs)


@pytest.fixture
def expected():
    return loader.wire_rows([{'pk': 'SHOP#demo-nashik', 'sk': f'INV#{i:02}', 'quantity': i} for i in range(51)])


def test_insert_and_repeat(expected):
    ddb = FakeDdb()
    assert loader.seed(ddb, expected, 'test-arn') == 51
    assert [len(c['TransactItems']) for c in ddb.calls] == [25, 25, 1]
    assert loader.seed(ddb, expected, 'test-arn') == 0
    assert len(ddb.calls) == 3


def test_partial_resume(expected):
    existing = dict(list(expected.items())[:15])
    ddb = FakeDdb(existing)
    assert loader.seed(ddb, expected, 'test-arn') == 36
    assert ddb.rows == expected


def test_foreign_membership_rejected(expected):
    foreign = loader.wire_rows([{'pk': 'USER#test', 'sk': 'SHOP#demo-nashik', 'state': 'ACTIVE'}])
    ddb = FakeDdb(foreign)
    with pytest.raises(ValueError, match='unexpected'):
        loader.seed(ddb, expected, 'test-arn')
    assert not ddb.calls


def test_changed_stock_rejected(expected):
    key = next(iter(expected))
    ddb = FakeDdb({key: {**expected[key], 'quantity': {'N': '99'}}})
    with pytest.raises(ValueError, match='differs'):
        loader.seed(ddb, expected, 'test-arn')
    assert not ddb.calls


def test_wrong_account_or_stack_rejected():
    with pytest.raises(ValueError, match='account'):
        loader.verify_target(None, None, None, None, None, 'wrong', '')
    with pytest.raises(ValueError, match='stack ARN'):
        loader.verify_target(None, None, None, None, None, '123456789012', 'prod')


def test_interrupted_import_can_resume(expected):
    ddb = FakeDdb()
    original = ddb.transact_write_items
    def interrupted(**kwargs):
        if ddb.calls:
            raise RuntimeError('simulated interruption')
        original(**kwargs)
    ddb.transact_write_items = interrupted
    with pytest.raises(RuntimeError, match='interruption'):
        loader.seed(ddb, expected, 'test-arn')
    assert len(ddb.rows) == 25
    ddb.transact_write_items = original
    assert loader.seed(ddb, expected, 'test-arn') == 26
    assert ddb.rows == expected


@pytest.mark.parametrize('mapping_state', ['Disabled', 'Enabled'])
def test_verified_target_and_mapping_guard(mapping_state):
    from types import SimpleNamespace as NS
    account = '123456789012'
    stack_id = f'arn:aws:cloudformation:{loader.REGION}:{account}:stack/{loader.STACK}/12345678-1234-1234-1234-123456789012'
    arn = f'arn:aws:dynamodb:{loader.REGION}:{account}:table/{loader.TABLE}'
    sts = NS(get_caller_identity=lambda: {'Account': account})
    cfn = NS(describe_stacks=lambda **kw: {'Stacks': [{'StackId': stack_id, 'StackName': loader.STACK, 'StackStatus': 'CREATE_COMPLETE', 'Tags': [{'Key': 'project', 'Value': 'novamind-retail'}, {'Key': 'stage', 'Value': 'dev'}], 'Outputs': [{'OutputKey': 'TableName', 'OutputValue': loader.TABLE}]}]},
             get_paginator=lambda name: NS(paginate=lambda **kw: [{'StackResourceSummaries': [{'ResourceType': 'AWS::DynamoDB::GlobalTable', 'PhysicalResourceId': loader.TABLE, 'ResourceStatus': 'CREATE_COMPLETE'}]}]))
    ddb = NS(describe_table=lambda **kw: {'Table': {'TableArn': arn, 'TableStatus': 'ACTIVE', 'KeySchema': [{'KeyType': 'HASH', 'AttributeName': 'pk'}, {'KeyType': 'RANGE', 'AttributeName': 'sk'}], 'AttributeDefinitions': [{'AttributeName': 'pk', 'AttributeType': 'S'}, {'AttributeName': 'sk', 'AttributeType': 'S'}]}})
    lamb = NS(get_paginator=lambda name: NS(paginate=lambda **kw: [{'EventSourceMappings': [{'State': mapping_state}]}]))
    events = NS(describe_rule=lambda **kw: {'State': 'DISABLED'})
    if mapping_state == 'Disabled':
        assert loader.verify_target(sts, cfn, ddb, lamb, events, account, stack_id) == arn
    else:
        with pytest.raises(ValueError, match='mapping must be disabled'):
            loader.verify_target(sts, cfn, ddb, lamb, events, account, stack_id)
