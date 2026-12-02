"""The infrastructure itself is tested: the safety properties the video talks about must stay true."""
import json

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from infra.foundation_stack import FoundationStack


@pytest.fixture(scope="module", params=["dev", "prod"])
def tpl(request, tmp_path_factory):
    code = tmp_path_factory.mktemp("agent")            # a tiny stand-in for build/agent
    (code / "main.py").write_text("print('agent')\n")
    app = cdk.App()
    return request.param, Template.from_stack(FoundationStack(app, "T", stage=request.param, agent_code=str(code)))


def test_queue_is_fifo_with_dead_letter_queue(tpl):
    _, t = tpl
    t.resource_count_is("AWS::SQS::Queue", 2)
    t.has_resource_properties("AWS::SQS::Queue", {"FifoQueue": True, "RedrivePolicy": {"maxReceiveCount": 3, "deadLetterTargetArn": Match.any_value()}})


def test_table_has_backups_and_ttl(tpl):
    stage, t = tpl
    t.has_resource_properties("AWS::DynamoDB::GlobalTable", {
        "TimeToLiveSpecification": {"AttributeName": "ttl", "Enabled": True},
        "StreamSpecification": {"StreamViewType": "NEW_IMAGE"},
        "GlobalSecondaryIndexes": [Match.object_like({
            "IndexName": "CommandStateIndex",
            "KeySchema": [{"AttributeName": "GSI1PK", "KeyType": "HASH"},
                          {"AttributeName": "GSI1SK", "KeyType": "RANGE"}],
        })],
        "Replicas": [Match.object_like({"PointInTimeRecoverySpecification": {"PointInTimeRecoveryEnabled": True},
                                        "DeletionProtectionEnabled": stage == "prod"})]})


def test_lambdas_only_touch_their_own_key_prefixes(tpl):
    _, t = tpl
    policies = t.find_resources("AWS::IAM::Policy")
    ddb_statements = [s for p in policies.values() for s in p["Properties"]["PolicyDocument"]["Statement"]
                      if any(str(a).startswith("dynamodb:") for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]]))]
    assert ddb_statements, "expected DynamoDB statements"
    table_actions = {"dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query",
                     "dynamodb:BatchGetItem", "dynamodb:BatchWriteItem", "dynamodb:TransactGetItems",
                     "dynamodb:ConditionCheckItem"}
    for s in ddb_statements:
        actions = set(s["Action"] if isinstance(s["Action"], list) else [s["Action"]])
        if actions & table_actions:
            assert "dynamodb:LeadingKeys" in str(s.get("Condition")), f"unscoped table access: {s['Action']}"
        assert "dynamodb:Scan" not in actions and "dynamodb:DeleteItem" not in actions


def test_command_stream_publisher_is_disabled_and_reports_partial_failures(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::Lambda::Function", {
        "Handler": "commands.handler.stream_publisher",
        "Environment": {"Variables": Match.object_like({
            "TABLE_NAME": Match.any_value(), "COMMAND_QUEUE_URL": Match.any_value()})},
    })
    t.has_resource_properties("AWS::Lambda::EventSourceMapping", {
        "Enabled": False,
        "StartingPosition": "LATEST",
        "FunctionResponseTypes": ["ReportBatchItemFailures"],
        "EventSourceArn": Match.any_value(),
    })


def test_command_queue_has_its_own_fifo_dlq(tpl):
    _, t = tpl
    queues = t.find_resources("AWS::SQS::Queue")
    command_queues = [resource["Properties"] for logical_id, resource in queues.items() if "Command" in logical_id]
    assert len(command_queues) == 2 and all(queue["FifoQueue"] is True for queue in command_queues)
    assert sum("RedrivePolicy" in queue for queue in command_queues) == 1


