# NovaMind AI — Phase 09B web hosting

## Design
- CloudFront HTTPS distribution with private S3 REST origin, SigV4 Origin Access Control, blocked public access and S3 encryption.
- Static GET/HEAD only; CloudFront default behavior does not cache HTML, hashed assets are cached. Only `/auth/callback` is rewritten to `index.html`; missing assets are not converted into successful HTML responses.
- Browser calls the regional HTTP API directly with Cognito access tokens. CORS allows the exact CloudFront HTTPS origin and localhost:5173 in dev only. No credentialed cross-origin cookies.
- Cognito public authorization-code/PKCE client accepts the CloudFront callback and logout URL; localhost is dev only. Existing membership and confirmation checks remain unchanged.
- Execution mappings and Memory feature flag retain their existing disabled defaults. No infrastructure deployment or S3 content upload is performed in Phase 09B.

## Later, after approved dev stack deployment
1. Review actual CDK outputs and save them as a local JSON file in the CDK `--outputs-file` format. Confirm the target account, region and stack. Model availability, Cognito domain uniqueness and all release gates must pass before deployment.
2. Run `python scripts/build_live_frontend.py --outputs <reviewed-outputs.json>`. This invokes the existing frontend build, sets live-mode public configuration for the child process and produces a separate `_audit/builds/live-frontend-*` directory. It removes the copied demo JSON and rejects unexpected files. The local demo build remains untouched.
3. Review the artifact and separately approve publishing to the output bucket. Publish hashed assets first, then the logo and index.html. Do not publish `.env`, source maps, demo-data.json, backups, credentials or source files. Verify HTTPS, callback, CORS, authenticated routes, rejection of unsigned requests, and mobile UX. Do not use a bucket website endpoint.
4. No real customer data. Seed synthetic data and actual Cognito membership bindings only through separately approved dev provisioning. Access to the public introduction does not grant access to a live shop.

## Cost and cleanup
CloudFront and S3 are billable according to usage; budget alerts are not a hard cap. Dev bucket must be emptied explicitly after backup before stack removal (no auto-delete custom resource). Prod bucket is retained. CloudFront-managed distribution IDs and S3-generated names remain provider-generated. Revalidate live URLs after redeployment.

## Limits
The build helper targets the agreed dev stack in us-east-1 only. No deployment, browser OAuth flow, or real CloudFront request has been validated in this local phase. Existing public-domain profile links are user-supplied; verify them before publishing.
