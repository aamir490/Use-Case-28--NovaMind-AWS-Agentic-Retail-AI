"""Sign MCP requests to AgentCore Gateway with the caller's IAM credentials (SigV4), for the AWS_IAM authorizer."""
import boto3
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest


class GatewaySigV4(httpx.Auth):
    requires_request_body = True

    def __init__(self, region: str, session: boto3.Session | None = None, service: str = "bedrock-agentcore"):
        self.session, self.region, self.service = session or boto3.Session(), region, service

    def auth_flow(self, request):
        creds = self.session.get_credentials().get_frozen_credentials()
        aws = AWSRequest(method=request.method, url=str(request.url), data=request.content or b"",
                         headers={"Content-Type": request.headers.get("content-type", "application/json")})
        SigV4Auth(creds, self.service, self.region).add_auth(aws)
        for k, v in aws.headers.items():
            request.headers[k] = v
        yield request