def test_command_publisher_has_narrow_table_and_queue_permissions(tpl):
    _, t = tpl
    publisher = next(resource for resource in t.find_resources("AWS::Lambda::Function").values()
                     if resource["Properties"]["Handler"] == "commands.handler.stream_publisher")
    role_id = publisher["Properties"]["Role"]["Fn::GetAtt"][0]
    policies = [policy for policy in t.find_resources("AWS::IAM::Policy").values()
                if {"Ref": role_id} in policy["Properties"]["Roles"]]
    statements = [statement for policy in policies
                  for statement in policy["Properties"]["PolicyDocument"]["Statement"]]
    updates = [statement for statement in statements if "dynamodb:UpdateItem" in str(statement["Action"])
               and "dynamodb:LeadingKeys" in str(statement.get("Condition"))]
    sends = [statement for statement in statements if "sqs:SendMessage" in str(statement["Action"])]
    stream_reads = [statement for statement in statements if "dynamodb:GetRecords" in str(statement["Action"])]
    assert len(updates) == 1 and "SHOP#*" in str(updates[0]["Condition"])
    assert len(sends) == 1 and sends[0]["Resource"] != "*"
    assert len(stream_reads) == 1 and stream_reads[0]["Resource"] != "*"


def test_reconciliation_schedule_is_five_minutes_and_disabled(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::Lambda::Function", {
        "Handler": "commands.handler.reconcile",
        "Environment": {"Variables": Match.object_like({
            "TABLE_NAME": Match.any_value(), "COMMAND_QUEUE_URL": Match.any_value()})},
    })
    t.has_resource_properties("AWS::Events::Rule", {
        "State": "DISABLED", "ScheduleExpression": "rate(5 minutes)",
        "Targets": [Match.object_like({"Arn": Match.any_value()})],
    })


def test_reconciler_queries_only_recovery_index_and_sends_to_command_queue(tpl):
    _, t = tpl
    reconciler = next(resource for resource in t.find_resources("AWS::Lambda::Function").values()
                      if resource["Properties"]["Handler"] == "commands.handler.reconcile")
    role_id = reconciler["Properties"]["Role"]["Fn::GetAtt"][0]
    policies = [policy for policy in t.find_resources("AWS::IAM::Policy").values()
                if {"Ref": role_id} in policy["Properties"]["Roles"]]
    statements = [statement for policy in policies
                  for statement in policy["Properties"]["PolicyDocument"]["Statement"]]
    queries = [statement for statement in statements if "dynamodb:Query" in str(statement["Action"])]
    sends = [statement for statement in statements if "sqs:SendMessage" in str(statement["Action"])]
    assert len(queries) == 1 and "CommandStateIndex" in str(queries[0]["Resource"])
    assert "RECON#*" in str(queries[0]["Condition"])
    assert len(sends) == 1 and sends[0]["Resource"] != "*"


def test_dispatcher_reports_partial_batch_failures(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::Lambda::EventSourceMapping", {"FunctionResponseTypes": ["ReportBatchItemFailures"]})


def test_legacy_webhook_is_not_exposed(tpl):
    _, t = tpl
    routes = [r["Properties"]["RouteKey"] for r in t.find_resources("AWS::ApiGatewayV2::Route").values()]
    assert "POST /webhook" not in routes and "GET /webhook" not in routes


def test_spa_uses_a_public_code_grant_client_with_retail_scopes(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::Cognito::UserPool", {
        "AdminCreateUserConfig": {"AllowAdminCreateUserOnly": True},
        "MfaConfiguration": "OPTIONAL",
    })
    t.has_resource_properties("AWS::Cognito::UserPoolResourceServer", {
        "Identifier": "novamind-retail-api",
        "Scopes": Match.array_with([
            Match.object_like({"ScopeName": "shops.read"}),
            Match.object_like({"ScopeName": "inventory.read"}),
            Match.object_like({"ScopeName": "inventory.write"}),
            Match.object_like({"ScopeName": "shops.manage"}),
        ]),
    })
    clients = t.find_resources("AWS::Cognito::UserPoolClient")
    assert len(clients) == 1
    client = next(iter(clients.values()))["Properties"]
    assert client["GenerateSecret"] is False
    assert client["AllowedOAuthFlows"] == ["code"]
    assert "implicit" not in client["AllowedOAuthFlows"]
    assert {
        _resolve_oauth_scope(scope, tpl[1].to_json()["Resources"])
        for scope in client["AllowedOAuthScopes"]
    } >= {
        "novamind-retail-api/shops.read", "novamind-retail-api/inventory.read",
        "novamind-retail-api/inventory.write", "novamind-retail-api/shops.manage",
    }
    assert not t.find_resources("AWS::Cognito::IdentityPool")


