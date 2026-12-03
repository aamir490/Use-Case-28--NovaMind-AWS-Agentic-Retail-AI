# NovaMind AI — Interview Preparation Guide

**Aamir Imran · Built By Aamir**  
AWS Generative AI Engineer | Agentic AI Engineer | MLOps Engineer

This guide prepares me to explain NovaMind AI using evidence from the repository and dated audits. I distinguish inherited upstream work, my derivative engineering, local tests, live AWS verification and items that remain unverified. I should replace any example or answer with my own words before an interview; the goal is understanding, not memorizing a script.

## How to use this guide

For the first 15 questions, prepare both the short and detailed answer. For other questions, practise a concise answer and then use the code references to expand. If I do not know a live result, I should say so and explain what evidence would be needed.

## Table of contents

- [Interview pitches](#project-pitches)
- [Beginner questions — 1–25](#beginner-questions-125)
- [Intermediate questions — 26–75](#intermediate-questions-2675)
- [Advanced questions — 76–115](#advanced-questions-76115)
- [Scenario questions — 116–150](#scenario-questions-116150)
- [Architecture diagrams](#architecture-diagrams)
- [Source code walkthrough](#source-code-walkthrough)
- [Project evidence and limitations](#project-evidence-and-limitations)
- [Rapid revision](#rapid-revision)
- [Seven-day study plan](#seven-day-study-plan)
- [Upstream attribution](#upstream-attribution)

## Project pitches

### 30 seconds

I built NovaMind AI, an AWS-based retail business intelligence application. A shop user can ask questions about sales, products and inventory in natural language. A Strands agent runs on Amazon Bedrock AgentCore Runtime and discovers four read-only retail tools through an IAM-authenticated MCP Gateway. For stock changes, I keep the AI out of the mutation path: the backend prepares a proposal, an authorized person confirms it, and deterministic code applies it through a DynamoDB transaction. I also built the web experience, authorization boundaries and asynchronous command workflow.

### One minute

NovaMind AI helps retail users explore shop-scoped sales and inventory without manually reviewing records. The React and TypeScript frontend authenticates through Cognito and submits questions to a protected API. The API checks current shop membership and stores a command. DynamoDB Streams, a publisher Lambda and SQS FIFO deliver it to a dispatcher, which invokes an AgentCore Runtime hosting a Strands agent with Amazon Nova 2 Lite. The agent can use four read-only MCP tools behind AgentCore Gateway. The dispatcher persists the result for the frontend to poll. Inventory writes use a separate human-approved command path with idempotency, leases and conditional transactions. I adapted an MIT-licensed retail-agent foundation and built the NovaMind web BI, AWS integration, controls and branding as a clearly attributed derivative.

### Two-minute technical explanation

I designed the system around two paths. The question path is asynchronous and read-only: the authenticated web API validates the user's active membership, records a question command, and makes it eligible for stream-based publication to SQS FIFO. The dispatcher claims it with a lease and fencing epoch, rechecks authorization, and invokes AgentCore Runtime. Inside the runtime, Strands coordinates a Nova 2 Lite model call and MCP tools. The Gateway authenticates IAM SigV4 requests and invokes a Lambda target. That tools handler independently validates the trusted shop and execution lease before reading DynamoDB. Financial reports use integer paise and deterministic validation of tool evidence. The answer and command state are stored and polled by the browser.

The transaction path is intentionally different. The web API validates a proposed SALE, RESTOCK or count adjustment and returns a server-generated proposal. A user with write permission confirms the exact proposal. The dispatcher then checks the command and applies a deterministic conditional DynamoDB transaction; it does not ask the LLM to choose quantities or execute a write tool. That separation reduces the effect of hallucinations, prompt injection and duplicate delivery. I verified selected deployed resources and a live MCP discovery handshake, but I am clear that some role, memory-isolation and historical tool-attribution checks were not performed.

### Five-minute architecture walkthrough

1. **Browser:** React/TypeScript is hosted by CloudFront from a private S3 origin. The application uses a Cognito authorization-code flow with PKCE and sends an access token to the API.
2. **API/security:** API Gateway HTTP API applies JWT authorization. Lambda handlers derive the subject from verified claims and check active membership and permission for the requested shop. A valid token alone does not mean the user belongs to every shop.
3. **Command acceptance:** question or transaction work is represented in a DynamoDB command record. Idempotency prevents repeated submissions with the same key from silently creating separate work. Mutations await confirmation of the exact server-generated proposal.
4. **Asynchronous delivery:** DynamoDB Streams notify a publisher Lambda, which sends an eligible command to SQS FIFO. The queue groups work by shop. A dispatcher consumes messages, claims a lease and uses an epoch to fence stale workers. A reconciliation process can recover eligible unpublished or expired work when enabled.
5. **AI question:** the dispatcher invokes AgentCore Runtime V5 with trusted command context. The Python 3.13 runtime hosts Strands Agents SDK 1.68.0 and uses the US Amazon Nova 2 Lite inference profile. Strands discovers tools with the MCP client.
6. **MCP boundary:** IAM SigV4 authenticates the runtime to an AgentCore Gateway. The MCP target is a tools Lambda. The four deployed read tools are product search, inventory, sales summary and reorder insight. The Lambda checks current authorization/lease context before scoped DynamoDB reads.
7. **Answer and recovery:** tool evidence and model response are validated, the command result is saved, and the browser polls status. If the user stops waiting, backend work can continue; polling is not cancellation.
8. **Write governance:** confirmed inventory movement bypasses the AI runtime and uses deterministic validation and atomic conditional database updates.

### Non-technical HR explanation

I built a retail application that lets a shop team ask questions about sales and stock in plain language. It helps surface useful information while keeping inventory changes behind a human review and confirmation step. My focus was combining an approachable interface with careful access control and reliable processing.

### Senior AWS architect explanation

I used an asynchronous command ledger because AI responses and tool reads can take longer than a normal API call. DynamoDB is the state authority; Streams and a publisher feed SQS FIFO; a dispatcher claims work with conditional leases and epochs. I separated read-only model tools from confirmed deterministic writes, and checked shop membership both at the API/dispatcher and tool boundary. AgentCore Runtime hosts the single Strands agent, and Gateway mediates IAM-authenticated MCP access. CDK defines the AWS resources. Live evidence covers selected service readiness and MCP discovery, while I disclose that Editor/Viewer live authorization, cross-user Memory isolation, and exact historic tool attribution remain gaps.

### Generative AI Engineer explanation

I use Nova 2 Lite for natural-language understanding and response generation, but the model is not my source of truth. It receives explicit instructions, structured tool schemas and trusted execution context from the runtime. Strands orchestrates tool use; MCP exposes bounded read tools. For sales and replenishment, deterministic code formats reports from tool evidence and validates the range, currency and totals. Incomplete responses fail safely. I did not build RAG, a vector database, fine-tuning or a multi-agent system.

### Agentic AI Engineer explanation

This is a single-tool-using-agent application. Strands lets the model decide which read tool is useful for a question, while trusted hooks overwrite execution fields and financial evidence hooks capture relevant tool results. AgentCore Gateway enforces the service boundary and the tools Lambda checks the lease and membership again. Autonomy is deliberately bounded: the model can retrieve and explain, but cannot commit inventory mutations.

### Resume description

**NovaMind AI — AWS Agentic Retail Business Intelligence Platform:** Built a React/TypeScript retail BI application with Cognito PKCE, JWT-protected APIs, multi-shop authorization and an asynchronous DynamoDB Streams → Lambda → SQS FIFO command workflow. Integrated a Strands agent on Amazon Bedrock AgentCore Runtime with Amazon Nova 2 Lite and an IAM SigV4-authenticated AgentCore MCP Gateway exposing four read-only retail tools. Implemented deterministic financial evidence checks and a separate human-confirmed inventory transaction path using idempotency, leases/fencing and conditional DynamoDB transactions. Verified selected deployed resources and live MCP tool discovery; documented remaining live-test gaps. Derived with attribution from an MIT-licensed upstream project.

### “What did you personally build?”

I should say: “I started from the MIT-licensed `corner-shop-ai` project and preserved its license and attribution. My contribution was the NovaMind derivative: the web BI experience and API integration, multi-shop authorization and command workflows, retail analytics/MCP tools, AgentCore Runtime/Gateway/Memory integration, financial evidence checks, deployment infrastructure extensions, and the associated tests and verification. I do not claim that every line originated with me, and I can explain the files and design decisions I changed.” I should support the statement with Git history and specific code, not imply a wholly from-scratch repository.

## Beginner questions (1–25)

### 1. Tell me about your project.

**Short Answer:** I built NovaMind AI, a retail BI application where authorized users ask questions about shop sales and inventory. A bounded agent retrieves facts through read-only MCP tools, while inventory changes require human confirmation and deterministic execution.

**Detailed Answer:** The web app uses Cognito and a protected API. Commands are stored durably and delivered asynchronously through DynamoDB Streams, Lambda and SQS FIFO. AgentCore Runtime hosts a Strands agent using Nova 2 Lite; AgentCore Gateway exposes four read-only tools. A separate confirmed command path applies stock changes without asking the model to perform a write.

**In My Project:** Runtime V5, Strands 1.68.0, MCP SDK 2.3.0; live `tools/list` found four tools with protocol `2025-03-26`.

**Code Reference:** [agent/shop_agent.py](agent/shop_agent.py), [src/dispatcher/handler.py](src/dispatcher/handler.py), [infra/foundation_stack.py](infra/foundation_stack.py).

**Possible Follow-Up Questions:** What did you build yourself? How does the command become asynchronous? Where does authorization happen?

### 2. Explain your project in simple words.

I made a shop assistant that can answer questions using the shop’s recorded information. It can read and explain, but a person must approve stock changes before the system makes them.

### 3. Why did you build this project?

I wanted to apply AWS Agentic AI to a concrete business workflow and learn how to connect a model to authorized business data without giving it unrestricted write access. The project also let me practise web authentication, asynchronous processing and cloud deployment together.

### 4. What business problem does it address?

Retail owners may have sales and inventory records but lack time to query them, notice shortages or compare demand with stock. NovaMind offers natural-language access to recorded sales and stock signals. It does not prove that all source data is complete, so answers must disclose missing coverage.

### 5. Explain the architecture.

The browser authenticates with Cognito and calls JWT-protected API Gateway routes. Lambda checks shop membership and stores a command in DynamoDB. Streams, a publisher and SQS FIFO deliver it to a dispatcher. Questions invoke a Strands agent on AgentCore Runtime, which reads through an IAM-authenticated MCP Gateway and tools Lambda. Confirmed writes use the dispatcher’s deterministic transaction path instead.

### 6. Walk from frontend to backend.

The React app obtains an access token through Cognito PKCE. It calls the API with the selected shop and request. The handler validates claims, input and membership, then writes a command and returns its identifier. The UI polls the status route. Background processing updates the ledger, and the UI renders the saved result when terminal.

### 7. Explain the AI execution workflow.

The dispatcher claims an authorized question command, loads optional validated preferences, and invokes Runtime with shop, command, epoch and execution token. The Strands agent calls Bedrock and, when needed, MCP tools. Gateway routes reads to the Lambda, which checks scope and retrieves data. Evidence validation runs before the dispatcher persists the answer.

### 8. Why is this more than a chatbot?

It orchestrates authenticated tools against scoped data, uses durable asynchronous commands and tracks state. It also separates read intelligence from approved deterministic transactions. The agent is still a single bounded agent, not a general autonomous system.

### 9. What is your contribution?

I extended and rebranded an attributed upstream MIT project. My engineering work includes the NovaMind web BI flow, AWS integration and controls, retail read tools and analytics, command governance, AgentCore/MCP integration, financial checks, tests and deployment configuration. I explain inherited work explicitly.

### 10. What were your biggest challenges?

The hardest areas were authorization across multiple services, reliable asynchronous execution, safe mutation governance, correct financial/date interpretation, and getting protocol-level MCP verification to match the live Gateway. I learned to instrument and verify boundaries rather than assume that a successful model response proves the whole workflow.

### 11. How did you solve them?

I used current membership checks at multiple boundaries, trusted context injection, leases and conditional writes, explicit confirmation, integer paise and deterministic validation. For MCP, I ran the required initialize/initialized/tools-list sequence and used the negotiated protocol header. Some failure causes remain uncertain and are documented that way.

### 12. How did you deploy on AWS?

CDK defines CloudFormation resources. The runtime artifact is packaged for Python 3.13/ARM64 and uploaded as an S3 asset; Lambda code is packaged separately. The audited dev stack was deployed in `us-east-1`. I do not include deploy commands as something to run blindly; changes can incur charges and need account review.

### 13. How did you verify AgentCore, MCP and Strands?

I read the deployed Runtime configuration and version, checked the artifact corresponding to the deployed S3 asset for package metadata, queried Gateway and Memory status, and performed a SigV4-authenticated MCP handshake. It negotiated `2025-03-26`; `tools/list` returned all four tools. CloudWatch showed overlapping successful Runtime and Tools Lambda invocations, but not tool-level names or payloads.

### 14. How did you secure the application?

I use Cognito PKCE, JWT-protected routes, backend membership and role checks, trusted command context, IAM SigV4, read-only AI tools, private S3 behind CloudFront OAC, HTTPS, queue encryption and DynamoDB recovery configuration. The 31-check audit passed, but it explicitly left live Editor/Viewer and cross-user Memory isolation untested; this is not a security certification.

### 15. What would you improve before production?

I would complete live role/isolation and replay/expiry tests, improve safe per-tool correlation logging, verify every event mapping and recovery schedule, review IAM end to end, set operational alarms and cost limits, test load and throttling, and review retention and deletion requirements. I would also improve localization and run a formal threat model and incident exercise.

### 16. Who are the users?

Retail shop owners and permitted shop team members. A user's role and current membership determine what the backend allows; a selected shop in the UI is not an authorization claim.

### 17. Give example questions.

Examples aligned with the tools include “What products match ‘milk’?”, “How much stock is available for this SKU?”, “Summarize recorded sales from Monday through Sunday,” and “Which products need replenishment based on recent recorded sales?” The UI also supports a natural-language retail question workflow.

### 18. What is the model allowed to do?

It can select read tools and compose an answer from their evidence. It cannot grant itself a shop role or write inventory through MCP. Backend code supplies and validates trusted execution fields.

### 19. What does the transaction confirmation protect?

It lets the user review the exact server-generated movement before committing it. Confirmation is bound to the proposal and command state, and execution is deterministic.

### 20. What is an MCP tool?

It is a typed operation a client can discover and request from an MCP server. In NovaMind, Gateway publishes retail read schemas and routes authorized calls to the tools Lambda.

### 21. What is AgentCore Runtime?

It is the managed hosting and invocation service used here to run the agent application. The deployed runtime is V5 and uses Python 3.13.

### 22. What is AgentCore Gateway?

It is the service boundary that exposes the retail Lambda target over MCP. The Gateway uses AWS IAM authorization; it is not the business database or the agent itself.

### 23. What is AgentCore Memory used for?

It stores optional, validated presentation preference events, such as language and detail level. It is not used as authoritative inventory, sales data or long-term conversational memory.

### 24. What is Strands?

Strands Agents SDK is the agent framework used inside the runtime to connect a model, instructions, structured outputs, hooks and tools. Deployed artifact evidence identified version 1.68.0.

### 25. Is it multi-agent, RAG or fine-tuned?

No. The inspected implementation is a single agent. It uses tool retrieval, not a vector search or RAG pipeline; I found no fine-tuning implementation or Bedrock Knowledge Base integration in this project.

## Intermediate questions (26–75)

### 26. What is Agentic AI?

It is an application pattern where a model can decide steps and use tools toward a goal. NovaMind implements a bounded single-agent version: tool selection for reads, with authorization and writes controlled outside the model.

### 27. Generative AI vs Agentic AI?

Generative AI produces content from inputs. Agentic AI adds a control loop that can select actions or tools and use their results. NovaMind uses a generative model inside a tool-using workflow.

### 28. LLM vs agent?

An LLM generates or interprets text. An agent wraps a model with instructions, state, tools and an execution loop. Strands provides that loop here.

### 29. Agent vs chatbot?

A chatbot may only respond with text. This agent can request structured retail reads, and the application manages durable command state. The tool and authorization boundaries are what make the integration operationally meaningful.

### 30. Agent vs deterministic workflow?

The agent handles ambiguous language and chooses relevant reads. Deterministic code handles permission decisions, arithmetic, command transitions and inventory writes. They complement each other; the model does not replace the workflow engine.

### 31. What is tool calling?

The model requests a named operation with schema-conforming arguments. The runtime/tool client executes it and returns results for another model turn. Tool permission must be enforced outside the prompt.

### 32. How does Strands choose tools?

Strands provides the registered tool definitions to the model and handles the tool-use cycle. The model proposes a call; the host executes only tools made available to that agent. NovaMind additionally enforces shop scope in trusted hooks and backend code.

### 33. Why structured output?

Typed output makes required fields and shape explicit. NovaMind uses Pydantic models such as `RetailAnswer`; it still validates stop reason, empty text and length because a schema alone does not guarantee factual correctness.

### 34. How autonomous is it?

Only within the read question task. It can choose from four read tools, but cannot authorize itself or commit stock changes. This constrained autonomy is deliberate.

### 35. How do hooks help?

Strands hooks run around tool events. `RetailContext` overwrites model-supplied shop, command, lease and execution fields before a call, and after-call hooks capture financial evidence. The tools Lambda revalidates authority independently.

### 36. How are prompts structured?

The system prompt states the BI role, evidence limits, no fabricated facts, no mutation claims and response constraints. Trusted business-date context and validated preference fragments are appended. Prompt rules guide behavior but are not authorization controls.

### 37. What is hallucination and how do you reduce risk?

It is generated content unsupported by the actual evidence. I constrain tool use, tell the model to report missing data, preserve tool output, use deterministic reports for financial details and return a safe error when evidence or structured output is incomplete.

### 38. Explain Amazon Bedrock.

Bedrock is the managed AWS service through which the application invokes foundation models. NovaMind configures the Amazon Nova 2 Lite US inference profile. I use it for inference, not model training.

### 39. What is a foundation model?

A pretrained general-purpose model that can perform tasks like language understanding and generation. Nova 2 Lite interprets retail questions and generates responses in this project.

### 40. Why Nova 2 Lite?

It is the selected model configured in the runtime and verified active under the US inference profile. My choice was based on project availability and the intended application scope; I do not claim benchmark superiority or quantified savings.

### 41. What is an inference profile?

It is a Bedrock model identifier/configuration that routes inference to supported model destinations. The deployed profile was `us.amazon.nova-2-lite-v1:0`, active across the configured US regions found in the audit.

### 42. What does cross-region inference mean here?

The profile can route a request among supported regions. The audit listed `us-east-1`, `us-east-2` and `us-west-2`. It does not mean the application replicates its DynamoDB data to those regions.

### 43. How do you manage token limits?

The agent sets `max_tokens=2000`; the final retail answer rejects a `max_tokens` stop reason, missing structured output, empty reply or reply over 4,000 characters. Financial evidence assembly also has response length limits. These safeguards do not prevent every omission.

### 44. How do you handle model latency?

The API stores a command and returns control rather than waiting for the full model round trip. SQS and a dispatcher handle processing; the browser polls status and can resume checking. I would use measured percentiles and traces before proposing a latency target.

### 45. Is the model fine-tuned?

No fine-tuning workflow or custom model training appears in the inspected project. The application configures an existing Bedrock model and supplies prompts and tools.

### 46. Is RAG used?

No vector database or retrieval-augmented document pipeline was found. The agent retrieves structured operational records through MCP tools, which is tool-based data access rather than a RAG knowledge base.

### 47. Why not Bedrock Agents?

This implementation uses Strands in AgentCore Runtime because the application owns the agent loop and hooks in Python. Bedrock Agents is a separate managed agent product. I would compare operational needs and integrations rather than say one is always better.

### 48. AgentCore vs Bedrock?

Bedrock provides model inference. AgentCore provides infrastructure for hosting agents, exposing tools through Gateway and managing memory. NovaMind uses both: Bedrock for Nova inference and AgentCore Runtime/Gateway/Memory for application execution boundaries.

### 49. AgentCore vs Lambda-only hosting?

Lambda can host many request handlers, but this project uses AgentCore Runtime as the agent execution service. Runtime provides an agent-focused invocation environment. A Lambda-only alternative could work, but would require designing agent lifecycle and operational behavior within that service.

### 50. What does Runtime V5 mean?

It is the deployed AgentCore Runtime version observed in the audit. The runtime was READY, configured for Python 3.13 and HTTP. I should not conflate runtime version V5 with the Strands or MCP package versions.

### 51. How is the runtime package deployed?

`scripts/build_agent.py` uses uv to install hash-pinned dependencies for Python 3.13 on `aarch64-manylinux2014`, copies agent Python files, and removes caches. CDK packages that directory as an S3 asset referenced by the Runtime definition.

### 52. Is ARM64 verified?

The build script targets ARM64-compatible wheels. The Runtime audit confirms Python 3.13 and the matched deployed asset; I would inspect the Runtime deployment configuration/artifact architecture before claiming a separate runtime architecture field was independently observed.

### 53. What is MCP?

MCP standardizes how an application discovers and invokes tools and other context capabilities. Here, it lets Strands discover retail tool schemas from AgentCore Gateway instead of hard-coding each integration as a bespoke model function.

### 54. Host, client and server in this application?

The NovaMind agent application is the MCP host. Strands' `MCPClient` is the client. AgentCore Gateway serves the MCP endpoint and routes the target call to the tools Lambda.

### 55. What is JSON-RPC 2.0?

It is a request/response protocol with method names, parameters and IDs in JSON. MCP methods such as `initialize` and `tools/list` use this message model. HTTP transport carries the exchange in this deployment.

### 56. Why Streamable HTTP?

It is an MCP HTTP transport that supports streaming-capable exchanges. The deployed Gateway's stateless endpoint accepted the JSON-RPC calls over HTTP; notifications returned HTTP 202 with an empty body.

### 57. Explain the MCP handshake.

The client sends `initialize` with a supported protocol version and client capabilities. The server returns the negotiated version and capabilities. The client sends `notifications/initialized`, then sends `tools/list` using the negotiated `MCP-Protocol-Version` header.

### 58. What caused “No compatible MCP version: []”?

The message came from an earlier verification attempt. The later signed handshake succeeded, so it was not an empty registered tool set or IAM rejection. The likely problem was initialization/version context or missing negotiated header; the exact earlier client request was not preserved, so I call that a likely cause, not a proven root cause.

### 59. MCP vs REST?

REST exposes application resources and endpoints designed by an API owner. MCP standardizes tool discovery and invocation for model-connected applications. NovaMind uses regular HTTP APIs for the web client and MCP for agent-to-tool access.

### 60. MCP vs model function calling?

Function calling is a model interface for expressing a structured tool request. MCP defines a protocol for clients to discover and call tools across a service boundary. The model can request a tool; the host/client and Gateway perform the actual protocol execution.

### 61. MCP vs A2A?

MCP focuses on a model application accessing tools/context. A2A focuses on agent-to-agent communication. NovaMind has one agent and uses MCP for tools; it does not implement A2A or a multi-agent topology.

### 62. List the four tools.

`find_products` searches catalog candidates; `get_inventory` reads current stock; `get_sales_summary` returns date-range recorded sales; `get_reorder_insights` compares stock and threshold with recent recorded demand. They are read-only.

### 63. What does `find_products` accept and return?

It accepts a search query along with trusted execution context. The backend searches the authorized shop catalog by SKU, name, alias or category, returns candidates and indicates bounded/truncated results. It does not guess a canonical product on behalf of the user.

### 64. What does `get_inventory` do?

It accepts an optional SKU plus trusted command context. The handler validates the command lease and shop membership, then reads current inventory from DynamoDB for the selected SKU or bounded shop list. The response can indicate incomplete evidence; it does not mutate stock.

### 65. What does `get_sales_summary` do?

It accepts `from_date`, `to_date`, optional SKU and trusted context. The backend reads daily shop/SKU aggregate records from DynamoDB and returns INR values represented as integer paise plus recorded-day coverage. Date windows are bounded to 31 days.

### 66. What does `get_reorder_insights` do?

It accepts optional SKU and trusted execution context. The backend compares current inventory and reorder threshold against recorded recent sales. It returns suggested units and completeness indicators, not a forecast or purchase order.

### 67. What are the tool outputs?

The Gateway schemas describe tool inputs, while Lambda returns JSON data such as catalog candidates, stock rows, daily aggregates, totals, truncation or missing-data indicators, and reorder metrics. I would inspect the analytics contract before promising a specific field in an interview.

### 68. How is a tool authorized?

Gateway requires IAM authorization for the caller. The runtime overwrites execution fields, and the tools Lambda checks the current command and lease and verifies shop membership for the actor before reading data. Model-supplied identity is not trusted.

### 69. Why read-only tools?

Read tools let the agent ground explanations in current authorized records. Writes have higher impact and ambiguous natural-language interpretation, so NovaMind requires a person to review a proposal and a deterministic service to apply it.

### 70. What is AgentCore Memory storing?

Validated preference snapshots, such as preferred response language (`en`, `hi`, `mr`) and detail (`brief`, `standard`, `detailed`). It does not store chat transcripts or retail facts by design.

### 71. How are preferences scoped?

The helper derives event scope from actor and shop identifiers, and the dispatcher checks current membership before reading. Scope uses hashes rather than writing raw identity into Memory identifiers. Cross-user isolation has not been independently live-tested.

### 72. What does seven-day retention mean?

The Memory resource has `eventExpiryDuration` of seven days. Clearing preferences appends an empty snapshot for future reads; old events are not physically erased immediately and expire under the retention configuration.

### 73. What if Memory is unavailable?

Memory is optional. The dispatcher catches preference lookup failures, logs a generic warning and proceeds without preferences. It does not inject stale cached preference data.

### 74. What is DynamoDB single-table keying here?

The key helper uses a shop partition such as `SHOP#<shop>` and sort-key prefixes for item types, including SKU, inventory, command and daily aggregates. Membership uses user-scoped keys. The exact access patterns are encoded in `src/shared/keys.py` and handlers.

### 75. Why DynamoDB?

The system uses key-value and range/prefix access patterns by shop, supports conditional writes and transactions, Streams for events, and a state index for reconciliation. A relational database could be a better fit for ad hoc joins or complex reporting, but would change operational and transaction design.

## Advanced questions (76–115)

### 76. Explain the key design.

Shop records share a `SHOP#` partition with type-prefixed sort keys, such as `SKU#...` and `AGG#DAY#...`. Commands use a command sort key and the command-state index adds a recon bucket/time key. Membership records are keyed by user/shop. This favors known shop-centric reads; it is not a universal relational schema.

### 77. What is the secondary index for?

`CommandStateIndex` has `GSI1PK` and `GSI1SK` and supports queries for due publish, dispatch and lease recovery buckets. It lets reconciliation find eligible command states without scanning the full table.

### 78. Strong vs eventual consistency?

Strong reads return the latest committed item from the base table where requested; GSIs are eventually consistent. `get_command` uses a consistent base-table read. A reconciliation GSI query is a snapshot candidate, so the handler rereads and condition-checks the current item before acting.

### 79. Why DynamoDB Streams?

Streams provide change notifications from the command table to the publisher. The publisher filters for eligible command images, rereads command state and sends only pending accepted/confirmed work to SQS. It reports failed stream sequence numbers for retry.

### 80. Why SQS FIFO?

FIFO provides ordering within a shop message group and deduplication behavior for the command identifier. It buffers work and decouples the API from the slower model/tool workflow. At-least-once delivery still requires idempotent handlers.

### 81. What is at-least-once delivery?

A message may be delivered again if acknowledgment fails or processing is retried. The dispatcher therefore checks command state, claims a conditional lease and makes transaction effects idempotent; the queue alone does not promise exactly-once business effects.

### 82. How does idempotency work?

The API derives/validates an idempotency key and stores it with the command under an actor/shop scope. Repeated identical requests can return the same command; conflicting reuse is rejected. Transaction updates also use command IDs and conditions to prevent duplicate movements.

### 83. What is an execution lease?

It is a time-bounded claim on a command. `acquire_lease` conditionally advances an epoch and records expiry/context, so two workers cannot both own the same valid attempt.

### 84. What is fencing?

An epoch is a monotonically advancing attempt generation. A stale worker with an older epoch fails conditional completion/mutation checks even if it resumes after its lease expired.

### 85. How are atomic inventory updates applied?

`apply_inventory_movement` normalizes lines, loads/validates catalog and current stock, calculates deterministic values and builds DynamoDB transaction actions. Conditions guard expected stock and command/lease state; the transaction commits movement, aggregates and inventory atomically or fails as a unit.

### 86. How do retries work?

Lambda event source mappings report failed records for retry; FIFO handling returns the failed record and subsequent records to preserve order. SQS redelivery may occur. Reconciliation reschedules eligible commands with backoff and fails exhausted work according to its logic. Actual deployed mapping/schedule status must be checked separately.

### 87. What is a DLQ?

A dead-letter queue receives messages that exceed the source queue's receive/redrive policy. Operators can inspect and decide how to remediate, but redriving should follow diagnosis because replay can have business effects. Do not blindly replay mutations.

### 88. Why reconciliation as well as Streams?

Streams are prompt event delivery; reconciliation can recover state where publication or dispatch did not complete as expected. Both use idempotency/conditions to handle races. Reconciliation is a repair path, not a replacement for the primary event path.

### 89. What if frontend polling stops?

The frontend only stops asking for status. The accepted command remains in the ledger/queue and can continue in backend services. On return, the UI can check status again. Cancellation would require an explicit backend state transition and worker cooperation, which the polling pause does not perform.

### 90. What is a financial evidence hook?

`FinancialEvidence` tracks calls to sales/reorder tools, captures their results, validates data and assembles deterministic reports. It checks date scope, currency, daily uniqueness, totals and quantity reconciliation. It can return `AI_RESPONSE_INCOMPLETE` when evidence is invalid or missing.

### 91. How do you represent money?

Sales amounts are integer paise, avoiding binary floating-point currency arithmetic. Formatting divides by 100 and presents INR with two decimal places and Indian digit grouping. Validation rejects negative or fractional-paise values.

### 92. How are dates interpreted?

`business_date_context` derives today's date in `Asia/Kolkata`, names yesterday, and provides prior complete 7/14/30-day windows. The agent must convert relative wording into exact tool dates. Analytics independently validates inclusive windows; a prompt alone cannot make an incorrect range impossible.

### 93. How does reorder math work?

The analytics code derives average recorded daily units from the configured historical days, scales it to a cover target, compares it with reorder threshold, then subtracts stock and rounds up to whole units. Missing stock/threshold and truncation are surfaced. It is a heuristic, not a forecast or lead-time plan.

### 94. What is the financial scaling incident?

Project history identifies an answer where ₹71,228 was rendered as ₹7,122.80. The likely class of defect is a factor-of-ten presentation/transcription error, but the saved Phase 11I.6 audit does not reproduce the old answer or establish its root cause independently. The engineering response is integer-paise source data, deterministic formatting/report assembly and checks that totals reconcile with daily rows. I should say this transparently rather than claim a new reproduction.

### 95. What are the limits of financial guardrails?

They validate captured tool evidence and deterministic report construction, but cannot guarantee that the model called the intended tool or answered every part of the user's question. If no tracked financial tool call happens, the finalizer can leave the original response. Missing source records also remain missing; validation cannot invent them.

### 96. How are incomplete outputs handled?

`_finalize_retail_answer` rejects a max-token stop, wrong structured type, blank reply or excessive length. The financial hook rejects unsuccessful, ambiguous or inconsistent evidence. The dispatcher marks incomplete results failed rather than persisting a normal answer.

### 97. Why not trust JSON output schemas?

Schemas constrain structure, not truth. A well-formed number can still be wrong or out of scope. I validate semantics, scope, data consistency and completeness after structured parsing.

### 98. How do you prevent prompt injection from changing scope?

The model is not the source of actor/shop/lease authority. The dispatcher supplies trusted fields, hooks overwrite model-supplied values, and the tools Lambda independently verifies command lease and membership. Prompt instructions are not the security boundary.

### 99. Why is JWT insufficient for shop access?

JWT proves an authenticated identity and claims, not current membership in every requested shop. The backend uses the subject to load the membership record and checks role/permission for that shop.

### 100. Authentication vs authorization?

Authentication establishes who the caller is; authorization decides what that caller may do. Cognito/JWT authenticates the API request, while membership and role checks authorize shop-specific operations.

### 101. OAuth authorization code with PKCE?

The browser obtains an authorization code and proves possession of a per-request verifier when exchanging it, reducing code interception risk for a public client that cannot keep a secret. The frontend validates the callback flow and sends an access token to protected APIs.

### 102. Access token vs ID token?

An access token authorizes API access and scopes; an ID token describes the authenticated user to the client. NovaMind's API expects access-token claims (`token_use=access`) for the session identity and API Gateway validates JWTs.

### 103. What is SigV4?

AWS Signature Version 4 signs an HTTP request using AWS credentials, service and region so AWS can authenticate and verify request integrity. `GatewaySigV4` signs Gateway calls for service `bedrock-agentcore` in the configured region. The secret values are never logged or committed.

### 104. Explain IAM boundaries.

The runtime role invokes its configured Bedrock profile and Gateway; the Gateway role invokes the tools Lambda; the tools Lambda reads authorized DynamoDB data. The web/dispatcher roles have different duties, with transaction effects isolated from model tool access. The audit did not complete a full least-privilege review.

### 105. What is CloudFront OAC?

Origin Access Control lets CloudFront authenticate to a private S3 origin. The bucket can block public access and permit reads through the distribution rather than exposing the website bucket directly.

### 106. Why API Gateway HTTP API?

It provides an HTTPS API front door with JWT authorization and routes to Lambda. HTTP API fits this project's browser API needs; a REST API may offer other features but can add different cost and configuration trade-offs.

### 107. Why React and TypeScript?

React supports the interactive dashboard, assistant and command review views. TypeScript helps catch shape errors across API responses and UI state. The app uses Vite for local development/build.

### 108. How does the UI represent asynchronous progress?

It displays command status and polls every two seconds in `frontend/src/api.ts`. The Copilot view shows progress and a paused state. The status text explicitly says pausing polling does not cancel AWS execution and allows checking status again.

### 109. What is CDK synthesis?

CDK code constructs a resource graph and synthesizes CloudFormation templates. Synthesis is a local artifact generation step; deployment submits a change set/API operations and changes AWS state. I keep these separate and inspect diffs before deployment.

### 110. What is an ARM64 packaging concern?

Native Python dependencies must match the runtime architecture, ABI and Python version. The build script downloads hash-verified binary wheels for `aarch64-manylinux2014`, Python 3.13 rather than reusing Windows-installed packages.

### 111. What is eventual consistency risk in reconciliation?

A GSI query can return a stale candidate. Reconciliation rereads the base item and checks bucket/sort state before sending or rescheduling. Conditional writes handle races that occur after the reread.

### 112. What is a race on last item of stock?

Both commands can read the same quantity, but each transaction conditions on expected stock/lease state. Only a transaction whose condition still holds can commit; the other fails and should report a controlled error rather than oversell.

### 113. Which observability is enabled?

CloudWatch logs exist for Runtime and Lambda; X-Ray trace identifiers appear in Lambda reports. The evidence demonstrated overlapping successful invocation windows. I do not claim full AgentCore Observability or per-tool historical attribution.

### 114. What do the security audit numbers mean?

The saved audit records 31 AWS infrastructure/security checks passing, including selected JWT routes, S3/CloudFront controls, runtime/Gateway readiness, DynamoDB PITR and queue encryption. It does not certify the system and lists live Editor/Viewer, Memory isolation, full least privilege, expired proposal rejection and duplicate replay as untested.

### 115. How does upstream attribution work?

The repository says it derives from `ozmane1/corner-shop-ai`, Part 4 baseline `c9d71fa46fc768d5dacf3c0477e863fbef6226c0`, and retains the upstream MIT license. I describe the NovaMind extensions as my contribution without claiming that upstream code or history is mine.

## Scenario questions (116–150)

### 116. Runtime is unavailable. What happens?

The dispatcher invocation fails and reports the queue item as failed for retry. The command remains durable; queue retry and reconciliation can recover work, subject to active configuration. I would inspect command status, Lambda logs, Runtime health and queue age before redriving anything.

### 117. Bedrock returns a max-token response.

The retail finalizer detects `stop_reason == "max_tokens"` and returns an incomplete-response error. The dispatcher records failure. I would inspect prompt/evidence size and model limits, then improve bounded output rather than treat a partial report as complete.

### 118. An MCP tool returns an error.

The model instructions say not to claim success. Financial evidence validation rejects unsuccessful tool results. The exact behavior depends on the Strands tool cycle and returned error shape; I would check the command and runtime/tool logs, and avoid retrying a write because MCP tools are read-only.

### 119. User asks for another shop's data.

The API resolves membership for the requested shop and denies access if it is absent or inactive. For an agent call, the dispatcher validates again and the tool boundary independently checks lease and membership. I would verify denial logs without logging sensitive request content.

### 120. SQS delivers the same command twice.

The dispatcher reads current command state, avoids already-terminal work and acquires a conditional lease. A duplicate cannot normally obtain the same live epoch. Mutation writes also use command/lease conditions and idempotent keys.

### 121. Two users sell the final unit at once.

Both proposals can exist, but the deterministic transaction conditions on current inventory and serializes conflicting updates. One can commit; the other gets a condition/insufficient-stock failure and must be reviewed. I would test this with concurrent integration attempts before claiming live race behavior.

### 122. User confirms an expired proposal.

The confirmation handler checks expiry, state and proposal hash and should reject invalid confirmation. Local tests cover expired/tampered proposal behavior in the recorded suite; the security audit still lists expired proposal rejection as not independently live-verified.

### 123. Browser closes during execution.

The backend command continues. On return, the user can select the shop and check command status; polling did not control the worker's lifetime.

### 124. User double-clicks Confirm.

The API idempotency and command status/proposal conditions should prevent duplicate acceptance, and the dispatcher transaction has conditional idempotency guards. A full live mutation replay test was not performed, so I would present this as implemented contract plus local coverage, not live proof.

### 125. DynamoDB throttles.

The affected Lambda call may fail and be retried by its trigger/queue path; conditional and idempotent logic must make retry safe. I would inspect throttling metrics, retry age, backoff, table capacity mode and hot partition patterns before increasing capacity.

### 126. The model reports incorrect revenue.

Financial tool evidence should be captured and assembled deterministically; scope and totals are checked. I would compare the response with stored paise aggregates and tool results. A hallucination outside the tracked report path remains possible, so I would preserve a user-facing correction and improve coverage rather than imply total prevention.

### 127. Memory is unavailable.

The question can proceed without preferences. The dispatcher emits a generic warning and avoids stale preference fallback. The answer should remain grounded in authorized MCP data.

### 128. User changes shops while a question runs.

The command's shop is fixed at acceptance and bound into trusted context; changing the UI selection should not rewrite it. The API should check authorization again for status retrieval. I would inspect the command ID and shop-scoped authorization before returning the result.

### 129. Model supplies a malicious shop ID.

The Strands before-tool hook overwrites the model value with dispatcher-supplied context, and Lambda independently verifies the command/lease and membership. Therefore prompt text cannot grant access by naming a shop.

### 130. Message reaches the DLQ.

I would inspect receive count, failure reason and command state, redact sensitive payloads, decide if the underlying cause is resolved, then use a controlled redrive procedure. I would not automatically replay a business mutation.

### 131. How would you scale to thousands of stores?

I would measure throughput and hot-key patterns, shard or redesign access patterns if a few shops dominate, use per-shop FIFO groups carefully, set concurrency limits, review Bedrock quotas and Lambda scaling, and load-test authorization and transaction contention. I would not promise current capacity without measurements.

### 132. How would you improve observability?

I would add structured correlation IDs across API command, queue message, Runtime invocation and Lambda calls, plus safe tool-name/status/duration events. I would exclude prompts, tokens, raw customer data and execution secrets. Then I would add metrics/alarms for command age, retries, DLQ depth, incomplete outputs and tool failures.

### 133. How would you reduce cost?

First measure Bedrock tokens, Lambda duration, Gateway/tool calls, CloudWatch ingestion, SQS and CloudFront usage. Then bound tool results and prompts, cache only safe catalog reads if freshness permits, avoid unnecessary model turns, tune retention and set budget alerts. The existing budget alert is not a hard cap.

### 134. How would you add an MCP tool safely?

Define a narrow schema and bounded result, add a Lambda handler branch, enforce the same trusted command/lease/membership checks, grant only required IAM permissions, register the Gateway schema, write tests for cross-shop and malformed input, then synthesize and review a change set. Verify with `tools/list` and safe test data before release.

### 135. Why one agent rather than multiple?

The current task set is small enough for one agent and four tools. Multiple agents would add coordination, authorization and failure complexity without demonstrated benefit. I would split only when isolated responsibilities and measured performance justified it.

### 136. What if the user asks for products beyond the result limit?

Tools expose truncation and catalog bounds; the prompt says to report missing/truncated evidence. The response may still omit products or exceed a requested count, which is a known limitation. I would paginate or ask for a SKU and add output completeness checks.

### 137. What if data is missing for one day?

The report shows recorded-day coverage and explicitly states that missing dates do not establish zero sales. I would explain the coverage and avoid interpreting absent aggregates as proof of no sales.

### 138. What if a preference includes prompt injection text?

The preference helper accepts only enumerated language and detail values and maps them to fixed prompt fragments. Arbitrary text is not appended. I would add negative tests for unexpected keys and values.

### 139. What if someone calls the MCP endpoint without IAM permission?

The Gateway AWS_IAM authorizer should reject unsigned/unauthorized calls. The live audit verified authenticated discovery; security checks observed IAM configuration. I would test anonymous rejection with an explicitly approved, non-mutating integration check and inspect status without exposing credentials.

### 140. What if a dispatcher lease expires during a long model request?

Another worker may advance the epoch. The original worker's completion condition should fail with its stale epoch, preventing it from overwriting newer command state. The agent read itself may have completed, but the result is not accepted as authoritative for the stale lease.

### 141. What if an event source mapping is disabled?

New stream records will not flow through that mapping. I would check CloudFormation and Lambda mapping status, backlog/stream age, publisher schedule/reconciliation configuration, and command state. The project audit has observed mappings disabled in some verification contexts, so I must check the live value.

### 142. How would you add cancellation?

I would define a cancellable command transition and race-safe worker checkpoints, and decide which states are still cancellable. The UI's stop-waiting button is not cancellation today. A queued or running mutation needs especially careful cancellation semantics to avoid claiming cancellation after commit.

### 143. How would you test a real transaction safely?

Use an isolated synthetic shop and known SKU, confirm expected starting quantity and permissions, submit a unique idempotent proposal, inspect the exact preview, confirm once, and verify movement, aggregate and inventory records plus command status. Capture cleanup/restore plans and do not use real inventory without owner approval.

### 144. How would you test cross-shop isolation?

Create two synthetic shops and memberships with distinct roles, authenticate as each test actor, request the other shop through API and tool contexts, and assert denial without leaking whether sensitive records exist. Run both unit/integration and live tests; label each result separately.

### 145. Is the app production-ready?

I would not claim full production readiness or certification. Selected dev resources and controls were verified, but role combinations, Memory isolation, full IAM review, expiry/replay and operational load behavior still need validation. Production readiness also depends on data governance, monitoring, incident response and cost controls.

### 146. Did you build it completely from scratch?

No. It is a derivative of the MIT-licensed `corner-shop-ai` project, and I preserve upstream attribution. I can explain the NovaMind-specific web, BI, governance and AWS integration work and identify what came from the upstream baseline.

### 147. How can you prove MCP is used?

The deployed Runtime configuration points to the Gateway URL, the package artifact contains MCP SDK 2.3.0, and a SigV4-authenticated live `initialize`/`notifications/initialized`/`tools/list` sequence negotiated `2025-03-26` and returned four tools. That proves discovery, not which historical tool ran for a particular logged request.

### 148. Can you prove which MCP tool ran historically?

Not for an individual historical call from the available CloudWatch logs. There are overlapping successful Runtime and tool Lambda events, but the logs omit tool names and payloads. I describe that as correlated execution evidence, not exact per-tool attribution.

### 149. Did you use AI coding assistants?

I should answer truthfully based on my actual workflow. A safe answer is: “I used development tools where appropriate, but I remain responsible for the system. I can walk through the authorization, command lifecycle, MCP handshake and financial checks directly in the source, and I validate changes with tests and AWS evidence.” I should not claim a tool-free process if that is untrue.

### 150. What would you redesign if starting again?

I would begin with observable end-to-end command correlation, explicit data contracts and threat boundaries, then add features behind independently testable read/write paths. I would plan live role, Memory isolation, expiry/replay and load tests early. I would keep the same core principle: let the model interpret and explain, while deterministic code owns permissions and mutations.

## Architecture diagrams

### Service overview

```mermaid
flowchart LR
  Browser[React + TypeScript]
  CF[CloudFront HTTPS]
  S3[Private S3 origin]
  Cognito[Cognito PKCE]
  API[API Gateway HTTP API<br/>JWT]
  Web[Web API Lambda]
  DB[(DynamoDB<br/>business + command ledger)]
  Stream[DynamoDB Streams]
  Pub[Publisher Lambda]
  Q[SQS FIFO + DLQ]
  Disp[Dispatcher Lambda]
  Runtime[AgentCore Runtime V5<br/>Strands + Nova 2 Lite]
  GW[AgentCore Gateway<br/>MCP / IAM SigV4]
  Tools[Read-only tools Lambda]
  Memory[AgentCore Memory<br/>optional preferences]
  Browser --> CF --> S3
  Browser --> Cognito
  Browser -->|JWT API request| API --> Web
  Web --> DB
  DB --> Stream --> Pub --> Q --> Disp
  Disp -->|Question only| Runtime --> GW --> Tools --> DB
  Disp -. optional validated preferences .-> Memory
  Disp -->|Confirmed mutation only| DB
```

### Question and transaction flows

```mermaid
sequenceDiagram
  actor User
  participant UI as React UI
  participant API as API Gateway + Web API Lambda
  participant DB as DynamoDB
  participant Pipe as Streams / Publisher / SQS FIFO
  participant D as Dispatcher
  participant R as AgentCore Runtime / Strands
  participant G as AgentCore Gateway (MCP)
  participant T as Tools Lambda
  User->>UI: Ask shop question
  UI->>API: Access token + request
  API->>DB: Membership check; create idempotent command
  DB-->>Pipe: Stream command state
  Pipe->>D: Deliver command
  D->>DB: Acquire lease / epoch
  D->>R: Invoke with trusted context
  R->>G: MCP tool discovery / read request
  G->>T: Invoke read-only target
  T->>DB: Recheck scope and read data
  T-->>R: Structured evidence
  R-->>D: Validated answer
  D->>DB: Persist terminal result
  UI->>API: Poll command status
  API-->>UI: Render saved answer
  User->>API: Separately prepare and confirm exact proposal
  API->>DB: Validate proposal, role, expiry, idempotency
  Pipe->>D: Deliver confirmed command
  D->>DB: Apply deterministic conditional transaction
```

## Source code walkthrough

| Path | Responsibility and interview point |
|---|---|
| [agent/main.py](agent/main.py) | AgentCore app entrypoint; routes `retail_question` to `answer_retail`, blocks the legacy mode when `RETAIL_ONLY=true`. |
| [agent/shop_agent.py](agent/shop_agent.py) | Strands agent, `BedrockModel`, `RetailContext`, preference prompt, date context, MCP discovery and response finalization. |
| [agent/sigv4.py](agent/sigv4.py) | `GatewaySigV4.auth_flow` signs HTTP requests for `bedrock-agentcore` in the configured region. |
| [agent/financial_evidence.py](agent/financial_evidence.py) | Validates successful tool response shape, sales range/currency/daily reconciliation and builds deterministic reports. |
| [src/shared/keys.py](src/shared/keys.py) | Builds shop, SKU, inventory, command, aggregate, idempotency and membership keys. |
| [src/shared/auth.py](src/shared/auth.py) | `authorize_shop` resolves active membership and permission. |
| [src/shared/retail_analytics.py](src/shared/retail_analytics.py) | Product search, paise formatting, sales summary and reorder calculations. |
| [src/shared/retail_memory.py](src/shared/retail_memory.py) | Validates preference enums and saves/reads scoped Memory events. |
| [src/tools/handler.py](src/tools/handler.py) | `retail_handler` validates trusted context for the four read tools; `apply_inventory_movement` is a deterministic transaction helper, not an MCP tool. |
| [src/commands/handler.py](src/commands/handler.py) | Creates/validates commands, confirms proposals, acquires leases, publishes, reconciles and updates state. |
| [src/dispatcher/handler.py](src/dispatcher/handler.py) | `_ask_retail`, `handle_command` and `command_handler`; separates read questions from confirmed movements. |
| [src/webapi/handler.py](src/webapi/handler.py) | Parses claims/input, authorizes API actions and serves inventory, sales, preferences and commands. |
| [infra/agent_runtime.py](infra/agent_runtime.py) | Defines AgentCore runtime, Python version, model environment and deployment artifact. |
| [infra/gateway.py](infra/gateway.py) | Declares Gateway and four retail tool schemas, IAM authorizer and Lambda MCP target. |
| [infra/foundation_stack.py](infra/foundation_stack.py) | Composes application resources, roles, event plumbing and optional dev Memory. |
| [infra/web_hosting.py](infra/web_hosting.py) | Private S3/CloudFront web hosting constructs. |
| [frontend/src/api.ts](frontend/src/api.ts) | Authenticated API requests and command status polling. |
| [frontend/src/main.tsx](frontend/src/main.tsx) | Dashboard, workspace and transaction review/confirmation UI. |
| [frontend/src/Copilot.tsx](frontend/src/Copilot.tsx) | Copilot and processing/polling state presentation. |
| [tests/](tests/) | Unit/contract and CDK assertions; local evidence is not equivalent to live AWS integration tests. |
| [scripts/build_agent.py](scripts/build_agent.py) | Hash-pinned ARM64/Python 3.13 agent dependency packaging. |

### Small code excerpts to explain

The runtime intentionally routes retail BI explicitly:

```python
if isinstance(payload, dict) and payload.get("mode") == "retail_question":
    return answer_retail(payload)
```

The write branch does not invoke the agent:

```python
if kind in MUTATION_KINDS:
    authorize_shop(..., "inventory.write")
    # Validate proposal and confirmation, then apply deterministic movement.
    tools.apply_inventory_movement(...)
elif kind == "QUESTION":
    authorize_shop(..., "inventory.read")
    result = _ask_retail(command)
```

These excerpts are shortened from [agent/main.py](agent/main.py) and [src/dispatcher/handler.py](src/dispatcher/handler.py); I should be ready to explain the surrounding validation and error handling.

## Project evidence and limitations

### Dated evidence available

- **Phase 11I.6 technology proof, 2026-12-02:** Runtime V5 READY; Strands 1.68.0 and MCP SDK 2.3.0 matched to the deployed asset; active Nova 2 Lite US profile; ACTIVE Memory with seven-day expiry; signed MCP handshake negotiated `2025-03-26`; four tools discovered; correlated CloudWatch Runtime and tool Lambda events.
- **CloudWatch limitation:** the captured logs do not give exact MCP tool names, arguments or results for historical calls. Overlapping timestamps support correlation but not individual tool attribution.
- **Security audit, 2026-12-02:** 31/31 listed AWS checks passed. The report separately lists live Editor/Viewer RBAC, cross-user Memory isolation, full IAM least-privilege review, expired proposal rejection and duplicate mutation replay as untested.
- **Local regression evidence:** a saved Phase 09B log records 165 tests passed. The project has a historical 208-test result reported in project audit material, but I did not freshly run it for this guide and the exact final report was not found among the targeted log checks. Cite 208 only as a historical report, not current status.
- **Earlier model configuration regression:** a saved Phase 10B log has one failure asserting an older Claude model default after the project had moved to Nova 2 Lite. Later deployment evidence verifies the Nova model configuration; do not present that old test run as a passing final suite.
- **Functional scenarios:** project tests and audit notes cover command contracts, proposals, leases, RBAC logic, tool schemas, analytics and Memory helpers. A scenario name in a test is not evidence that the same flow was exercised in AWS.

### What I should not overclaim

I should not say that every MCP tool was individually executed in production, that all user roles or cross-user Memory isolation passed live tests, that the platform is enterprise-certified, that a historical financial bug was freshly reproduced, or that 208 tests passed in the latest run. I should distinguish tool discovery from tool invocation, code-level tests from live checks, and configured services from actively exercised paths.

## Rapid revision

### Top 30 must-remember prompts

Practise questions **1–15**, then **13**, **14**, **25**, **35**, **43**, **57**, **58**, **62–66**, **68**, **72**, **81–90**, **94–104**, **114–115**, **122**, **129**, **140**, **147–150**. For each, lead with the answer, name the relevant boundary, then say what evidence supports it.

### One-line service map

| Service | NovaMind role |
|---|---|
| CloudFront | HTTPS delivery for the SPA |
| S3 | Private static website origin |
| Cognito | Browser OAuth/PKCE identity |
| API Gateway HTTP API | JWT-protected API routing |
| Lambda | Web API, publisher, dispatcher and tools handlers |
| DynamoDB | Shop records and durable command state |
| DynamoDB Streams | Command change notifications |
| SQS FIFO | Ordered per-shop asynchronous delivery |
| SQS DLQ | Quarantine repeatedly failing messages |
| EventBridge | Scheduled reconciliation trigger where enabled |
| Bedrock | Nova 2 Lite inference |
| AgentCore Runtime | Hosts/invokes Strands application |
| AgentCore Gateway | IAM-protected MCP tool boundary |
| AgentCore Memory | Optional preference events, seven-day expiry |
| IAM | Service roles and SigV4 authorization |
| CloudWatch | Runtime/Lambda logs and operational signals |
| CDK | Defines cloud resources in Python |
| CloudFormation | Synthesized deployment/resource management |

### Runtime vs Gateway vs Memory

**Runtime runs the agent. Gateway exposes and authorizes tools. Memory stores optional preference events.** Bedrock supplies model inference; Strands orchestrates the application.

### MCP handshake and tool list

`initialize` → negotiated version `2025-03-26` → `notifications/initialized` → `tools/list` with `MCP-Protocol-Version` → four read tools. Authentication: IAM SigV4 for `bedrock-agentcore`.

### Four tools

`find_products` = catalog candidates; `get_inventory` = current stock; `get_sales_summary` = bounded recorded sales; `get_reorder_insights` = heuristic suggestions from stock and recorded demand.

### Security and governance

JWT authenticates; membership authorizes. Runtime context is trusted, model context is not. Tools read only. Human confirms; deterministic code writes. Conditional transactions and idempotency make retries safer.

### Numbers and caveats

Runtime **V5** · Strands **1.68.0** · MCP SDK **2.3.0** · protocol **2025-03-26** · tools discovered **4/4** · AWS security checks **31/31** · technology checks **8 verified** · historical backend test report **208** (not freshly run for this guide). Exact historical MCP tool attribution unavailable. Cross-user Memory and live Editor/Viewer checks skipped.

### Glossary

| Term | Meaning |
|---|---|
| Agent | Model plus tool loop and execution context |
| MCP | Model Context Protocol |
| JSON-RPC | JSON request/response procedure-call format |
| SigV4 | AWS request-signing authentication scheme |
| RBAC | Role-based access control |
| PKCE | Proof Key for Code Exchange |
| JWT | JSON Web Token |
| FIFO | First-in, first-out queue ordering |
| DLQ | Dead-letter queue |
| Idempotency | Repeating an operation does not create an extra effect |
| Lease | Time-limited command ownership |
| Fencing epoch | Generation number that rejects stale workers |
| INR/paise | Indian rupee and its 1/100 minor unit |
| OAC | CloudFront Origin Access Control |
| IaC | Infrastructure as Code |
| RAG | Retrieval-Augmented Generation; not implemented here |

## Seven-day study plan

| Day | Focus | Practise | Source review |
|---|---|---|---|
| 1 | Business problem and pitch | 1–4, 9–10; 30-second and 1-minute pitches | README, `frontend/src/main.tsx` |
| 2 | AWS architecture and lifecycle | 5–7, 12, 76–89 | `infra/foundation_stack.py`, `src/commands/handler.py`, diagrams |
| 3 | AgentCore, Bedrock and Strands | 21–25, 32–52, 90–97 | `agent/shop_agent.py`, `agent/main.py`, `infra/agent_runtime.py` |
| 4 | MCP and tools | 20, 53–69, 147–148 | `infra/gateway.py`, `agent/sigv4.py`, `src/tools/handler.py`, audit JSON |
| 5 | Security and distributed systems | 68–88, 98–105, 114, 119–130 | `src/shared/auth.py`, dispatcher/commands/tools, security audit |
| 6 | Source and troubleshooting | 10–15, 90–113, 131–144 | Walk the source table; explain one failure and one limitation |
| 7 | Mock interview and revision | Random 30 questions; practise concise follow-ups | Rapid revision and project evidence; correct unsupported claims |

## Upstream attribution

NovaMind AI is a derivative of [`corner-shop-ai`](https://github.com/ozmane1/corner-shop-ai) by Oz builds AI, using the Part 4 baseline recorded by the repository. The upstream MIT license and attribution are retained in [`LICENSE`](LICENSE). The upstream project's history and capabilities are not evidence of NovaMind deployment. I present my contribution as the NovaMind web BI, AWS integration, analytics, authorization, command governance, AgentCore/MCP work, financial evidence checks and associated testing, while acknowledging the inherited foundation.

---

**Built By Aamir**

---

## Portfolio v1.1 - Agentic Decision Intelligence

### Q1. Is this project just database extraction?

No. Database extraction is one component of the system.
The application interprets natural-language business objectives,
gathers evidence through MCP tools, proposes purchasing decisions
and validates the recommendations using deterministic Python logic.

### Q2. Explain a demonstrated agentic business decision.

A retailer requested replenishment of only 30 inventory units
across five critical products without specifying product names.

The deployed AgentCore Runtime V7 recommended:

| Product | Suggested purchase |
|---|---:|
| Shaving cream | 13 |
| Soybean oil | 5 |
| Multigrain bread | 5 |
| Rava | 4 |
| Curd | 3 |
| Total | 30 |

The selected products required 45 units of full replenishment,
but the recommendation respected the 30-unit constraint.

The agent acknowledged missing soybean oil sales records
instead of inventing demand figures.

### Q3. How do you prevent unsupported AI recommendations?

The financial evidence layer validates proposed decisions against
retrieved inventory evidence, SKU identities, replenishment limits
and applicable allocation constraints.

Unsupported recommendations are rejected rather than displayed
as verified business decisions.

### Q4. How does agent self-correction work?

The enhanced implementation supports one bounded correction
attempt for repairable decision-validation failures.

The corrected proposal must pass the same validation rules.
Invalid evidence and unsuccessful corrections fail safely.

The correction implementation passed local regression testing.
Whether correction was triggered in the successful live example
was not independently established through runtime traces.

### Q5. Is the application production-ready?

This is an AWS-deployed, production-oriented portfolio prototype,
not a commercially validated retail platform.

Verified milestones:

- 228 automated regression tests passed.
- CloudFormation stack reached UPDATE_COMPLETE.
- AgentCore Runtime V7 and its live endpoint reached READY.
- A constrained 30-unit allocation across five products succeeded.

Known limitations:

- Some natural-language allocation requests can fail validation.
- A live 17-unit allocation request returned AI_RESPONSE_INCOMPLETE.
- Candidate evidence can be incomplete or truncated.
- Recommendations are not guaranteed to be globally optimal.
- The agent recommends purchases without executing inventory changes.

### Q6. What did you learn from this enhancement?

Agentic AI engineering requires more than connecting an LLM to tools.

Reliable applications require evidence grounding, structured
decisions, deterministic validation, bounded correction,
observability, security and transparent failure handling.

Live validation date: December 3, 2026.
Portfolio release: v1.1.
