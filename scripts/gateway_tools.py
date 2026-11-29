#!/usr/bin/env python3
"""Talk to the AgentCore Gateway like the agent does: MCP JSON-RPC over HTTPS, signed with SigV4 (IAM auth).

    AWS_PROFILE=... AWS_DEFAULT_REGION=eu-central-1 python scripts/gateway_tools.py list
    ... python scripts/gateway_tools.py call get_stock '{"shop_id": "lab-01", "message_id": "cli", "products": ["milk"]}'
"""
import json
import sys
import urllib.request

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest


def rpc(url: str, method: str, params: dict | None = None) -> dict:
    s = boto3.Session()
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    req = AWSRequest(method="POST", url=url, data=body, headers={"Content-Type": "application/json",
                                                                 "Accept": "application/json, text/event-stream"})
    SigV4Auth(s.get_credentials(), "bedrock-agentcore", s.region_name).add_auth(req)
    with urllib.request.urlopen(urllib.request.Request(url, data=body.encode(), headers=dict(req.headers), method="POST"), timeout=30) as r:
        return json.loads(r.read())


def main():
    out = {o["OutputKey"]: o["OutputValue"] for o in
           boto3.client("cloudformation").describe_stacks(StackName="CornerShop-dev")["Stacks"][0]["Outputs"]}
    if sys.argv[1] == "list":
        for t in rpc(out["GatewayUrl"], "tools/list")["result"]["tools"]:
            print(f"{t['name']:32} {t['description'][:70]}")
    else:
        res = rpc(out["GatewayUrl"], "tools/call", {"name": f"shop-tools___{sys.argv[2]}", "arguments": json.loads(sys.argv[3])})
        print(json.dumps(res.get("result", res), indent=1)[:1500])


if __name__ == "__main__":
    main()
