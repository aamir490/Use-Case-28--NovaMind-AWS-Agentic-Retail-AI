"""Local hosting security and live build contract checks."""
import pytest
from test_stack import tpl  # reuse dev/prod synthesized fixture
from scripts.build_live_frontend import live_env, verify_release


def test_private_s3_cloudfront_oac(tpl):
    _, t = tpl
    t.has_resource_properties("AWS::S3::Bucket", {"PublicAccessBlockConfiguration": {
        "BlockPublicAcls": True, "BlockPublicPolicy": True, "IgnorePublicAcls": True, "RestrictPublicBuckets": True}})
    t.has_resource_properties("AWS::CloudFront::OriginAccessControl", {"OriginAccessControlConfig": {
        "OriginAccessControlOriginType": "s3", "SigningBehavior": "always", "SigningProtocol": "sigv4"}})
    dist = next(iter(t.find_resources("AWS::CloudFront::Distribution").values()))["Properties"]["DistributionConfig"]
    assert dist["DefaultRootObject"] == "index.html"
    assert any("OriginAccessControlId" in o for o in dist["Origins"])
    assert dist["DefaultCacheBehavior"]["ViewerProtocolPolicy"] == "redirect-to-https"
    assert set(dist["DefaultCacheBehavior"]["AllowedMethods"]) == {"GET", "HEAD"}
    assert dist["DefaultCacheBehavior"]["FunctionAssociations"][0]["EventType"] == "viewer-request"
    assert not dist.get("CustomErrorResponses")
    assert any("/auth/callback" in str(r) and "/demo-data.json" in str(r)
               for r in t.find_resources("AWS::CloudFront::Function").values())


def test_hosted_oauth_and_cors_are_exact_origins(tpl):
    stage, t = tpl
    client = next(iter(t.find_resources("AWS::Cognito::UserPoolClient").values()))["Properties"]
    api = next(iter(t.find_resources("AWS::ApiGatewayV2::Api").values()))["Properties"]
    cors = api["CorsConfiguration"]
    assert "*" not in cors["AllowOrigins"]
    assert set(cors["AllowMethods"]) == {"GET", "POST", "PUT", "OPTIONS"}
    assert {v.lower() for v in cors["AllowHeaders"]} == {"authorization", "content-type", "idempotency-key"}
    assert not cors.get("AllowCredentials", False)
    dist_id = next(iter(t.find_resources("AWS::CloudFront::Distribution")))
    for name, values in [("callback", client["CallbackURLs"]), ("logout", client["LogoutURLs"]), ("cors", cors["AllowOrigins"])]:
        assert len(values) == (2 if stage == "dev" else 1), name
        assert any(dist_id in str(v) and "https://" in str(v) for v in values), name
        assert not any("*" in str(v) for v in values), name
        assert any("localhost" in str(v) for v in values) == (stage == "dev"), name
    assert any("/auth/callback" in str(v) and dist_id in str(v) for v in client["CallbackURLs"])


def test_live_config_and_release_exclude_demo(tmp_path):
    outputs = {"ApiUrl": "https://abc123.execute-api.us-east-1.amazonaws.com", "CognitoUrl": "https://demo.auth.us-east-1.amazoncognito.com",
               "SpaClientId": "abc123", "WebsiteUrl": "https://abc123.cloudfront.net"}
    env, site = live_env(outputs)
    assert env["VITE_MODE"] == "live" and site == outputs["WebsiteUrl"]
    with pytest.raises(ValueError):
        live_env({**outputs, "ApiUrl": "https://example.com"})
    (tmp_path / "index.html").write_text("index")
    (tmp_path / "novamind-logo.png").write_bytes(b"logo")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-abc.js").write_text("live")
    (tmp_path / "demo-data.json").write_text("demo")
    verify_release(tmp_path)
    assert not (tmp_path / "demo-data.json").exists()
    (tmp_path / ".env").write_text("unexpected")
    with pytest.raises(ValueError):
        verify_release(tmp_path)
