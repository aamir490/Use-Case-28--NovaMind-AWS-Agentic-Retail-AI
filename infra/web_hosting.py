"""Private static SPA hosting; content publication is a separate approved release step."""
from aws_cdk import RemovalPolicy
from aws_cdk import aws_cloudfront as cf
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_s3 as s3
from constructs import Construct


SPA_REWRITE = """function handler(event) {
    var request = event.request;
    // Only actual SPA paths are rewritten; missing assets stay missing.
    if (request.uri === '/auth/callback') request.uri = '/index.html';
    // The public live website must never serve the local demo dataset.
    if (request.uri === '/demo-data.json') {
        return {statusCode: 404, statusDescription: 'Not Found'};
    }
    return request;
}"""


class RetailWebHosting(Construct):
    def __init__(self, scope: Construct, cid: str, *, prod: bool):
        super().__init__(scope, cid)
        # CDK-generated globally unique bucket name; no website endpoint or ACLs.
        self.bucket = s3.Bucket(
            self, "Assets", block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            enforce_ssl=True, removal_policy=RemovalPolicy.RETAIN if prod else RemovalPolicy.DESTROY,
        )
        rewrite = cf.Function(self, "SpaRoutes", code=cf.FunctionCode.from_inline(SPA_REWRITE))
        origin = origins.S3BucketOrigin.with_origin_access_control(self.bucket)
        security = cf.ResponseHeadersPolicy.SECURITY_HEADERS
        self.distribution = cf.Distribution(
            self, "Distribution", default_root_object="index.html",
            comment="NovaMind AI retail website",
            default_behavior=cf.BehaviorOptions(
                origin=origin, viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                allowed_methods=cf.AllowedMethods.ALLOW_GET_HEAD,
                cache_policy=cf.CachePolicy.CACHING_DISABLED,
                response_headers_policy=security, compress=True,
                function_associations=[cf.FunctionAssociation(
                    function=rewrite, event_type=cf.FunctionEventType.VIEWER_REQUEST)],
            ),
            additional_behaviors={"assets/*": cf.BehaviorOptions(
                origin=origin, viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                allowed_methods=cf.AllowedMethods.ALLOW_GET_HEAD,
                cache_policy=cf.CachePolicy.CACHING_OPTIMIZED,
                response_headers_policy=security, compress=True,
            )},
        )
        self.url = f"https://{self.distribution.distribution_domain_name}"
