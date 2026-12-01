"""Part 3 · The agent on Amazon Bedrock AgentCore Runtime (serverless, one isolated microVM per session).

Direct code deploy: build/agent (from scripts/build_agent.py) is zipped to S3 by CDK and started as main.py on Python 3.13.
The runtime role may call only the Nova 2 Lite US inference profile (and its permitted destination models), write its logs and traces.
"""
import os

from aws_cdk import Aws, Stack
from aws_cdk import aws_bedrockagentcore as agentcore
from aws_cdk import aws_iam as iam
from aws_cdk import aws_s3_assets as s3_assets
from constructs import Construct

MODEL_ID = "us.amazon.nova-2-lite-v1:0"
BASE_MODEL = "amazon.nova-2-lite-v1:0"


class AgentRuntime(Construct):
    def __init__(self, scope: Construct, cid: str, *, stage: str, code_dir: str, env: dict | None = None) -> None:
        super().__init__(scope, cid)
        if not os.path.isfile(os.path.join(code_dir, "main.py")):
            raise FileNotFoundError(f"{code_dir}/main.py missing: run `python scripts/build_agent.py` first")
        code = s3_assets.Asset(self, "Code", path=code_dir)          # a folder: CDK zips and uploads it

        role = iam.Role(self, "Role", assumed_by=iam.ServicePrincipal(
            "bedrock-agentcore.amazonaws.com",
            conditions={"StringEquals": {"aws:SourceAccount": Aws.ACCOUNT_ID}}))
        region = Stack.of(self).region
        profile_arn = f"arn:aws:bedrock:{region}:{Aws.ACCOUNT_ID}:inference-profile/{MODEL_ID}"
        model_actions = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
        role.add_to_policy(iam.PolicyStatement(actions=model_actions, resources=[profile_arn]))
        role.add_to_policy(iam.PolicyStatement(
            actions=model_actions,
            resources=[f"arn:aws:bedrock:{destination}::foundation-model/{BASE_MODEL}"
                       for destination in ("us-east-1", "us-east-2", "us-west-2")],
            conditions={"StringEquals": {"bedrock:InferenceProfileArn": profile_arn}}))
        role.add_to_policy(iam.PolicyStatement(
            actions=["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"],
            resources=[f"arn:aws:logs:{region}:{Aws.ACCOUNT_ID}:log-group:/aws/bedrock-agentcore/runtimes/*"]))
        role.add_to_policy(iam.PolicyStatement(
            actions=["logs:DescribeLogGroups", "xray:PutTraceSegments", "xray:PutTelemetryRecords",
                     "cloudwatch:PutMetricData"], resources=["*"]))  # these APIs have no resource-level scoping
        # Only this immutable CDK asset; never other projects' bootstrap objects.
        role.add_to_policy(iam.PolicyStatement(
            actions=["s3:GetObject"],
            resources=[f"arn:{Aws.PARTITION}:s3:::{code.s3_bucket_name}/{code.s3_object_key}"]))

        self.runtime = agentcore.CfnRuntime(
            self, "Runtime",
            agent_runtime_name=f"novamind_retail_{stage}",
            description="NovaMind AI: authorized retail business intelligence",
            role_arn=role.role_arn,
            agent_runtime_artifact=agentcore.CfnRuntime.AgentRuntimeArtifactProperty(
                code_configuration=agentcore.CfnRuntime.CodeConfigurationProperty(
                    code=agentcore.CfnRuntime.CodeProperty(s3=agentcore.CfnRuntime.S3LocationProperty(
                        bucket=code.s3_bucket_name, prefix=code.s3_object_key)),
                    entry_point=["main.py"], runtime="PYTHON_3_13")),
            network_configuration=agentcore.CfnRuntime.NetworkConfigurationProperty(network_mode="PUBLIC"),
            protocol_configuration="HTTP",
            environment_variables={"MODEL_ID": MODEL_ID, "AWS_DEFAULT_REGION": region, **(env or {})},
        )
        self.runtime.node.add_dependency(role)
        self.arn = self.runtime.attr_agent_runtime_arn
        self.role = role
