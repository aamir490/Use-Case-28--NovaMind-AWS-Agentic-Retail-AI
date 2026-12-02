"""NovaMind retail foundation: authenticated API, durable commands, read-only MCP and private web hosting."""
from aws_cdk import CfnOutput, CfnResource, Duration, RemovalPolicy, Stack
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
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from infra.agent_runtime import AgentRuntime
from infra.gateway import ShopToolsGateway
from infra.web_hosting import RetailWebHosting

SRC = "src"


class FoundationStack(Stack):
    def __init__(self, scope: Construct, cid: str, *, stage: str, agent_code: str = "build/agent", **kw) -> None:
        super().__init__(scope, cid, **kw)
        prod = stage == "prod"
        prefix = f"novamind-retail-{stage}"

        table = ddb.TableV2(
            self, "Shop", table_name=f"{prefix}-data",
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

        command_dlq = sqs.Queue(
            self, "CommandDLQ", queue_name=f"{prefix}-command-dlq.fifo", fifo=True, retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True,
        )
        command_queue = sqs.Queue(
            self, "CommandQueue", queue_name=f"{prefix}-commands.fifo", fifo=True, content_based_deduplication=False,
            visibility_timeout=Duration.seconds(360),
            encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True,
            dead_letter_queue=sqs.DeadLetterQueue(queue=command_dlq, max_receive_count=3),
        )

        from pathlib import Path as _LambdaPath

        package = self.node.try_get_context("lambdaCodeDir")
        lambda_source = SRC

        if package is not None:
            lambda_source = str(_LambdaPath(SRC).resolve().parent / package)
            if not (_LambdaPath(lambda_source) / "boto3" / "__init__.py").is_file():
                raise ValueError("Run scripts/build_lambda.py before synthesis")

        common = dict(
            runtime=lambda_.Runtime.PYTHON_3_13, architecture=lambda_.Architecture.ARM_64,
            code=lambda_.Code.from_asset(lambda_source, exclude=["**/__pycache__", "*.egg-info"]),
            memory_size=256, tracing=lambda_.Tracing.ACTIVE,
        )

        def log_group(name):
            return logs.LogGroup(self, f"{name}Logs", log_group_name=f"/aws/lambda/{prefix}-{name.lower()}", retention=logs.RetentionDays.ONE_WEEK,
                                 removal_policy=RemovalPolicy.RETAIN if prod else RemovalPolicy.DESTROY)

        website = RetailWebHosting(self, "Website", prod=prod)
        website_origin = website.url
        browser_origins = [website_origin] + ([] if prod else ["http://localhost:5173"])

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
                callback_urls=[f"{origin}/auth/callback" for origin in browser_origins],
                logout_urls=[f"{origin}/" for origin in browser_origins],
            ),
        )
        hosted_ui = user_pool.add_domain("HostedUi", cognito_domain=cognito.CognitoDomainOptions(
            domain_prefix=f"novamind-retail-{stage}"))

        # Premium managed login for the existing dev workspace.
        if stage == "dev":
            hosted_ui.node.default_child.add_property_override(
                "ManagedLoginVersion", 2
            )
            branding = cognito.CfnManagedLoginBranding(
                self, "RetailManagedLoginBranding",
                user_pool_id=user_pool.user_pool_id,
                client_id=spa_client.user_pool_client_id,
                use_cognito_provided_values=False,
            )
            from infra.retail_branding import apply_retail_branding
            apply_retail_branding(branding)
            branding.node.add_dependency(hosted_ui)

        tools = lambda_.Function(                                             # Part 4: stock and sales tools
            self, "Tools", function_name=f"{prefix}-tools", handler="tools.handler.retail_handler", timeout=Duration.seconds(10), log_group=log_group("Tools"),
            environment={"TABLE_NAME": table.table_name}, **common,
        )
        command_publisher = lambda_.Function(
            self, "CommandPublisher", function_name=f"{prefix}-commandpublisher", handler="commands.handler.stream_publisher", timeout=Duration.seconds(30),
            log_group=log_group("CommandPublisher"),
            environment={"TABLE_NAME": table.table_name, "COMMAND_QUEUE_URL": command_queue.queue_url}, **common,
        )
        processing_enabled = stage == "dev" and self.node.try_get_context("enableCommandProcessing") in (True, "true")
        command_publisher.add_event_source(sources.DynamoEventSource(
            table, starting_position=lambda_.StartingPosition.LATEST, batch_size=10,
            report_batch_item_failures=True, enabled=processing_enabled,
        ))
        command_reconciler = lambda_.Function(
            self, "CommandReconciler", function_name=f"{prefix}-commandreconciler", handler="commands.handler.reconcile", timeout=Duration.seconds(30),
            log_group=log_group("CommandReconciler"),
            environment={"TABLE_NAME": table.table_name, "COMMAND_QUEUE_URL": command_queue.queue_url}, **common,
        )
        auth_api = lambda_.Function(
            self, "AuthApi", function_name=f"{prefix}-authapi", handler="auth.handler.session", timeout=Duration.seconds(10),
            log_group=log_group("AuthApi"), **common,
        )
        web_api = lambda_.Function(
            self, "WebApi", function_name=f"{prefix}-webapi", handler="webapi.handler.handler", timeout=Duration.seconds(30),
            log_group=log_group("WebApi"), environment={"TABLE_NAME": table.table_name}, **common,
        )
        events.Rule(
            self, "CommandReconciliationSchedule", rule_name=f"{prefix}-reconcile", schedule=events.Schedule.rate(Duration.minutes(5)), enabled=processing_enabled,
            targets=[event_targets.LambdaFunction(command_reconciler)],
        )
        gateway = ShopToolsGateway(self, "ToolsGateway", stage=stage, tools_fn=tools)   # Part 4: tools over MCP
        agent = AgentRuntime(self, "Agent", stage=stage, code_dir=agent_code,   # Part 3: the first agent
                             env={"GATEWAY_URL": gateway.url, "RETAIL_ONLY": "true"})                    # Part 4: its tools
        gateway.allow(agent.role)                                               # only the agent may call the tools

        dispatcher = lambda_.Function(
            self, "Dispatcher", function_name=f"{prefix}-dispatcher", handler="dispatcher.handler.command_handler", timeout=Duration.seconds(60), log_group=log_group("Dispatcher"),
            environment={"TABLE_NAME": table.table_name, "AGENT_RUNTIME_ARN": agent.arn},
            **common,
        )
        # One durable retail command per invocation; disabled until release validation.
        dispatcher.add_event_source(sources.SqsEventSource(command_queue, batch_size=1, report_batch_item_failures=True, enabled=processing_enabled))

        # least privilege: retail functions use scoped partition keys
        def rows(actions, prefixes, *, transaction=False):
            conditions = {"ForAllValues:StringLike": {"dynamodb:LeadingKeys": [p + "*" for p in prefixes]}}
            if transaction:
                conditions["ForAnyValue:StringEquals"] = {"dynamodb:EnclosingOperation": ["TransactWriteItems"]}
            return iam.PolicyStatement(actions=actions, resources=[table.table_arn], conditions=conditions)
        dispatcher.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:UpdateItem"], ["SHOP#"]))
        dispatcher.add_to_role_policy(rows(["dynamodb:PutItem"], ["SHOP#"], transaction=True))
        dispatcher.add_to_role_policy(rows(["dynamodb:GetItem"], ["USER#"]))
        dispatcher.add_to_role_policy(rows(["dynamodb:ConditionCheckItem"], ["USER#"], transaction=True))
        dispatcher.add_to_role_policy(iam.PolicyStatement(                     # may call this one agent, nothing else
            actions=["bedrock-agentcore:InvokeAgentRuntime"], resources=[agent.arn, f"{agent.arn}/*"]))
        # MCP tools are read-only. Confirmed writes are performed by the dispatcher.
        tools.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:Query"], ["SHOP#"]))
        tools.add_to_role_policy(rows(["dynamodb:GetItem"], ["USER#"]))
        command_publisher.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:UpdateItem"], ["SHOP#"]))
        command_queue.grant_send_messages(command_publisher)
        command_reconciler.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:UpdateItem"], ["SHOP#"]))
        command_reconciler.add_to_role_policy(iam.PolicyStatement(
            actions=["dynamodb:Query"], resources=[f"{table.table_arn}/index/CommandStateIndex"],
            conditions={"ForAllValues:StringLike": {"dynamodb:LeadingKeys": ["RECON#*"]}},
        ))
        command_queue.grant_send_messages(command_reconciler)
        # The browser API can only resolve current memberships, read shop data,
        # and atomically create a durable command plus idempotency record.
        web_api.add_to_role_policy(rows(["dynamodb:GetItem", "dynamodb:Query"], ["SHOP#", "USER#"]))
        web_api.add_to_role_policy(rows(["dynamodb:PutItem", "dynamodb:UpdateItem"], ["SHOP#"], transaction=True))
        web_api.add_to_role_policy(rows(["dynamodb:ConditionCheckItem"], ["USER#"], transaction=True))

        # Opt-in dev-only experiment: no automatic extraction or raw chat retention.
        memory_enabled = stage == "dev" and self.node.try_get_context("enableMemory") in (True, "true")
        if memory_enabled:
            memory = CfnResource(self, "PreferenceMemory", type="AWS::BedrockAgentCore::Memory", properties={
                "Name": "novamind_retail_dev_preferences", "EventExpiryDuration": 7,
                "Description": "Opt-in curated presentation preferences only"})
            memory.apply_removal_policy(RemovalPolicy.DESTROY)
            memory_id = memory.get_att("MemoryId").to_string()
            for fn in (dispatcher, web_api):
                fn.add_environment("RETAIL_MEMORY_ID", memory_id)
            memory_conditions = {
                "StringEquals": {"bedrock-agentcore:sessionId": "preferences-v1"},
                "StringLike": {"bedrock-agentcore:actorId": "retail-*"},
            }
            dispatcher.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock-agentcore:ListEvents"], resources=[memory.ref], conditions=memory_conditions))
            web_api.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock-agentcore:ListEvents", "bedrock-agentcore:CreateEvent"],
                resources=[memory.ref], conditions=memory_conditions))
            CfnOutput(self, "PreferenceMemoryId", value=memory_id)

        api = apigw.HttpApi(
            self, "Webhook", api_name=f"{prefix}-api", description=f"NovaMind retail {stage} API",
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=browser_origins,
                allow_headers=["authorization", "content-type", "idempotency-key"],
                allow_methods=[apigw.CorsHttpMethod.GET, apigw.CorsHttpMethod.POST,
                               apigw.CorsHttpMethod.PUT, apigw.CorsHttpMethod.OPTIONS],
                allow_credentials=False, max_age=Duration.minutes(5),
            ),
        )
        # Conservative demo-stage throttles; these are best-effort, not cost limits.
        stage_resource = api.default_stage.node.default_child
        stage_resource.add_property_override("DefaultRouteSettings.ThrottlingRateLimit", 10)
        stage_resource.add_property_override("DefaultRouteSettings.ThrottlingBurstLimit", 20)
        # Legacy WhatsApp is not deployed.
        jwt_authorizer = apigw_authorizers.HttpJwtAuthorizer(
            "SpaJwtAuthorizer",
            jwt_issuer=f"https://cognito-idp.{self.region}.amazonaws.com/{user_pool.user_pool_id}",
            jwt_audience=[spa_client.user_pool_client_id],
        )
        if memory_enabled:
            api.add_routes(path="/v1/shops/{shop_id}/preferences",
                           methods=[apigw.HttpMethod.GET, apigw.HttpMethod.PUT],
                           integration=integrations.HttpLambdaIntegration("PreferenceIntegration", web_api),
                           authorizer=jwt_authorizer,
                           authorization_scopes=["novamind-retail-api/inventory.read"])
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
            path="/v1/shops/{shop_id}/questions", methods=[apigw.HttpMethod.POST],
            integration=integrations.HttpLambdaIntegration("RetailQuestionIntegration", web_api), authorizer=jwt_authorizer,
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

        cw.Alarm(self, "DLQNotEmpty", metric=command_dlq.metric_approximate_number_of_messages_visible(period=Duration.minutes(5)),
                 threshold=1, evaluation_periods=1, alarm_name=f"{prefix}-command-dlq-not-empty", alarm_description="Retail command failed: inspect command DLQ")

        CfnOutput(self, "WebsiteUrl", value=website.url)
        CfnOutput(self, "WebsiteBucketName", value=website.bucket.bucket_name)
        CfnOutput(self, "WebsiteDistributionId", value=website.distribution.distribution_id)
        CfnOutput(self, "CognitoUrl", value=hosted_ui.base_url())
        CfnOutput(self, "ApiUrl", value=api.api_endpoint)
        CfnOutput(self, "TableName", value=table.table_name)
        CfnOutput(self, "CommandQueueUrl", value=command_queue.queue_url)
        CfnOutput(self, "CommandDLQUrl", value=command_dlq.queue_url)
        CfnOutput(self, "AgentRuntimeArn", value=agent.arn)
        CfnOutput(self, "GatewayUrl", value=gateway.url)
        CfnOutput(self, "UserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "SpaClientId", value=spa_client.user_pool_client_id)
