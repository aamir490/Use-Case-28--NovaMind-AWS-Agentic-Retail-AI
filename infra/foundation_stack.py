"""Part 2 · The foundation: everything the AI will stand on, as code.

WhatsApp -> API Gateway (HTTP API) -> Ingest Lambda -> SQS FIFO (+ DLQ) -> Dispatcher Lambda -> DynamoDB
Secrets in Secrets Manager. Least-privilege IAM. Part 3: the dispatcher asks the agent on AgentCore Runtime and replies.
"""
from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as apigw_authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cloudwatch as cw
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as event_targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_lambda_event_sources as sources
from aws_cdk import aws_logs as logs
from aws_cdk import aws_secretsmanager as secrets
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from infra.agent_runtime import AgentRuntime
from infra.gateway import ShopToolsGateway

SRC = "src"


class FoundationStack(Stack):
    def __init__(self, scope: Construct, cid: str, *, stage: str, agent_code: str = "build/agent", **kw) -> None:
        super().__init__(scope, cid, **kw)
        prod = stage == "prod"

        table = ddb.TableV2(
            self, "Shop",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing=ddb.Billing.on_demand(),
            dynamo_stream=ddb.StreamViewType.NEW_IMAGE,
            global_secondary_indexes=[ddb.GlobalSecondaryIndexPropsV2(
                index_name="CommandStateIndex",
                partition_key=ddb.Attribute(name="GSI1PK", type=ddb.AttributeType.STRING),
                sort_key=ddb.Attribute(name="GSI1SK", type=ddb.AttributeType.STRING),
            )],
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(point_in_time_recovery_enabled=True),
            time_to_live_attribute="ttl",
            deletion_protection=prod,
            removal_policy=RemovalPolicy.RETAIN if prod else RemovalPolicy.DESTROY,
        )

        dlq = sqs.Queue(self, "InboxDLQ", fifo=True, retention_period=Duration.days(14),
                        encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True)
        inbox = sqs.Queue(
            self, "Inbox", fifo=True, content_based_deduplication=False,
            visibility_timeout=Duration.seconds(360),          # 6x the dispatcher timeout
            encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True,
            dead_letter_queue=sqs.DeadLetterQueue(queue=dlq, max_receive_count=3),
        )
        command_dlq = sqs.Queue(
            self, "CommandDLQ", fifo=True, retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True,
        )
        command_queue = sqs.Queue(
            self, "CommandQueue", fifo=True, content_based_deduplication=False,
            visibility_timeout=Duration.seconds(360),
            encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True,
            dead_letter_queue=sqs.DeadLetterQueue(queue=command_dlq, max_receive_count=3),
        )

        whatsapp = secrets.Secret(
            self, "WhatsAppSecret",
            description="WhatsApp Cloud API: app_secret, verify_token (and later access_token)",
            generate_secret_string=secrets.SecretStringGenerator(
                secret_string_template='{"app_secret": "set-me"}', generate_string_key="verify_token",
                exclude_punctuation=True, password_length=40),
        )

        common = dict(
            runtime=lambda_.Runtime.PYTHON_3_13, architecture=lambda_.Architecture.ARM_64,
            code=lambda_.Code.from_asset(SRC, exclude=["**/__pycache__", "*.egg-info"]),
            memory_size=256, tracing=lambda_.Tracing.ACTIVE,
        )

        def log_group(name):
            return logs.LogGroup(self, f"{name}Logs", retention=logs.RetentionDays.ONE_MONTH,
                                 removal_policy=RemovalPolicy.RETAIN if prod else RemovalPolicy.DESTROY)

        # The browser is an OAuth public client: it receives tokens through the
        # authorization-code + PKCE flow, never AWS credentials or a client secret.
        user_pool = cognito.UserPool(
            self, "Users",
            user_pool_name=f"novamind-retail-{stage}-users",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            mfa=cognito.Mfa.OPTIONAL,
            mfa_second_factor=cognito.MfaSecondFactor(otp=True, sms=False),
            removal_policy=RemovalPolicy.RETAIN if prod else RemovalPolicy.DESTROY,
        )
        resource_server = user_pool.add_resource_server(
            "RetailApiScopes",
            identifier="novamind-retail-api",
            scopes=[
                cognito.ResourceServerScope(scope_name="shops.read", scope_description="Read shops"),
                cognito.ResourceServerScope(scope_name="inventory.read", scope_description="Read inventory"),
                cognito.ResourceServerScope(scope_name="inventory.write", scope_description="Write inventory"),
                cognito.ResourceServerScope(scope_name="shops.manage", scope_description="Manage shops"),
            ],
        )
        spa_client = user_pool.add_client(
            "SpaClient",
            user_pool_client_name=f"novamind-retail-{stage}-spa",
            generate_secret=False,
            prevent_user_existence_errors=True,
            enable_token_revocation=True,
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[
                    cognito.OAuthScope.OPENID,
                    cognito.OAuthScope.resource_server(resource_server, cognito.ResourceServerScope(scope_name="shops.read", scope_description="shops.read")),
                    cognito.OAuthScope.resource_server(resource_server, cognito.ResourceServerScope(scope_name="inventory.read", scope_description="inventory.read")),
                    cognito.OAuthScope.resource_server(resource_server, cognito.ResourceServerScope(scope_name="inventory.write", scope_description="inventory.write")),
                    cognito.OAuthScope.resource_server(resource_server, cognito.ResourceServerScope(scope_name="shops.manage", scope_description="shops.manage")),
                ],
                callback_urls=["http://localhost:5173/auth/callback"],
                logout_urls=["http://localhost:5173/"],
            ),
        )
        user_pool.add_domain("HostedUi", cognito_domain=cognito.CognitoDomainOptions(
            domain_prefix=f"novamind-retail-{stage}"))

        ingest = lambda_.Function(
            self, "Ingest", handler="ingest.handler.handler", timeout=Duration.seconds(10), log_group=log_group("Ingest"),
            environment={"TABLE_NAME": table.table_name, "QUEUE_URL": inbox.queue_url, "SECRET_ID": whatsapp.secret_arn},
            **common,
        )
        tools = lambda_.Function(                                             # Part 4: stock and sales tools
            self, "Tools", handler="tools.handler.handler", timeout=Duration.seconds(10), log_group=log_group("Tools"),
            environment={"TABLE_NAME": table.table_name}, **common,
        )
        command_publisher = lambda_.Function(
            self, "CommandPublisher", handler="commands.handler.stream_publisher", timeout=Duration.seconds(30),
            log_group=log_group("CommandPublisher"),
            environment={"TABLE_NAME": table.table_name, "COMMAND_QUEUE_URL": command_queue.queue_url}, **common,
        )
        command_publisher.add_event_source(sources.DynamoEventSource(
            table, starting_position=lambda_.StartingPosition.LATEST, batch_size=10,
            report_batch_item_failures=True, enabled=False,
        ))
        command_reconciler = lambda_.Function(
            self, "CommandReconciler", handler="commands.handler.reconcile", timeout=Duration.seconds(30),
            log_group=log_group("CommandReconciler"),
            environment={"TABLE_NAME": table.table_name, "COMMAND_QUEUE_URL": command_queue.queue_url}, **common,
        )
        auth_api = lambda_.Function(
            self, "AuthApi", handler="auth.handler.session", timeout=Duration.seconds(10),
            log_group=log_group("AuthApi"), **common,
        )
        web_api = lambda_.Function(
            self, "WebApi", handler="webapi.handler.handler", timeout=Duration.seconds(30),
            log_group=log_group("WebApi"), environment={"TABLE_NAME": table.table_name}, **common,
        )
        events.Rule(
            self, "CommandReconciliationSchedule", schedule=events.Schedule.rate(Duration.minutes(5)), enabled=False,
            targets=[event_targets.LambdaFunction(command_reconciler)],
        )
        gateway = ShopToolsGateway(self, "ToolsGateway", stage=stage, tools_fn=tools)   # Part 4: tools over MCP
        agent = AgentRuntime(self, "Agent", stage=stage, code_dir=agent_code,   # Part 3: the first agent
                             env={"GATEWAY_URL": gateway.url})                    # Part 4: its tools
        gateway.allow(agent.role)                                               # only the agent may call the tools

        dispatcher = lambda_.Function(
            self, "Dispatcher", handler="dispatcher.handler.handler", timeout=Duration.seconds(60), log_group=log_group("Dispatcher"),
            environment={"TABLE_NAME": table.table_name, "AGENT_RUNTIME_ARN": agent.arn, "SECRET_ID": whatsapp.secret_arn},
            **common,
        )
        # ~5 s per message with the agent: small batches keep a batch well inside the 60 s timeout
        dispatcher.add_event_source(sources.SqsEventSource(inbox, batch_size=5, report_batch_item_failures=True))

        # least privilege: ingest reads routing + writes dedup markers, sends to the queue, reads the secret
        def rows(actions, prefixes):
            return iam.PolicyStatement(actions=actions, resources=[table.table_arn], conditions={
                "ForAllValues:StringLike": {"dynamodb:LeadingKeys": [p + "*" for p in prefixes]}})
        ingest.add_to_role_policy(rows(["dynamodb:GetItem"], ["PHONE#"]))      # routing lookup only
        ingest.add_to_role_policy(rows(["dynamodb:PutItem"], ["DEDUP#"]))      # dedup markers only
        inbox.grant_send_messages(ingest)
        whatsapp.grant_read(ingest)
        dispatcher.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"], ["SHOP#"]))  # shop rows only
        dispatcher.add_to_role_policy(iam.PolicyStatement(                     # may call this one agent, nothing else
            actions=["bedrock-agentcore:InvokeAgentRuntime"], resources=[agent.arn, f"{agent.arn}/*"]))
        whatsapp.grant_read(dispatcher)                                         # the WhatsApp token to reply
        # tools: read and write shop rows only (stock + events, in transactions), no scans, no deletes
        tools.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem", "dynamodb:UpdateItem"], ["SHOP#"]))
        tools.add_to_role_policy(rows(["dynamodb:GetItem"], ["USER#"]))
        tools.add_to_role_policy(rows(["dynamodb:TransactWriteItems"], ["SHOP#", "USER#"]))
        command_publisher.add_to_role_policy(rows(["dynamodb:UpdateItem"], ["SHOP#"]))
        command_queue.grant_send_messages(command_publisher)
        command_reconciler.add_to_role_policy(rows(["dynamodb:UpdateItem"], ["SHOP#"]))
        command_reconciler.add_to_role_policy(iam.PolicyStatement(
            actions=["dynamodb:Query"], resources=[f"{table.table_arn}/index/CommandStateIndex"],
            conditions={"ForAllValues:StringLike": {"dynamodb:LeadingKeys": ["RECON#*"]}},
        ))
        command_queue.grant_send_messages(command_reconciler)
        # The browser API can only resolve current memberships, read shop data,
        # and atomically create a durable command plus idempotency record.
        web_api.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:Query"], ["SHOP#", "USER#"]))
        web_api.add_to_role_policy(rows(["dynamodb:TransactWriteItems"], ["SHOP#", "USER#"]))

        api = apigw.HttpApi(self, "Webhook", description=f"corner-shop-ai {stage} WhatsApp webhook")
        hook = integrations.HttpLambdaIntegration("IngestIntegration", ingest)
        api.add_routes(path="/webhook", methods=[apigw.HttpMethod.GET, apigw.HttpMethod.POST], integration=hook)
        jwt_authorizer = apigw_authorizers.HttpJwtAuthorizer(
            "SpaJwtAuthorizer",
            jwt_issuer=f"https://cognito-idp.{self.region}.amazonaws.com/{user_pool.user_pool_id}",
            jwt_audience=[spa_client.user_pool_client_id],
        )
        api.add_routes(
            path="/v1/session", methods=[apigw.HttpMethod.GET],
            integration=integrations.HttpLambdaIntegration("AuthSessionIntegration", auth_api),
            authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/shops.read"],
        )
        api.add_routes(
            path="/v1/shops", methods=[apigw.HttpMethod.GET],
            integration=integrations.HttpLambdaIntegration("ShopListIntegration", web_api), authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/shops.read"],
        )
        api.add_routes(
            path="/v1/shops/{shop_id}/inventory", methods=[apigw.HttpMethod.GET],
            integration=integrations.HttpLambdaIntegration("InventoryIntegration", web_api), authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/inventory.read"],
        )
        api.add_routes(
            path="/v1/shops/{shop_id}/sales-summary", methods=[apigw.HttpMethod.GET],
            integration=integrations.HttpLambdaIntegration("SalesSummaryIntegration", web_api), authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/inventory.read"],
        )
        api.add_routes(
            path="/v1/shops/{shop_id}/commands", methods=[apigw.HttpMethod.POST],
            integration=integrations.HttpLambdaIntegration("CommandSubmissionIntegration", web_api), authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/inventory.write"],
        )
        api.add_routes(
            path="/v1/shops/{shop_id}/commands/{command_id}/confirm", methods=[apigw.HttpMethod.POST],
            integration=integrations.HttpLambdaIntegration("CommandConfirmationIntegration", web_api), authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/inventory.write"],
        )
        api.add_routes(
            path="/v1/shops/{shop_id}/commands/{command_id}", methods=[apigw.HttpMethod.GET],
            integration=integrations.HttpLambdaIntegration("CommandStatusIntegration", web_api), authorizer=jwt_authorizer,
            authorization_scopes=["novamind-retail-api/inventory.read"],
        )

        cw.Alarm(self, "DLQNotEmpty", metric=dlq.metric_approximate_number_of_messages_visible(period=Duration.minutes(5)),
                 threshold=1, evaluation_periods=1, alarm_description="A message failed 3 times: look at the DLQ")

        CfnOutput(self, "WebhookUrl", value=f"{api.api_endpoint}/webhook")
        CfnOutput(self, "TableName", value=table.table_name)
        CfnOutput(self, "SecretArn", value=whatsapp.secret_arn)
        CfnOutput(self, "DLQUrl", value=dlq.queue_url)
        CfnOutput(self, "CommandQueueUrl", value=command_queue.queue_url)
        CfnOutput(self, "CommandDLQUrl", value=command_dlq.queue_url)
        CfnOutput(self, "AgentRuntimeArn", value=agent.arn)
        CfnOutput(self, "GatewayUrl", value=gateway.url)
        CfnOutput(self, "UserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "SpaClientId", value=spa_client.user_pool_client_id)