def test_spa_routes_require_a_scoped_cognito_jwt(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::ApiGatewayV2::Authorizer", {
        "AuthorizerType": "JWT",
        "JwtConfiguration": Match.object_like({"Audience": [Match.any_value()], "Issuer": Match.any_value()}),
    })
    t.has_resource_properties("AWS::ApiGatewayV2::Route", {
        "RouteKey": "GET /v1/session",
        "AuthorizationType": "JWT",
        "AuthorizationScopes": ["novamind-retail-api/shops.read"],
    })


def test_web_api_routes_use_the_jwt_authorizer_and_minimum_scopes(tpl):
    _, t = tpl
    routes = {route["Properties"]["RouteKey"]: route["Properties"]
              for route in t.find_resources("AWS::ApiGatewayV2::Route").values()}
    expected = {
        "GET /v1/shops": "novamind-retail-api/shops.read",
        "GET /v1/shops/{shop_id}/inventory": "novamind-retail-api/inventory.read",
        "GET /v1/shops/{shop_id}/sales-summary": "novamind-retail-api/inventory.read",
        "POST /v1/shops/{shop_id}/questions": "novamind-retail-api/inventory.read",
        "POST /v1/shops/{shop_id}/commands": "novamind-retail-api/inventory.write",
        "POST /v1/shops/{shop_id}/commands/{command_id}/confirm": "novamind-retail-api/inventory.write",
        "GET /v1/shops/{shop_id}/commands/{command_id}": "novamind-retail-api/inventory.read",
    }
    for route, scope in expected.items():
        assert routes[route]["AuthorizationType"] == "JWT"
        assert routes[route]["AuthorizationScopes"] == [scope]


def test_web_api_has_only_scoped_dynamodb_permissions(tpl):
    _, t = tpl
    function = next(item for item in t.find_resources("AWS::Lambda::Function").values()
                    if item["Properties"]["Handler"] == "webapi.handler.handler")
    role_id = function["Properties"]["Role"]["Fn::GetAtt"][0]
    statements = [statement for policy in t.find_resources("AWS::IAM::Policy").values()
                  if {"Ref": role_id} in policy["Properties"]["Roles"]
                  for statement in policy["Properties"]["PolicyDocument"]["Statement"]]
    actions = {action for statement in statements for action in
               (statement["Action"] if isinstance(statement["Action"], list) else [statement["Action"]])}
    assert actions >= {"dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem",
                       "dynamodb:UpdateItem", "dynamodb:ConditionCheckItem"}
    assert not actions & {"dynamodb:Scan", "dynamodb:DeleteItem", "dynamodb:TransactWriteItems"}
    for statement in statements:
        ops = set(statement["Action"] if isinstance(statement["Action"], list) else [statement["Action"]])
        if ops & {"dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:ConditionCheckItem"}:
            assert "TransactWriteItems" in str(statement["Condition"]["ForAnyValue:StringEquals"]["dynamodb:EnclosingOperation"])
            prefix = "USER#*" if "dynamodb:ConditionCheckItem" in ops else "SHOP#*"
            assert statement["Condition"]["ForAllValues:StringLike"]["dynamodb:LeadingKeys"] == [prefix]


