<div align="center">

<img src="novamind-logo.png" alt="NovaMind AI logo" width="150" />

# NovaMind AI
### AWS-Powered Agentic Retail Business Intelligence Platform

**Natural-language retail intelligence with governed, human-approved operations.**

**Built By Aamir**

[GitHub](https://github.com/REPLACE_WITH_VERIFIED_GITHUB) · [LinkedIn](https://www.linkedin.com/in/REPLACE_WITH_VERIFIED_LINKEDIN)

[![AWS](https://img.shields.io/badge/AWS-Cloud-232F3E?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![Amazon Bedrock](https://img.shields.io/badge/Amazon_Bedrock-Generative_AI-232F3E?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/bedrock/)
[![AgentCore](https://img.shields.io/badge/Amazon_AgentCore-Runtime_%7C_Gateway_%7C_Memory-6B4FBB?style=for-the-badge)](https://aws.amazon.com/bedrock/agentcore/)
[![Strands](https://img.shields.io/badge/Strands_Agents-1.68.0-5B6ABF?style=for-the-badge)](https://strandsagents.com/)
[![MCP](https://img.shields.io/badge/MCP-2.3.0-277A78?style=for-the-badge)](https://modelcontextprotocol.io/)
[![Amazon Nova](https://img.shields.io/badge/Amazon_Nova-2_Lite-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/ai/generative-ai/nova/)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=20232A)](https://react.dev/)
[![DynamoDB](https://img.shields.io/badge/Amazon_DynamoDB-Database-4053D6?style=for-the-badge&logo=amazondynamodb&logoColor=white)](https://aws.amazon.com/dynamodb/)
[![Lambda](https://img.shields.io/badge/AWS_Lambda-Serverless-FF9900?style=for-the-badge&logo=awslambda&logoColor=white)](https://aws.amazon.com/lambda/)
[![CDK](https://img.shields.io/badge/AWS_CDK-Infrastructure_as_Code-232F3E?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/cdk/)
[![Serverless](https://img.shields.io/badge/Serverless-Event_Driven-5B6ABF?style=for-the-badge)](#aws-architecture)
[![Human in the Loop](https://img.shields.io/badge/Human--in--the--Loop-Governed_Actions-138A72?style=for-the-badge)](#human-approved-inventory-transaction)
[![MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

[![Stars](https://img.shields.io/github/stars/REPLACE_WITH_VERIFIED_GITHUB/NovaMind-AWS-Agentic-Retail-AI?style=social)](https://github.com/REPLACE_WITH_VERIFIED_GITHUB/NovaMind-AWS-Agentic-Retail-AI/stargazers)
[![Forks](https://img.shields.io/github/forks/REPLACE_WITH_VERIFIED_GITHUB/NovaMind-AWS-Agentic-Retail-AI?style=social)](https://github.com/REPLACE_WITH_VERIFIED_GITHUB/NovaMind-AWS-Agentic-Retail-AI/network/members)
[![License](https://img.shields.io/github/license/REPLACE_WITH_VERIFIED_GITHUB/NovaMind-AWS-Agentic-Retail-AI?style=flat-square)](LICENSE)

[Overview](#why-i-built-novamind-ai) · [Features](#what-i-built) · [Architecture](#aws-architecture) · [Workflows](#end-to-end-workflows) · [Engineering Journey](#engineering-challenges) · [Technology](#technology-stack) · [Screenshots](#project-screenshots) · [Verification](#deployment-and-verification-evidence) · [Setup](#local-development)

</div>

> **Profile links:** the developer's GitHub and LinkedIn URLs were not available in the supplied project evidence. Replace the clearly marked placeholders before publishing. Repository badges also require the final GitHub owner/repository to exist.

## Project at a glance

NovaMind AI is a portfolio implementation of a retail intelligence and governed inventory platform. I adapted an existing MIT-licensed shop agent into an authenticated, multi-shop web application and extended its AWS infrastructure, agent integration and operational controls. My goal was to demonstrate the engineering around an AI agent, not simply connect a model to a chat interface.

| Project dimension | What I implemented or verified |
|---|---|
| Business problem | Sales visibility, product availability and inventory replenishment |
| User experience | Retail dashboard, natural-language Copilot, preferences and transaction review |
| AI execution | Strands Agents SDK hosted on AgentCore Runtime with Amazon Nova 2 Lite |
| Business tool boundary | IAM-authenticated MCP Gateway exposing four read-only tools |
| Operational safety | Explicit confirmation and deterministic inventory updates |
| Infrastructure | AWS CDK and event-driven serverless services |
| Validation | 208 historical backend test passes, 31/31 infrastructure security checks and 8 technology audit checks |
| Dataset | Synthetic retail demonstration data, not real customer or merchant records |

> The central design principle is simple: **AI can help a business owner understand the data, but the model is not the authority that changes business records.**

## Why I built NovaMind AI

I built NovaMind AI to explore how a shop owner could ask practical questions about sales and stock without learning a complex dashboard or manually scanning large transaction histories. Owners need to spot low-stock and unavailable products, understand recorded sales, and make replenishment decisions while keeping business records trustworthy. A conversational assistant can help, but letting a language model directly change inventory creates unacceptable ambiguity around authorization, duplicate actions, and financial correctness.

My objective was to build an AWS-native retail intelligence platform that combines natural-language analysis with explicit operational controls. This is more than a chatbot: it retrieves shop-scoped records through authorized tools, runs deterministic analytics, tracks asynchronous work, and routes inventory changes through a reviewed proposal and a deterministic transaction path.

### The retail problem I wanted to solve

Imagine a shop owner opening the store in the morning. Before placing a replenishment order, the owner needs to understand yesterday's sales, check which products are unavailable, and decide whether existing stock is sufficient. Those answers may require several searches, filters and reports. A dashboard is valuable for exploring numbers, but it does not always translate those numbers into an immediate operational decision.

I designed NovaMind to complement the dashboard with a conversational interface. The owner can ask for a date-range sales summary, search for a product using its name instead of a SKU, or request a stock-based replenishment analysis. Behind the conversation, the system retrieves records belonging to the authorized shop and applies defined business rules. It does not assume that the language model knows the store's current inventory.

A second problem is trust. An attractive response is not useful if the currency is wrong, the date range is ambiguous, or the agent acts on another shop's data. I therefore treated authorization, financial representation and confirmation as application engineering responsibilities rather than relying on the model to enforce them.

## What I built

The application brings together a React and TypeScript workspace, authenticated shop APIs, an asynchronous command ledger, read-only AgentCore MCP tools, and a separate human-approved transaction pipeline. The Copilot can answer sales, product and inventory questions from retrieved data; it does not have a write-enabled MCP tool. Product availability and replenishment insights use recorded catalog, stock and sales data, with missing or truncated evidence surfaced to the user.

Preferences can personalize answer language and level of detail. Supported preference languages are English, Hindi and Marathi. Memory is optional, uses seven-day event retention, and stores presentation preferences rather than authoritative business facts or chat history. Inventory actions require a server-generated proposal and explicit confirmation before deterministic processing.

### Example business journeys

| Business question or action | How NovaMind supports it | Operational boundary |
|---|---|---|
| How much did my store sell last week? | Retrieve recorded sales for a defined date window and render totals and daily figures. | Reports describe recorded transactions, not predictions. |
| Which cooking oil products are available? | Discover catalog candidates and retrieve current stock quantities. | Product variants and incomplete matches must be handled explicitly. |
| Which products need replenishment? | Compare inventory, reorder levels and recent recorded demand. | Suggestions are bounded heuristics, not automatically placed purchase orders. |
| Can I receive my answer in Hindi? | Load validated presentation preferences for the selected user and shop. | Deterministic financial reports currently remain in English. |
| Record a sale or restock. | Prepare an exact proposal, review it and explicitly confirm before processing. | The AI's MCP tools cannot write inventory records. |

These journeys illustrate why I combined business dashboards with an agent instead of replacing the entire application with chat. The dashboard provides structured navigation, the Copilot provides flexible read access, and the transaction screen provides a separate controlled path for operational changes.

<!-- BEGIN NOVAMIND DECISION INTELLIGENCE V1.1 -->
## 🧠 Agentic Decision Intelligence — Live AWS Validation

NovaMind goes beyond displaying inventory and sales records. Its retail copilot interprets a natural-language purchasing objective, gathers authorized business evidence via MCP tools, proposes a structured restocking allocation and validates the decision before returning it to the retailer.

### From business question to validated recommendation

```mermaid
flowchart TD
    A[Retailer: purchasing objective and unit limit] --> B[Strands Agent and Amazon Bedrock]
    B --> C[AgentCore Gateway and authorized MCP tools]
    C --> D[Inventory, reorder levels and recorded sales]
    D --> B
    B --> E[Structured product and quantity proposal]
    E --> F[Deterministic evidence and constraint validation]
    F -->|Valid| G[Evidence-grounded recommendation]
    F -->|Repairable proposal error| H[One bounded correction attempt]
    H --> I[Revalidate with the same safeguards]
    I -->|Valid| G
    F -->|Invalid evidence or non-repairable error| J[Safe failure]
    I -->|Invalid| J
```

The correction path is implemented in the agent and covered by local tests. It is not an unrestricted retry loop: invalid evidence is rejected rather than repaired, and a corrected proposal must pass the same validation rules.

### Live demonstration — constrained purchasing across five products

**Business challenge:** “I can restock only 30 units today. Analyze my current inventory, recent sales demand and out-of-stock products. Select the five most critical products, distribute the 30 units among them and explain why you prioritized each product. Use actual shop data and do not invent missing information.”

The AWS-deployed AgentCore Runtime V7 returned the following recommendation on **3 December 2026** using the project's demo shop dataset. The user did not specify any product names.

| Product | Existing stock | Reorder level | Recorded sales (14-day window) | Recommended allocation | Stock after hypothetical purchase |
|---|---:|---:|---|---:|---:|
| Shaving cream 70 g | 1 | 14 | 19 (6/14 days recorded) | 13 | 14 |
| Soybean oil 1 L | 0 | 5 | Unavailable (0/14 days recorded) | 5 | 5 |
| Multigrain bread 400 g | 0 | 8 | 12 (4/14 days recorded) | 5 | 5 |
| Rava 500 g | 2 | 13 | 19 (5/14 days recorded) | 4 | 6 |
| Curd 400 g | 2 | 10 | 15 (4/14 days recorded) | 3 | 5 |
| **Total** | **5** | **50** | — | **30** | **35** |

- **45 units** of suggested replenishment across the five selected products, reduced to the permitted **30 inventory units**.
- Exactly five products selected; all allocations stayed within their individual suggested replenishment quantities.
- Both selected out-of-stock products would become available again if the recommendation were followed.
- Missing soybean oil sales evidence was explicitly identified as unavailable, not invented or treated as zero demand.
- Demand window: 19 November to 2 December 2026. The UI reported a completed command in 14 seconds for this individual run (not a latency benchmark).
- Recommendation only: no purchase was executed and no inventory mutation was performed.

![Live AWS AgentCore V7 retail copilot — completed 30-unit restocking recommendation](docs/agentic-decision-live-v7.webp)

### Observed improvement and validation results

| Live scenario | Runtime | Observed outcome |
|---|---|---|
| 10 units across named products | V5 | Returned full replenishment reports rather than a constrained allocation |
| 10 units across named products | V6 | Allocated 7 shaving cream + 3 bread = 10 units; did not explain the exclusion of soybean oil |
| 30 units across five products | V6 | Failed twice with `AI_RESPONSE_INCOMPLETE` |
| 30 units across five products | V7 | **Completed: five products and exactly 30 units** |
| At most 17 units across four products | V7 | Failed with `AI_RESPONSE_INCOMPLETE`; root cause not established |

**Engineering verification:** 228 local regression tests passed (one dependency deprecation warning); CloudFormation stack `UPDATE_COMPLETE`; AgentCore Runtime V7 and DEFAULT endpoint `READY`, with live version 7 verified. The V7 change set updated the runtime code artifact and its corresponding S3 asset permission while preserving the reviewed infrastructure configuration. The live demo screenshot does not establish whether a correction attempt was actually triggered; the bounded correction behavior was verified by local tests.

### Why this is decision intelligence, not just data retrieval

A database query returns stock counts and sales records. NovaMind accepts a business objective and uses those records to propose a purchasing decision, subject to deterministic checks on eligible SKUs, product count, integer quantities, per-product ceilings and the shared allocation constraint. MCP supplies the evidence; the model proposes the decision; Python validates it. A conventional optimization algorithm could also solve the allocation problem: the agentic value here is the natural-language interface, tool-mediated evidence gathering and validated proposal workflow.

**Known limitations:** This is a portfolio implementation, not a production-certified purchasing optimizer. The candidate set can be incomplete or truncated; the selected allocation is not proven globally optimal, and explanations of relative priorities can be improved. Some valid business requests may still return a safe failure, including the observed 17-unit scenario. The current allocation pilot can require an exact feasible target even when the user phrases the quantity as a maximum. General reliability, live correction traces and production-scale performance have not been established. All recommendations require retailer judgment before execution.
<!-- END NOVAMIND DECISION INTELLIGENCE V1.1 -->


### Agentic Decision Intelligence Architecture

<p align="center">
  <img src="docs/agentic-decision-architecture.webp"
       alt="NovaMind Agentic Decision Intelligence Architecture"
       width="800"/>
</p>

The decision workflow combines LLM-driven reasoning,
MCP evidence gathering, deterministic validation and
bounded self-correction to generate evidence-grounded
business recommendations.

## Key features

| Feature | Business value | Implementation |
|---|---|---|
| NovaMind Copilot 2.0 | Ask retail questions in natural language and receive data-grounded answers | Strands Agent on AgentCore Runtime, Amazon Nova 2 Lite |
| Sales analytics | Review recorded sales for a selected date range and product | Read-only MCP tool, deterministic DynamoDB aggregation |
| Inventory intelligence | Inspect current stock and health signals | `get_inventory`, catalog and analytics logic |
| Product discovery | Search product names, aliases, categories and SKUs | `find_products` MCP tool |
| Replenishment recommendations | Compare stock and thresholds with recent recorded demand | `get_reorder_insights`; heuristic, not a forecast or purchase order |
| Multi-tool MCP orchestration | Let the agent select among authorized retail reads | MCP Client, AgentCore Gateway, four registered tools |
| Shop-specific RBAC | Restrict access to shops where the authenticated user has membership | Cognito JWT, backend membership checks, trusted command context |
| Preference personalization | Adapt response language and detail | Optional AgentCore Memory; `en`, `hi`, `mr`; seven-day event expiry |
| Asynchronous commands | Track question and transaction work without holding the API request open | DynamoDB ledger, Streams, Lambda, SQS FIFO, dispatcher |
| Human-approved transactions | Review the proposed stock change before execution | Server proposal, explicit owner confirmation, deterministic transaction |
| Financial accuracy guardrails | Keep displayed currency tied to tool evidence and integer paise | `agent/financial_evidence.py`, structured result checks |
| Idempotency and recovery | Avoid duplicate processing and recover command status | Idempotency keys, leases/fencing, reconciliation, queue retry and DLQ |
| Secure sign-in | Authenticate browser sessions and protect API routes | Cognito managed login, authorization-code flow with PKCE, JWT authorizer |

**Implemented vs. verified:** source and tests cover the feature contracts, while deployment audits verify selected live AWS resources. Live Editor/Viewer authorization and cross-user Memory isolation were not independently verified. See [testing and limitations](#testing-and-known-limitations).

## AWS architecture

The following is the supplied **high-level conceptual architecture**. It illustrates service roles; it is not a live traffic trace.

![NovaMind AI high-level conceptual AWS architecture](Aws_Resource_Pic/NovaMind-AI-Retail-AWS-Architecture.png)

### Deployed layers

1. **Presentation:** React 19 and TypeScript 5.9 SPA, delivered over HTTPS through CloudFront from a private S3 origin using Origin Access Control.
2. **Authentication:** Cognito authorization-code OAuth flow with PKCE; API authorization uses JWTs and backend membership/role checks.
3. **API:** API Gateway HTTP API routes to Lambda handlers for authentication context, questions, preferences, inventory, sales and commands.
4. **Event processing:** command records in DynamoDB flow through Streams to a publisher Lambda, an SQS FIFO queue and a dispatcher Lambda. Event source mappings and scheduled reconciliation can be controlled by deployment configuration; verify current status before enabling.
5. **Agent runtime:** AgentCore Runtime V5 runs Python 3.13 code using Strands Agents SDK 1.68.0 and the Amazon Nova 2 Lite US inference profile.
6. **MCP integration:** the runtime's MCP client signs requests with IAM SigV4 to an AgentCore Gateway. The Gateway exposes four read-only business tools through the tools Lambda.
7. **Data:** DynamoDB stores shop-scoped catalog, inventory, sales and command records. Aggregates and currency formatting are computed deterministically in application code.
8. **Personalization:** the dev AgentCore Memory instance stores optional presentation preference events with seven-day expiry and no extraction strategies.
9. **Governance:** the model can request reads; stock mutation requires a human-confirmed proposal and deterministic transaction processing.
10. **Operations and IaC:** AWS CDK synthesizes CloudFormation resources. IAM boundaries, CloudWatch logs, EventBridge reconciliation, SQS retry and a DLQ support operations. Some mappings/schedules are intentionally configurable and have been observed disabled in deployment verification.

## End-to-end workflows

### AI business question flow

```mermaid
sequenceDiagram
    actor User
    participant API as API Gateway HTTP API
    participant Web as Web API Lambda
    participant DB as DynamoDB command ledger
    participant Stream as DynamoDB Streams
    participant Pub as Publisher Lambda
    participant Queue as SQS FIFO
    participant Disp as Dispatcher Lambda
    participant Runtime as AgentCore Runtime
    participant Agent as Strands Agent / Nova 2 Lite
    participant GW as AgentCore Gateway (MCP)
    participant Tool as Tools Lambda
    User->>API: Submit shop-scoped question (JWT)
    API->>Web: Authorize membership and create command
    Web->>DB: Persist queued command
    DB-->>Stream: New command event
    Stream->>Pub: Publish eligible command
    Pub->>Queue: Send FIFO message
    Queue->>Disp: Deliver command
    Disp->>Runtime: Invoke with trusted shop and lease context
    Runtime->>Agent: Run natural-language request
    Agent->>GW: Discover/call authorized read tool
    GW->>Tool: Invoke tool Lambda
    Tool->>DB: Verify scope and read retail data
    DB-->>Tool: Scoped records
    Tool-->>Agent: Structured evidence
    Agent-->>Runtime: Grounded response
    Runtime-->>Disp: Answer
    Disp->>DB: Persist result and command state
    User->>API: Poll command status
    API-->>User: Completed result
```

### Human-approved inventory transaction

```mermaid
sequenceDiagram
    actor Owner
    participant API as API Gateway / Web API Lambda
    participant DB as DynamoDB command ledger
    participant Queue as Streams -> Publisher -> SQS FIFO
    participant Disp as Dispatcher Lambda
    Owner->>API: Prepare requested inventory change
    API->>DB: Validate membership and create server-generated proposal
    API-->>Owner: Return exact proposal for review
    Owner->>API: Explicitly confirm proposal
    API->>DB: Validate ownership, expiry, status and idempotency
    DB-->>Queue: Confirmed command enters asynchronous pipeline
    Queue->>Disp: Deliver command with lease/fencing context
    Disp->>DB: Apply deterministic conditional transaction
    DB-->>Disp: Atomic result
    Disp->>DB: Record terminal command state
    API-->>Owner: Read command status/result
```

The confirmed mutation path does not invoke the AI agent. The AI may explain data, but deterministic backend code validates and applies the confirmed transaction.

### The command lifecycle and why it matters

A browser request and the underlying AWS operation do not have the same lifetime. I designed questions and approved movements around a durable command record, so a slow model response or an interrupted browser session does not automatically become a new transaction.

| Lifecycle concept | Responsibility |
|---|---|
| Accepted command | Persist the request and associate it with the authorized shop and actor. |
| Awaiting confirmation | Hold a proposed inventory change until the user explicitly approves it. |
| Processing | Give a worker an execution lease and protect state transitions from stale workers. |
| Completed or failed | Persist the terminal outcome so the frontend can retrieve it. |
| Status recovery | Resume checking the original command rather than automatically creating a replacement. |

The exact allowed transitions and lease conditions are enforced by the implementation. The UI's Stop action pauses waiting; it is not a cancellation API. I do not equate repeated status checks with a full live duplicate-delivery or mutation-replay test.

### Preference memory flow

The authenticated preferences endpoint validates the supported language and detail enums, scopes Memory events with derived actor/shop identifiers, and records a complete preference snapshot. The dispatcher loads preferences for the current authorized shop and injects only fixed, validated prompt fragments into a question request. Memory access is optional and failure is best-effort. Seven-day event expiry is not immediate erasure; previous events remain until expiry. Cross-user isolation and full lifecycle behavior were not live-tested in the supplied security audit.

### Failure and recovery flow

The command ledger holds durable status. Dispatch uses execution leases and epochs to fence stale workers; idempotency keys and conditional transactional updates guard retries. FIFO delivery retries failed batches, and the queue has a dead-letter queue. A reconciliation Lambda can recover eligible command publication/state, subject to its configured schedule. The frontend polls status and provides a way to resume checking. Stopping or timing out browser polling only stops the browser's status requests; it does not cancel a command already accepted by AWS.

## Why these technologies

### Amazon Bedrock AgentCore

I use **Runtime** to host the isolated agent invocation, **Gateway** as the IAM-authenticated MCP boundary between the agent and read-only retail tools, and **Memory** for optional short-lived presentation preferences. Runtime V5, a READY Gateway and an ACTIVE dev Memory resource were observed in the technology audit. Memory has seven-day event retention and no strategies configured.

### Model Context Protocol

MCP gives the agent a standard JSON-RPC tool-discovery and invocation interface. In the deployed setup the client uses Streamable HTTP and signs requests with AWS SigV4 for `bedrock-agentcore`. A live handshake negotiated protocol version `2025-03-26`; `tools/list` returned four tools. Historical CloudWatch logs do not record the exact tool name or result for each invocation.

| MCP tool | Purpose |
|---|---|
| `find_products` | Search the authorized shop catalog and return candidates rather than guessing |
| `get_inventory` | Read current inventory for a SKU or bounded shop inventory list |
| `get_sales_summary` | Read inclusive date-range sales totals and coverage, with optional SKU filter |
| `get_reorder_insights` | Compare current stock and threshold with recorded recent sales using a documented heuristic |

All four are read-only. Tool arguments include trusted execution context supplied by the runtime and independently checked at the tools boundary. No write-enabled MCP tool is registered.

### Strands Agents SDK

Strands provides the agent loop used in `agent/shop_agent.py`: model interaction, structured responses, tool choice and MCP tool integration. Hooks overwrite model-provided execution fields with trusted request context and capture tool evidence for financial validation. The deployed runtime package artifact was matched to Strands Agents SDK 1.68.0.

### Amazon Nova 2 Lite

Amazon Nova 2 Lite is the foundation model configured for natural-language interpretation and retail question responses. The deployed runtime uses the US inference profile `us.amazon.nova-2-lite-v1:0`. I make no benchmark or cost-percentage claim.

### AWS-native design

Managed AWS services let me focus on service boundaries, authorization, data contracts and recovery behavior instead of operating a custom message broker or agent host. The trade-offs are asynchronous user experience, distributed failure modes, service-specific configuration and usage charges. Durable command state, least-privilege IAM, bounded tool contracts and explicit confirmation make those trade-offs visible and testable.

## Key architecture decisions and trade-offs

I made several deliberate decisions to keep the system understandable and controllable as the AI functionality grew.

| Decision | Reason | Trade-off |
|---|---|---|
| Use a Strands agent with a small MCP tool surface | Keep business capabilities explicit and separate tool integration from the web interface. | Tool selection and argument quality still depend on model behavior and validation. |
| Keep MCP tools read-only | Reduce the risk of unintended business mutations. | Inventory actions require a dedicated transaction workflow. |
| Use asynchronous command processing | Avoid holding an HTTP request open during model inference and tool execution. | Requires durable status, retries, reconciliation and queue monitoring. |
| Store financial values in integer paise | Avoid treating currency formatting or model-generated arithmetic as authoritative. | Analytics must convert and render units consistently. |
| Use DynamoDB as shared business and command storage | Keep shop-scoped records and transactional operations within an explicit data model. | Access patterns, conditional expressions and aggregate consistency must be designed carefully. |
| Use optional AgentCore Memory for preferences | Personalize responses without treating stored preferences as business facts. | Retention, isolation, fallback behavior and localization must be handled separately. |
| Use CDK and managed AWS services | Make the cloud infrastructure reproducible and keep service responsibilities visible. | Deployment configuration, AWS permissions and ongoing usage charges require care. |

### Grounded analytics rather than model-generated totals

For sales reporting, the important output is not merely fluent prose. It is a reliable connection between the requested date window, the stored sales evidence and the values shown to the user. I kept arithmetic and currency formatting in deterministic Python code, captured returned financial evidence, checked its structure and used that evidence to render financial reports. Missing or inconsistent evidence needs to be handled as a failure or limitation rather than silently filled in by the model.

This guardrail applies to the supported captured financial tool results; it is not a universal guarantee that every natural-language answer is correct. A model can still choose an incorrect tool or scope, and supported report formats can differ from the user's requested language or number of results.

## Engineering challenges

| Problem | Root cause | My solution | Result | What I learned |
|---|---|---|---|---|
| Adapting an upstream shop agent into a web BI product | The upstream project centered on a WhatsApp shop workflow, not authenticated multi-shop analytics | Kept upstream attribution while building a React UI, authenticated API, command pipeline and read-only BI tools | A separately branded retail workspace with preserved MIT notices | Reuse a foundation transparently and prove each new layer independently |
| Preventing cross-shop access | A model-supplied shop identifier cannot establish authority | Backend membership checks, trusted dispatcher context and independent tool-side lease/membership validation | Source tests exercise cross-shop and inactive-membership denial; live Editor/Viewer role behavior remains unverified | Authorization must be enforced at every data boundary |
| Updating MCP integration | The deployed dependency set and Gateway transport need compatible protocol behavior | Pinned AgentCore, Strands and MCP dependencies; used the deployed Gateway's Streamable HTTP flow | Live signed `initialize` → `notifications/initialized` → `tools/list` negotiated `2025-03-26` and found all four tools | Verify initialization, negotiated headers and transport semantics against the actual service |
| Handling incomplete AI output | Token limits and malformed/empty structured responses can produce unusable answers | Added explicit response completeness checks and deterministic evidence validation | Incomplete answers return a safe error rather than a success-shaped claim | Treat model output as untrusted input at the application boundary |
| Slow asynchronous completion | Multiple queue, Lambda, runtime and model steps create variable end-to-end latency | Persisted command state and expose status polling/recovery in the UI | Polling can resume; stopping polling does not cancel backend work | Separate a caller's wait from durable work execution |
| Relative date interpretation | Relative dates depend on a business timezone and date window | Pass a trusted Asia/Kolkata business-date context and require exact tool date ranges | The prompt and analytics contracts define complete-day windows; model output still needs evaluation | Make time semantics explicit and compute date boundaries outside the model |
| Currency scaling and financial summaries | Currency display and model paraphrase can drift from integer minor-unit values | Store totals as integer paise and validate financial claims against captured tool evidence | Deterministic validation rejects unsupported/altered financial figures | Currency conversions should be explicit, typed and testable |
| Duplicate inventory mutation | At-least-once delivery and retries can repeat work | Idempotency, conditional writes, execution leases/epochs and atomic DynamoDB transactions | Local regression history includes transaction and lease tests; independent live replay testing is outstanding | Exactly-once effects are built from idempotency and conditional state transitions |
| Safe inventory changes | Direct model writes would bypass review and deterministic rules | Server-generated proposal, explicit confirmation, then deterministic dispatcher transaction | Mutation path is separate from MCP and agent inference | Human approval belongs at the exact boundary where business impact is committed |
| Memory SDK and isolation | AgentCore Memory's request shapes and access scope are service-specific | Added optional preference validation, hashed scope identifiers, membership checks and fixed prompt fragments | Dev Memory is ACTIVE with seven-day expiry and no strategies; cross-user isolation is unverified live | Personalization data deserves explicit scope, retention and failure behavior |
| Secure sign-in and static hosting | Browser apps cannot safely hold client secrets, and static buckets should not be public | Cognito public PKCE client, JWT APIs, CloudFront OAC and private S3 origin | Security audit passed checks for protected routes, HTTPS, OAC and blocked direct S3 access | Frontend convenience cannot replace backend authorization |
| MCP compatibility error | An earlier client check returned `No compatible MCP version: []` | Repeated authenticated initialize, initialized notification and tools/list using negotiated protocol header | Live Gateway responded successfully with `2025-03-26` and all four tools | Diagnose at the wire protocol before changing deployed tool configuration |

### A debugging example: financial accuracy

One important issue during development was a currency scaling error: a report displayed ₹7,122.80 instead of the expected ₹71,228. That discrepancy highlighted the risk of leaving the conversion from minor units or the final presentation of totals to generative text. I introduced deterministic formatting and evidence reconciliation rather than relying only on prompt instructions.

The historical issue and correction are described here as part of my development journey, not as a newly executed test. The technology audit does not independently reproduce the earlier answer. This distinction matters: infrastructure readiness, code correctness and end-to-end answer correctness require different kinds of evidence.

### A debugging example: MCP protocol negotiation

My initial verifier stopped because it found an empty supported-version list before sending the discovery request. Rather than modifying the deployed Gateway, I tested the actual authenticated protocol handshake. The sequence `initialize` → `notifications/initialized` → `tools/list` succeeded, negotiating MCP version `2025-03-26` and discovering all four registered tools. This showed why an incomplete client-side check should not be mistaken for a service failure. The discovery request did not invoke business tools.

## Technology stack

| Area | Technology | Verified version or role |
|---|---|---|
| Agentic AI | Amazon Bedrock AgentCore Runtime | Runtime V5; Python 3.13 |
| Agent orchestration | Strands Agents SDK | 1.68.0 in deployed artifact |
| Tool protocol | MCP Python SDK | 2.3.0 in deployed artifact; live protocol `2025-03-26` |
| Foundation model | Amazon Nova 2 Lite | Active US inference profile |
| Frontend | React, TypeScript, Vite | React 19; TypeScript 5.9.x; Vite 8 |
| API and services | Python, AWS Lambda, API Gateway HTTP API | Lambda Python 3.13 in deployed verification |
| Authentication | Amazon Cognito | OAuth authorization code with PKCE; JWT authorizer |
| Database | Amazon DynamoDB | Shop data and durable command ledger |
| Messaging | DynamoDB Streams, SQS FIFO, DLQ, EventBridge | Event-driven command processing and recovery |
| Infrastructure as Code | AWS CDK / CloudFormation | `aws-cdk-lib` 2.278.0; `constructs` 10.8.1 |
| Security | IAM, SigV4, CloudFront OAC, private S3 | Gateway IAM authorizer; scoped backend authorization |
| Monitoring | Amazon CloudWatch, X-Ray instrumentation | Runtime and Lambda log groups available; per-tool attribution absent |
| Development/testing | uv, pytest, Moto, Node.js, TypeScript compiler | pytest 9.2.0; Moto 5.2.6; uv 0.13.10 |

Versions are from repository dependency files or the deployed artifact-matched package metadata. Frontend package declarations use ranges for React and Vite; exact installed versions are recorded in `frontend/package-lock.json`.

## Project structure

```text
.
├── agent/                 # AgentCore entry point, Strands agent, MCP SigV4, evidence checks
├── docs/                  # MCP contracts, Memory, demo data and hosting notes
├── frontend/              # React/TypeScript application and Vite configuration
├── infra/                 # CDK stacks and constructs for runtime, Gateway and hosting
├── scripts/               # Build, local verification and explicitly operated utilities
├── src/
│   ├── auth/               # Session identity handler
│   ├── commands/           # Durable command ledger, idempotency, leasing and reconciliation
│   ├── dispatcher/         # Asynchronous agent questions and confirmed transaction execution
│   ├── shared/             # Authorization, catalog, analytics, keys and Memory helpers
│   ├── tools/              # Read-only Gateway tool handler
│   └── webapi/             # Authenticated application API routes
├── tests/                  # Backend, agent, analytics, authorization and infrastructure tests
├── Aws_Resource_Pic/       # Supplied AWS and technology evidence screenshots
├── Projects_Pics/          # Supplied application screenshots
├── app.py                  # CDK application entry point
├── cdk.json                # CDK app and context defaults
├── LICENSE                 # MIT license and upstream notice
├── novamind-logo.png       # Project logo
├── pyproject.toml          # Python project and development dependencies
└── README.md
```

Private audit reports, credentials, generated build assets, caches, local environments and recovery backups are intentionally omitted from this public-facing tree.

## Security architecture

- Cognito issues browser access tokens through the public authorization-code/PKCE flow; API Gateway JWT authorization protects application routes.
- The backend derives the authenticated actor and checks current shop membership and role. Client-supplied role claims do not grant access.
- Runtime-to-Gateway MCP calls use AWS IAM SigV4. The runtime supplies trusted shop/command/lease context; the tools Lambda independently validates current membership and lease before reads.
- AI tools are read-only. Inventory writes go through proposal validation, explicit confirmation and deterministic conditional/transactional updates.
- Idempotency keys, lease epochs and conditional state changes constrain retries and stale workers.
- CloudFront serves a private S3 origin through OAC; direct public bucket access is blocked and HTTPS is enforced.
- The security audit verified 31 AWS checks, including protected routes, S3 privacy, CloudFront HTTPS/OAC, runtime readiness, Gateway IAM, DynamoDB PITR and SQS encryption.
- Live Editor/Viewer RBAC, full IAM least privilege, cross-user Memory isolation, expired proposal rejection and duplicate mutation replay were listed as untested in the audit. This project is not security-certified or represented as production-certified.

Credentials and environment-specific deployment outputs must remain outside source control. Review screenshots before publishing: redact any visible account, user, shop or resource identifiers that should not be public.

## Deployment and verification evidence

The saved technology proof report records the following observations from the deployed dev environment:

- AgentCore Runtime V5 was `READY`, using Python 3.13 and `us.amazon.nova-2-lite-v1:0`.
- The deployed artifact metadata matched Strands Agents SDK 1.68.0 and MCP SDK 2.3.0.
- The Amazon Nova 2 Lite US inference profile was `ACTIVE`.
- A SigV4-authenticated MCP handshake negotiated protocol `2025-03-26`; `tools/list` returned four read-only retail tools.
- AgentCore Memory was `ACTIVE`, configured for seven-day event expiry with no extraction strategies.
- CloudWatch had successful AgentCore invocation and tools Lambda events with overlapping timestamps, consistent with agent/tool execution. The logs did not record tool names or payloads, so historical per-tool attribution is unavailable.

The technology proof audit is dated December 2, 2026. The private audit report is not included in this repository tree. A separate saved security audit records **31/31 AWS checks passing**. These are dated observations, not a promise that a later deployment remains unchanged.

## Testing and known limitations

Saved project reports include a historical **208 backend regression tests passed** result; this README does not claim that count was freshly rerun for this documentation update. A later security report records 31/31 checks passing, and the Phase 11I.6 technology audit records eight verified checks plus an explicit log-attribution limitation. Live MCP discovery independently returned 4/4 registered tools.

Project test and evaluation records also describe owner-assistant, sales/restock, transaction confirmation, command status recovery and Hindi preference scenarios. Treat these as local or project-level functional evidence unless a corresponding live integration run is explicitly identified. Cross-user Memory isolation was not live-tested.

Known limitations and verification gaps:

- Live Editor and Viewer authorization was skipped; 31 infrastructure checks do not establish every role interaction.
- Cross-user AgentCore Memory isolation was not independently live-tested.
- CloudWatch does not provide historical MCP tool-name, argument or result attribution.
- Deterministic financial reporting is currently English; language preference controls AI answer presentation.
- Some model-generated reports may omit requested products or exceed a requested result count; tool output and truncation flags remain authoritative.
- Expired proposal rejection and full mutation replay protection were not independently verified live, although local tests cover related contracts.
- Preference clearing appends a new preference snapshot; it does not immediately physically erase prior Memory events, which expire after seven days.
- Reorder insights are a bounded heuristic over recorded sales and stock, not a forecast, supplier lead-time calculation or purchase order.
- Event-source mappings and reconciliation have deployment-controlled states; verify their current status before operating a live environment.

## How I evaluate the application

My verification approach separates different forms of evidence instead of treating a successful screenshot as proof of every backend property.

| Evidence level | What it demonstrates | What it does not establish |
|---|---|---|
| Source code and automated tests | Implemented contracts and tested regression cases | All behavior of the deployed environment |
| AWS infrastructure audit | Configured protections and resource readiness at the audit date | Complete authorization or penetration testing |
| Live MCP handshake | Protocol compatibility, signed access and registered tool discovery | Execution of every discovered tool |
| CloudWatch logs | Successful runtime and tools Lambda activity with overlapping timestamps | Exact historical tool arguments and returned values |
| Application functional checks | Visible behavior of selected owner workflows | Exhaustive multi-user or failure-mode validation |

I use these layers together when explaining the project in an interview. For example, I can demonstrate the live Gateway using a signed `tools/list` response, describe the Strands implementation using source and deployed-artifact-matched metadata, and explain the owner workflow using application results. I explicitly identify any verification that was not completed.

### Data and operational scope

The retail dataset is synthetic and intended for demonstration. Recorded sales in the application are not evidence of real merchant revenue. The documented deployment is a development environment, not a production service-level commitment. Screenshots and saved audit results describe the environment at the time of capture; an AWS resource can later be changed or decommissioned. Any redeployment should include a review of regional availability, AWS charges, permissions and the project's deployment controls.

## Local development

### Prerequisites

- Windows PowerShell, Python 3.13, and [uv](https://docs.astral.sh/uv/).
- Node.js and npm for the React frontend.
- AWS CLI and AWS CDK v2 for AWS synthesis or deployment. Live AWS access requires a configured profile and appropriate IAM permissions.
- AWS service use can incur charges. Budget alerts are notifications, not spending caps.

### Install and run locally

```powershell
git clone https://github.com/REPLACE_WITH_VERIFIED_GITHUB/NovaMind-AWS-Agentic-Retail-AI.git
cd NovaMind-AWS-Agentic-Retail-AI
uv sync --extra dev
uv run python -m pytest tests -q
```

Run the local frontend in a second PowerShell window:

```powershell
cd frontend
npm ci
npm run dev
```

The application may use its local demonstration mode unless valid deployment outputs and an authenticated environment are configured. See `docs/DEMO_DATA.md`, `docs/DEMO_SEED.md`, `docs/WEB_HOSTING.md` and `docs/AGENTCORE_MEMORY.md` before running environment-specific workflows. Demo seeding and publishing scripts have explicit safety checks and should be reviewed before use.

### AWS configuration and deployment

The audited development environment used AWS profile `novamind` in `us-east-1`. Set up your own named AWS CLI profile and confirm account/region before synthesizing or operating against AWS:

```powershell
aws configure --profile novamind
$env:AWS_PROFILE = "novamind"
$env:AWS_DEFAULT_REGION = "us-east-1"
uv run cdk synth -c stage=dev
```

The repository's CDK app defaults to stage `dev`; deployment can create billable resources and is deliberately not run by these instructions. Review `app.py`, `infra/`, stack outputs, `docs/WEB_HOSTING.md` and the demo seeding safeguards, then obtain the necessary account-owner approval before any deployment, data import, or public publishing. Never paste credentials or tokens into the repository or README.

## Project screenshots

The architecture diagram is displayed in the [AWS architecture](#aws-architecture) section above. All application and AWS screenshots below are embedded directly, with an individual caption.

### Application landing pages

These captures show the public project introduction and responsive landing experience.

#### NovaMind landing page — introduction

The public landing page introduces the retail intelligence platform and provides the entry point to the application.

![Application landing page](Projects_Pics/NovaMind_FrontPage_1.png)

#### Landing page — additional view

A further view of the public-facing project introduction, showing the presentation of the platform.

![Landing page alternate view](Projects_Pics/NovaMind_FrontPage_2.png)

#### Landing page — platform presentation

Another section of the introduction, providing visual context for the project and its capabilities.

![Landing page technology section](Projects_Pics/NovaMind_FrontPage_3.png)

#### Landing page — continued introduction

An additional capture of the introductory experience; the detailed technical architecture is documented separately above.

![Landing page architecture section](Projects_Pics/NovaMind_FrontPage_4.png)

#### Landing page — final view

The final supplied landing-page capture completes the public presentation of NovaMind AI.

![Landing page final section](Projects_Pics/NovaMind_FrontPage_5.png)


### Login and authentication

The supplied images show the NovaMind sign-in experience and login states.

#### Application sign-in

The sign-in entry point leads authorized users into the retail workspace.

![Login page](Projects_Pics/NovaMind_LoginPage_1.png)

#### Managed authentication experience

The second login capture documents the branded sign-in experience supported by Amazon Cognito.

![Login page alternate state](Projects_Pics/NovaMind_LoginPage_2.png)


### Business overview dashboard

The overview brings the shop's business signals into one dashboard view.

#### Retail business overview

The overview consolidates sales activity, inventory condition and shop-level business indicators into one workspace.

![Retail overview dashboard](Projects_Pics/NovaMind_Overview_page.png)


### Inventory management

These screenshots show inventory browsing and stock condition views.

#### Inventory dashboard

The inventory page lets users examine catalog records, stock quantities and reorder thresholds without relying on a generated answer.

![Inventory management page](Projects_Pics/NovaMind_Inventory_page1.png)

#### AI inventory health analysis

The Copilot presents returned stock shortages and replenishment information. A bounded response is not an exhaustive catalog audit.

![Inventory health analysis result](Projects_Pics/06-ai-inventory-health-analysis_Result.png)

#### Smart inventory decisions — partial result

This example illustrates product-level analysis. The captured response omitted one requested product; it is retained as an honest example of a model limitation.

![Smart inventory decisions result](Projects_Pics/08-ai-smart-inventory-decisions_Result.png)

### Sales analytics

The sales workspace and AI result views focus on recorded sales data.

#### Sales analytics dashboard

The sales workspace presents recorded business activity through trend and category-level visualizations.

![Sales analytics page](Projects_Pics/NovaMind_Sale_Analytics_page.png)

#### AI sales analytics result

A natural-language sales request produces recorded revenue, units sold and a daily breakdown using the supported reporting workflow.

![AI sales analytics result](Projects_Pics/01-ai-sales-analytics_Result.png)


### NovaMind Copilot interface

The assistant views show natural-language prompts and rendered responses.

#### NovaMind Copilot workspace

The assistant provides a natural-language interface to authorized retail data and tracks the underlying command state.

![Copilot page](Projects_Pics/NovaMind_Ai_Assitance_page.png)

#### Additional Copilot response — example II

A further captured response from the retail assistant, illustrating its question-and-answer experience.

![Copilot response](Projects_Pics/NovaMind_AiAssistance_Result_2.png)

#### Additional Copilot response — example III

Another supplied assistant result, included as visual evidence of the conversational workspace.

![Copilot response alternate](Projects_Pics/NovaMind_AiAssistance_Result_3.png)


### AI processing

This capture shows the in-progress assistant processing presentation.

#### Asynchronous AI request processing

The processing interface keeps the user informed while the accepted command runs asynchronously. Browser waiting and backend execution have separate lifetimes.

![AI request processing](Projects_Pics/00_NovaMind_AiAssistance_Result_Processing1.png)


### AI inventory intelligence

The result demonstrates an AI-generated inventory intelligence response.

#### Inventory intelligence and replenishment

The assistant provides stock-based suggestions informed by reorder thresholds and recorded sales, rather than issuing automatic supplier orders.

![Inventory intelligence answer](Projects_Pics/02-ai-inventory-intelligence_Result.png)


### Combined Agentic AI intelligence

This example shows a combined business intelligence response view.

#### Combined business intelligence

A combined sales and inventory request illustrates the value of exposing multiple business tools through the agent interface.

![Combined retail intelligence answer](Projects_Pics/03-agentic-business-intelligence_Result.png)


### Hindi personalization

This image demonstrates a Hindi-language preference/result example.

#### Hindi personalization example

This supplied example illustrates personalized response presentation. Language preference is separate from authoritative business data.

![Hindi preference example](Projects_Pics/04-agentcore-memory-hindi_Result.png)


### Product replenishment

The screenshot shows a replenishment analysis example; suggestions are heuristic, not purchase orders.

#### Product-specific replenishment analysis

The report presents replenishment suggestions for individual products using stock and business rules.

![Product replenishment analysis](Projects_Pics/05-ai-product-replenishment-analysis_Result.png)


### Product availability

The example shows product availability information surfaced by the assistant.

#### Product discovery and availability

The assistant retrieves product identities and stock quantities, helping the user identify availability without manual SKU lookup.

![Product availability answer](Projects_Pics/07-ai-product-availability_Result.png)


### AgentCore Memory preferences

The preference page shows the configurable presentation settings.

#### AgentCore Memory preferences

The preferences interface exposes configurable language and response-detail settings for the selected workspace.

![Preference settings page](Projects_Pics/NovaMind_Prefrence_page.png)


### Human-in-the-Loop transactions

These views show the transaction review and confirmation experience.

#### Governed transaction interface

Inventory movements are initiated through a dedicated operational interface, not through a write-enabled AI tool.

![Transaction review](Projects_Pics/NovaMind_Transaction_page.png)

#### Transaction workflow — additional view

This capture provides further visual context for the prepare, review and confirmation workflow.

![Transaction details](Projects_Pics/NovaMind_Transaction_page1.png)

#### Transaction workflow — additional evidence

A further transaction interface capture. Actual stock changes must be established through confirmation and inventory verification, not by a screenshot alone.

![Transaction confirmation state](Projects_Pics/NovaMind_Transaction_page2.png)


### AWS deployed resources

The supplied AWS console captures document service-level deployment views. Resource status is time-sensitive; consult the dated audit for verification details.

#### Amazon Bedrock model configuration

The supplied console evidence documents the model configuration associated with Amazon Nova 2 Lite inference.

![Amazon Bedrock model evidence](Aws_Resource_Pic/01-aws-bedrock-model.png)

#### AgentCore Runtime deployment

Runtime is the hosting boundary for the Python agent. The dated audit recorded Runtime V5 as READY.

![AgentCore Runtime evidence](Aws_Resource_Pic/02-aws-agentcore-runtime.png)

#### AgentCore Memory resource

The managed preference memory was recorded as ACTIVE with seven-day event retention in the technology audit.

![AgentCore Memory evidence](Aws_Resource_Pic/03-aws-agentcore-memory.png)

#### AWS Lambda serverless functions

The Lambda layer handles authenticated web APIs, command publication and dispatch, business tool reads and deterministic operations.

![AWS Lambda functions evidence](Aws_Resource_Pic/04-aws-lambda-functions.png)

#### Amazon DynamoDB data layer

The shared database contains shop-scoped records, command state and retail data; its access patterns underpin analytics and transactions.

![DynamoDB evidence](Aws_Resource_Pic/05-aws-dynamodb.png)

#### API Gateway HTTP API

The HTTP API is the authenticated application entry point. The infrastructure audit checked JWT protection for application routes.

![API Gateway evidence](Aws_Resource_Pic/06-aws-api-gateway.png)

#### SQS FIFO and dead-letter queue

The queue separates accepted work from processing; the DLQ provides a place for failed work to be investigated rather than blindly replayed.

![SQS evidence](Aws_Resource_Pic/07-aws-sqs.png)

#### Amazon Cognito authentication

Cognito provides the identity boundary; application-specific shop authorization is enforced in the backend.

![Cognito evidence](Aws_Resource_Pic/08-aws-cognito.png)

#### Amazon S3 storage

S3 supports frontend hosting and deployment artifacts. The audited website bucket was private.

![Private S3 evidence](Aws_Resource_Pic/09-aws-s3.png)

#### Amazon CloudFront distribution

CloudFront delivers the web application over HTTPS using a private S3 origin and Origin Access Control.

![CloudFront evidence](Aws_Resource_Pic/10-aws-cloudfront.png)

#### AWS IAM service permissions

IAM roles and policies define AWS access boundaries, including the signed requests used for AgentCore Gateway integration.

![IAM evidence](Aws_Resource_Pic/11-aws-iam.png)

#### AWS CloudFormation stack

The CloudFormation deployment provides evidence of infrastructure provisioned through the CDK application.

![CloudFormation evidence](Aws_Resource_Pic/12-aws-cloudformation.png)

#### Amazon CloudWatch execution logs

Runtime and Lambda logs support debugging and operational verification. The available historical logs do not identify individual MCP tool calls.

![CloudWatch logs evidence](Aws_Resource_Pic/13-aws-cloudwatch-logs.png)


### Strands Agents SDK evidence

This supplied image documents the project's Strands Agents SDK setup.

#### Strands Agents SDK evidence

SDK evidence complements the source implementation and deployed-artifact-matched package verification; local package presence alone does not prove runtime execution.

![Strands Agents SDK evidence](Aws_Resource_Pic/14-strands-agents-sdk.png)


### Technology package evidence

The screenshot records dependency/package evidence associated with the deployment review.

#### Agentic AI package evidence

The package evidence documents the technology dependencies used in the project verification process.

![Technology package proof](Aws_Resource_Pic/15-technology-package-proof.png)


### Technology verification audit

This capture summarizes the technology verification. Individual historical MCP tool attribution remains unavailable in CloudWatch.

#### Consolidated technology audit

The saved audit records eight verified checks, including live MCP discovery, and explicitly identifies the historical per-tool logging limitation.

![Technology proof audit](Aws_Resource_Pic/16-technology-proof-audit.png)


## What I learned

Through this project, I gained practical experience connecting an agent runtime, a tool protocol and a serverless application without treating the model as an authority. I worked with AgentCore Runtime, Gateway and Memory; Strands orchestration; MCP JSON-RPC discovery and protocol negotiation; and Amazon Bedrock model configuration.

I also learned how much engineering sits around the model: designing event-driven workflows, making asynchronous commands recoverable, enforcing authorization across service boundaries, validating financial output against deterministic evidence, and separating human approval from transaction execution. Building the frontend and API together gave me hands-on experience with Cognito PKCE, JWT-protected routes, CloudFront and private S3 hosting, CDK synthesis, CloudWatch evidence and test-driven changes.

The most useful lesson was to make uncertainty explicit. If data is missing, truncated, stale or not independently verified, the system and its documentation should say so instead of presenting confidence the evidence does not support.

## Future improvements

These are possible next steps, not current capabilities: add structured observability that safely records tool identity and correlation metadata; extend deterministic localization beyond English financial reports; complete live Editor/Viewer and Memory-isolation validation; strengthen proposal expiry and mutation-replay integration tests; and expand business intelligence with additional audited retail metrics.

## Author and attribution

### Aamir Imran

**AWS Generative AI & Agentic AI Engineer | MLOps | Cloud & DevOps**

[GitHub profile — replace with verified URL](https://github.com/REPLACE_WITH_VERIFIED_GITHUB) · [LinkedIn profile — replace with verified URL](https://www.linkedin.com/in/REPLACE_WITH_VERIFIED_LINKEDIN)

I welcome conversations about AWS, Agentic AI, MCP, AgentCore, MLOps and cloud engineering.

NovaMind AI is derived from [`corner-shop-ai`](https://github.com/ozmane1/corner-shop-ai) by Oz builds AI, using the Part 4 baseline recorded in this repository. The upstream MIT license and attribution are retained in [`LICENSE`](LICENSE). The NovaMind web application, retail BI workflow, AWS infrastructure extensions, authorization and transaction controls, AgentCore integration, and project branding are contributions made in this derivative; upstream history, scripts and material are not evidence of NovaMind live validation.

**Built By Aamir**
