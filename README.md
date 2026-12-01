# NovaMind AI — Agentic Retail Business Intelligence Platform

An AWS-native retail portfolio project for inventory, sales analytics and an authorized AI assistant. All demonstration data is synthetic; no real shop or customer data is included.

## Architecture

Browser (planned React/TypeScript) → Cognito → HTTP API → web API Lambda → DynamoDB durable command ledger → Streams publisher → SQS FIFO → dispatcher.

Confirmed stock mutations execute deterministically in DynamoDB transactions. Questions go to Bedrock AgentCore Runtime (Strands) → IAM MCP Gateway → read-only tools Lambda → DynamoDB. The model is not allowed to choose the shop, actor or write authority. Current membership and command lease are checked independently at the tools boundary.

## Status

- Phase 05: 138 local tests passed; membership/RBAC, JWT scopes, command idempotency, confirmation, fenced execution and read-only MCP access implemented locally.
- Phase 06: NovaMind naming and synthetic data generator. Local validation required after this change.
- Remaining: additional intelligent MCP tools, AgentCore Memory, frontend, deployment and live integration tests.
- No cloud deployment has been performed for this derivative. Execution mappings and reconciliation remain disabled. Legacy WhatsApp resources are retained but have no public route or active dispatcher mapping.
- The inherited EU Haiku model configuration is not a deployment-ready selection for us-east-1; verify and configure the approved Bedrock model before deployment.

## Local development (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
uv lock --check
uv pip check
python -m pytest tests -q
python scripts/generate_demo_data.py --end-date 2026-12-01
```

Generator output defaults to `_audit/data/retail-demo/` (ignored local working data). It never invokes AWS and refuses to overwrite an existing dataset. Choose an explicit end date for repeatable 90-day history. See `docs/DEMO_DATA.md` for the data contract. Do not run the upstream WhatsApp setup/evaluation scripts: they use obsolete stack names and interfaces. The cloud seed/import process is a later, separately approved operation.

## Cost and deployment

Target region us-east-1, dev environment, AWS profile novamind. Names use `novamind-retail-<stage>` where supported; AgentCore Runtime requires underscores in place of hyphens. Budget default USD 10 is an alert, not a hard cap. No deploy commands are authorized by this document.

## Upstream and license

Derived from [corner-shop-ai](https://github.com/ozmane1/corner-shop-ai), by Oz builds AI, Part 4 baseline `c9d71fa46fc768d5dacf3c0477e863fbef6226c0`. Original MIT copyright and license notices are retained in `LICENSE`. The original project history, scripts and diagrams are upstream material, not evidence of NovaMind's live validation.