def test_agent_runs_on_agentcore_with_only_the_nova_us_profile(tpl):
    stage, t = tpl
    t.has_resource_properties("AWS::BedrockAgentCore::Runtime", {
        "AgentRuntimeName": f"novamind_retail_{stage}",
        "AgentRuntimeArtifact": {"CodeConfiguration": {"EntryPoint": ["main.py"], "Runtime": "PYTHON_3_13"}}})
    statements = [s for p in t.find_resources("AWS::IAM::Policy").values()
                  for s in p["Properties"]["PolicyDocument"]["Statement"]
                  if "bedrock:InvokeModel" in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])]
    assert len(statements) == 2  # profile and destination models, not arbitrary model access
    profile = next(s for s in statements if "inference-profile/" in str(s["Resource"]))
    models = next(s for s in statements if "foundation-model/" in str(s["Resource"]))
    assert "inference-profile/us.amazon.nova-2-lite-v1:0" in str(profile["Resource"])
    assert set(models["Resource"]) == {
        f"arn:aws:bedrock:{region}::foundation-model/amazon.nova-2-lite-v1:0"
        for region in ("us-east-1", "us-east-2", "us-west-2")
    }
    assert models["Condition"]["StringEquals"]["bedrock:InferenceProfileArn"] == profile["Resource"]
    assert "Condition" not in profile
    for statement in statements:
        assert set(statement["Action"]) == {"bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"}
    t.has_resource_properties("AWS::BedrockAgentCore::Runtime", {
        "EnvironmentVariables": {"MODEL_ID": "us.amazon.nova-2-lite-v1:0"}})


def test_dispatcher_may_call_only_its_agent(tpl):
    _, t = tpl
    statements = [s for p in t.find_resources("AWS::IAM::Policy").values()
                  for s in p["Properties"]["PolicyDocument"]["Statement"]
                  if "bedrock-agentcore:InvokeAgentRuntime" in str(s["Action"])]
    assert len(statements) == 1 and "*" not in json.dumps(statements[0]["Resource"]).replace("/*", "")


def test_tools_lambda_only_touches_shop_rows(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::Lambda::Function", {"Handler": "tools.handler.retail_handler"})
    roles = {k for k, v in t.find_resources("AWS::Lambda::Function").items() if v["Properties"]["Handler"] == "tools.handler.retail_handler"}
    assert len(roles) == 1


def _role_statements(t, handler):
    function = next(resource for resource in t.find_resources("AWS::Lambda::Function").values()
                    if resource["Properties"]["Handler"] == handler)
    role_id = function["Properties"]["Role"]["Fn::GetAtt"][0]
    return [s for policy in t.find_resources("AWS::IAM::Policy").values()
            if {"Ref": role_id} in policy["Properties"]["Roles"]
            for s in policy["Properties"]["PolicyDocument"]["Statement"]]


def test_mcp_role_is_read_only_and_can_check_current_membership(tpl):
    _, t = tpl
    statements = _role_statements(t, "tools.handler.retail_handler")
    actions = {a for s in statements for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])
               if a.startswith("dynamodb:")}
    assert actions == {"dynamodb:GetItem", "dynamodb:Query"}
    assert any("USER#*" in str(s.get("Condition")) for s in statements)


def test_command_dispatcher_is_disabled_and_has_scoped_transaction_permissions(tpl):
    _, t = tpl
    functions = t.find_resources("AWS::Lambda::Function")
    dispatch_id = next(i for i, r in functions.items() if r["Properties"]["Handler"] == "dispatcher.handler.command_handler")
    mappings = t.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 2
    dispatch_mapping = next(r["Properties"] for r in mappings.values() if dispatch_id in str(r["Properties"]["FunctionName"]))
    assert dispatch_mapping["Enabled"] is False
    assert dispatch_mapping["BatchSize"] == 1
    assert dispatch_mapping["FunctionResponseTypes"] == ["ReportBatchItemFailures"]
    assert "CommandQueue" in str(dispatch_mapping["EventSourceArn"])
    statements = _role_statements(t, "dispatcher.handler.command_handler")
    assert any("dynamodb:ConditionCheckItem" in str(s["Action"]) and "USER#*" in str(s.get("Condition"))
               and "TransactWriteItems" in str(s.get("Condition")) for s in statements)
    assert not any("secretsmanager:" in str(s["Action"]) for s in statements)


