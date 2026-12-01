"""Part 4 · AgentCore Gateway: the tools Lambda becomes MCP tools the agent can discover and call.

Inbound: AWS_IAM (SigV4). Only principals allowed bedrock-agentcore:InvokeGateway on this gateway (the agent's role)
can list or call tools. Outbound: the gateway's own role may invoke the tools Lambda, nothing else.
shop_id / message_id / at are in every schema but are overwritten by the agent's code before each call.
"""
from aws_cdk import Aws, Stack
from aws_cdk import aws_bedrockagentcore as agentcore
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from constructs import Construct

S = agentcore.CfnGatewayTarget.SchemaDefinitionProperty
SYSTEM = {"shop_id": S(type="string", description="Set by the system. Leave empty."),
          "message_id": S(type="string", description="Set by the system. Leave empty."),
          "at": S(type="string", description="Set by the system. Leave empty.")}
ITEMS = S(type="array", description="Products and quantities from the owner's message",
          items=S(type="object", required=["product", "quantity"], properties={
              "product": S(type="string", description="product name, singular, lowercase, as the owner calls it"),
              "quantity": S(type="number", description="how many")}))


def tool(name, description, props=None, required=None):
    return agentcore.CfnGatewayTarget.ToolDefinitionProperty(
        name=name, description=description,
        input_schema=S(type="object", properties={**SYSTEM, **(props or {})}, required=required or []))


TOOLS = [
    tool("record_sale", "Record products the owner SOLD. Lowers their stock. Call once per message with all items.",
         {"items": ITEMS}, ["items"]),
    tool("record_restock", "Record products that CAME IN (delivery, supplier). Raises their stock.", {"items": ITEMS}, ["items"]),
    tool("set_stock", "The owner COUNTED a product: set its stock to exactly this number.",
         {"product": S(type="string", description="product name, singular, lowercase"),
          "quantity": S(type="number", description="the counted quantity")}, ["product", "quantity"]),
    tool("get_stock", "Current stock. Give product names to check only those, or none for every product.",
         {"products": S(type="array", items=S(type="string"), description="product names, optional")}),
    tool("sales_today", "Everything sold today (shop time), per product."),
]


RETAIL_SYSTEM = {name: S(type="string", description="Set by the trusted runtime. Leave empty.")
                 for name in ("shop_id", "command_id", "lease_epoch", "execution_token")}


def retail_tool(name, description, props, required=None):
    return agentcore.CfnGatewayTarget.ToolDefinitionProperty(
        name=name, description=description,
        input_schema=S(type="object", properties={**RETAIL_SYSTEM, **props}, required=required or []))


RETAIL_TOOLS = [
    retail_tool("find_products", "Search the current shop catalog by SKU, name, alias or category; returns candidates, never guesses.",
                {"query": S(type="string", description="Search phrase, SKU or category")}, ["query"]),
    retail_tool("get_reorder_insights", "Read-only reorder suggestions using the last 14 complete days of recorded sales, current stock and threshold; optionally select one SKU.",
                {"sku": S(type="string", description="Optional exact SKU")}),
    retail_tool("get_inventory", "Read current inventory; optionally select one exact SKU.",
                {"sku": S(type="string", description="Optional SKU")}),
    retail_tool("get_sales_summary", "Read daily sales totals in INR paise, up to 31 days.",
                {"from_date": S(type="string", description="ISO date YYYY-MM-DD"),
                 "to_date": S(type="string", description="ISO date YYYY-MM-DD"),
                 "sku": S(type="string", description="Optional exact SKU")}, ["from_date", "to_date"]),
]


class ShopToolsGateway(Construct):
    def __init__(self, scope: Construct, cid: str, *, stage: str, tools_fn: lambda_.IFunction) -> None:
        super().__init__(scope, cid)
        region = Stack.of(self).region
        role = iam.Role(self, "Role", assumed_by=iam.ServicePrincipal(
            "bedrock-agentcore.amazonaws.com", conditions={
                "StringEquals": {"aws:SourceAccount": Aws.ACCOUNT_ID},
                "ArnLike": {"aws:SourceArn": (
                    f"arn:{Aws.PARTITION}:bedrock-agentcore:{region}:{Aws.ACCOUNT_ID}:"
                    f"gateway/novamind-retail-{stage}-gateway-*")},
            }))
        tools_fn.grant_invoke(role)
        self.gateway = agentcore.CfnGateway(
            self, "Gateway", name=f"novamind-retail-{stage}-gateway", role_arn=role.role_arn,
            authorizer_type="AWS_IAM", protocol_type="MCP",
            description="NovaMind retail: authorized read-only inventory and sales over MCP")
        self.gateway.node.add_dependency(role)
        target = agentcore.CfnGatewayTarget(
            self, "ShopTools", gateway_identifier=self.gateway.attr_gateway_identifier, name="shop-tools",
            description="Stock and sales of one shop",
            target_configuration=agentcore.CfnGatewayTarget.TargetConfigurationProperty(
                mcp=agentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                    lambda_=agentcore.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                        lambda_arn=tools_fn.function_arn,
                        tool_schema=agentcore.CfnGatewayTarget.ToolSchemaProperty(inline_payload=RETAIL_TOOLS)))),
            credential_provider_configurations=[agentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                credential_provider_type="GATEWAY_IAM_ROLE")])
        target.node.add_dependency(role)
        self.arn = self.gateway.attr_gateway_arn
        self.url = self.gateway.attr_gateway_url

    def allow(self, grantee: iam.IGrantable) -> None:
        grantee.grant_principal.add_to_principal_policy(iam.PolicyStatement(
            actions=["bedrock-agentcore:InvokeGateway"], resources=[self.arn]))
