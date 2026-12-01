"""Minimal SPA session endpoint behind the Cognito JWT authorizer."""


def session(event, context):
    """Expose only the authenticated subject; API Gateway validates scopes first."""
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    if claims.get("token_use") != "access" or not claims.get("sub"):
        return {"statusCode": 401, "body": '{"message":"access token required"}'}
    return {"statusCode": 200, "body": '{"sub":"' + claims["sub"] + '"}'}