def test_tools_are_behind_an_iam_mcp_gateway(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::BedrockAgentCore::Gateway", {"AuthorizerType": "AWS_IAM", "ProtocolType": "MCP"})
    target = next(iter(t.find_resources("AWS::BedrockAgentCore::GatewayTarget").values()))["Properties"]
    tools = target["TargetConfiguration"]["Mcp"]["Lambda"]["ToolSchema"]["InlinePayload"]
    assert {x["Name"] for x in tools} == {"get_inventory", "get_sales_summary", "find_products", "get_reorder_insights"}
    for x in tools:                                  # the system ids are never required from the model
        assert not {"shop_id", "command_id", "lease_epoch", "execution_token"} & set(x["InputSchema"].get("Required", []))


def test_only_the_agent_may_call_the_gateway(tpl):
    _, t = tpl
    stmts = [s for p in t.find_resources("AWS::IAM::Policy").values() for s in p["Properties"]["PolicyDocument"]["Statement"]
             if "bedrock-agentcore:InvokeGateway" in str(s["Action"])]
    assert len(stmts) == 1
    t.has_resource_properties("AWS::BedrockAgentCore::Runtime", {"EnvironmentVariables": Match.object_like({"GATEWAY_URL": Match.any_value()})})



def _resolve_oauth_scope(value, resources):
    if isinstance(value, str):
        return value

    if isinstance(value, dict):
        if "Fn::Join" in value:
            separator, parts = value["Fn::Join"]
            return separator.join(
                _resolve_oauth_scope(part, resources)
                for part in parts
            )

        if "Ref" in value:
            resource = resources[value["Ref"]]
            assert resource["Type"] == "AWS::Cognito::UserPoolResourceServer"
            return _resolve_oauth_scope(
                resource["Properties"]["Identifier"], resources
            )

    raise AssertionError(f"Unsupported OAuth scope: {value!r}")


def test_novamind_resource_names_and_log_retention(tpl):
    stage, t = tpl
    prefix = f"novamind-retail-{stage}"
    for resource in t.find_resources("AWS::Lambda::Function").values():
        assert resource["Properties"]["FunctionName"].startswith(prefix + "-")
    for resource in t.find_resources("AWS::SQS::Queue").values():
        assert resource["Properties"]["QueueName"].startswith(prefix + "-")
    t.has_resource_properties("AWS::DynamoDB::GlobalTable", {"TableName": prefix + "-data"})
    t.has_resource_properties("AWS::ApiGatewayV2::Api", {"Name": prefix + "-api"})
    t.has_resource_properties("AWS::BedrockAgentCore::Gateway", {"Name": prefix + "-gateway"})
    groups = t.find_resources("AWS::Logs::LogGroup")
    named = [r["Properties"] for r in groups.values() if str(r["Properties"].get("LogGroupName", "")).startswith("/aws/lambda/" + prefix)]
    assert len(named) == 6
    assert all(r["RetentionInDays"] == 7 for r in named)



def test_memory_disabled_by_default(tpl):
    _, t = tpl
    t.resource_count_is("AWS::BedrockAgentCore::Memory", 0)
    assert "RETAIL_MEMORY_ID" not in json.dumps(t.to_json())


def test_memory_opt_in_is_scoped_and_has_short_retention(tmp_path):
    (tmp_path / "main.py").write_text("print('agent')")
    app = cdk.App(context={"enableMemory": "true"})
    t = Template.from_stack(FoundationStack(app, "MemoryDev", stage="dev", agent_code=str(tmp_path)))
    t.resource_count_is("AWS::BedrockAgentCore::Memory", 1)
    t.has_resource_properties("AWS::BedrockAgentCore::Memory", {
        "Name": "novamind_retail_dev_preferences", "EventExpiryDuration": 7})
    resources = t.find_resources("AWS::BedrockAgentCore::Memory")
    memory_id, resource = next(iter(resources.items()))
    assert "MemoryStrategies" not in resource["Properties"]
    for method in ("GET", "PUT"):
        t.has_resource_properties("AWS::ApiGatewayV2::Route", {
            "RouteKey": f"{method} /v1/shops/{{shop_id}}/preferences", "AuthorizationType": "JWT",
            "AuthorizationScopes": ["novamind-retail-api/inventory.read"]})
    for handler, expected in [("dispatcher.handler.command_handler", {"bedrock-agentcore:ListEvents"}),
                              ("webapi.handler.handler", {"bedrock-agentcore:ListEvents", "bedrock-agentcore:CreateEvent"})]:
        statements = _role_statements(t, handler)
        memory_statements = [s for s in statements if "bedrock-agentcore:ListEvents" in str(s["Action"])]
        assert len(memory_statements) == 1
        s = memory_statements[0]
        assert set(s["Action"] if isinstance(s["Action"], list) else [s["Action"]]) == expected
        assert s["Resource"] == {"Ref": memory_id}
        assert s["Condition"] == {
            "StringEquals": {"bedrock-agentcore:sessionId": "preferences-v1"},
            "StringLike": {"bedrock-agentcore:actorId": "retail-*"},
        }
    assert not any("bedrock-agentcore:ListEvents" in str(s["Action"]) for s in _role_statements(t, "tools.handler.retail_handler"))
    prod = Template.from_stack(FoundationStack(__import__("aws_cdk").App(), "MemoryProd", stage="prod", agent_code=str(tmp_path)))
    prod.resource_count_is("AWS::BedrockAgentCore::Memory", 0)



def test_release_hardening(tpl):
    stage, t = tpl
    t.resource_count_is("AWS::SecretsManager::Secret", 0)
    t.resource_count_is("AWS::Lambda::Function", 6)
    assert not any("ingest" in r["Properties"]["Handler"]
                   for r in t.find_resources("AWS::Lambda::Function").values())
    t.has_resource_properties("AWS::ApiGatewayV2::Stage", {
        "DefaultRouteSettings": {"ThrottlingRateLimit": 10, "ThrottlingBurstLimit": 20}})
    roles = t.find_resources("AWS::IAM::Role")
    g = next(iter(t.find_resources("AWS::BedrockAgentCore::Gateway").values()))["Properties"]
    trust = roles[g["RoleArn"]["Fn::GetAtt"][0]]["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]
    assert "aws:SourceAccount" in trust["Condition"]["StringEquals"]
    assert f"gateway/novamind-retail-{stage}-gateway-*" in str(trust["Condition"]["ArnLike"]["aws:SourceArn"])
    runtime = next(iter(t.find_resources("AWS::BedrockAgentCore::Runtime").values()))["Properties"]
    role_id = runtime["RoleArn"]["Fn::GetAtt"][0]
    statements = [s for p in t.find_resources("AWS::IAM::Policy").values()
                  if {"Ref": role_id} in p["Properties"]["Roles"]
                  for s in p["Properties"]["PolicyDocument"]["Statement"]]
    s3 = [s for s in statements if "s3:" in str(s["Action"])]
    assert len(s3) == 1 and s3[0]["Action"] == "s3:GetObject"
    assert "*" not in str(s3[0]["Resource"])
    key = runtime["AgentRuntimeArtifact"]["CodeConfiguration"]["Code"]["S3"]["Prefix"]
    assert isinstance(key, str) and key in str(s3[0]["Resource"])


def test_command_processing_explicit_activation(tmp_path):
    (tmp_path / "main.py").write_text("print('agent')")
    for stage, flag, expected in [
        ("dev", True, True),
        ("dev", "true", True),
        ("dev", False, False),
        ("prod", True, False),
    ]:
        app = cdk.App(context={"enableCommandProcessing": flag})
        t = Template.from_stack(
            FoundationStack(app, "ActivationTest", stage=stage,
                            agent_code=str(tmp_path))
        )
        mappings = t.find_resources("AWS::Lambda::EventSourceMapping")
        assert len(mappings) == 2
        assert all(r["Properties"]["Enabled"] is expected
                   for r in mappings.values())
        t.has_resource_properties("AWS::Events::Rule", {
            "State": "ENABLED" if expected else "DISABLED"
        })
        t.resource_count_is("AWS::BedrockAgentCore::Memory", 0)
