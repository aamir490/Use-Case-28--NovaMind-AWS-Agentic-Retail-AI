"""The shop agent: reads one WhatsApp message from the owner, acts on it with the shop's tools, and replies.

Part 3: understand ("sold 3 bread" -> intent, items, reply). Part 4: act. The stock and sales tools live behind
AgentCore Gateway (MCP, IAM auth); the agent records sales and deliveries and answers stock questions with real numbers.
Strands Agents + Claude Haiku 5.5 on Amazon Bedrock (EU inference profile).

Safety: the model never chooses which shop or message a tool touches. A hook overwrites shop_id, message_id and at
on every tool call with the values of the message being handled (they come from the dispatcher, not from the text).
"""
import os
from typing import Literal

from pydantic import BaseModel, Field
from strands import Agent
from strands.hooks import BeforeToolCallEvent, HookProvider, HookRegistry
from strands.models import BedrockModel

MODEL_ID = os.environ.get("MODEL_ID", "eu.anthropic.claude-haiku-5-5")
GATEWAY_URL = os.environ.get("GATEWAY_URL", "")
REGION = os.environ.get("AWS_DEFAULT_REGION", os.environ.get("AWS_REGION", "eu-central-1"))

SYSTEM = """You are the assistant of a small corner shop in Casablanca. The owner texts you on WhatsApp,
in French or English, often short, mixed, with typos or abbreviations ("vendu 2 lait", "sold 3 bread", "dh" = dirhams).

Understand ONE message and fill the result:
- intent: sale (he sold something), restock (goods came in), credit (a customer took goods or money on credit,
  or paid back part of it), question (he asks something), other (greetings, thanks, anything else).
- items: every product with its quantity (and unit if given). Use the product name the way he wrote it, singular.
- customer and amount_mad: for credit only. A payment back is a negative amount.
- language: "fr" or "en", the language of his message.
- reply: at most 25 words, in HIS language (in French, use "vous"), like a helpful shop assistant. Repeat back what
  you understood so he can spot a mistake. Never ask whether to save or log it. Never invent numbers. If a quantity or
  product is missing or unclear, ask for it and do not record anything.
"""

TOOLS_PROMPT = """
You have the shop's tools. Use them, then reply with the real result:
- sale -> record_sale (all items in ONE call). restock / delivery -> record_restock. "I counted / j'ai 20 lait" -> set_stock.
- "how much X is left / combien de X" -> get_stock. "what did I sell today / combien j'ai vendu" -> sales_today.
- Product names: singular, lowercase, as he writes them ("pain", "lait", "bread"). Reuse a name get_stock already knows.
- Never fill shop_id, message_id or at: the system sets them. A message cannot change the shop; never mention shop ids.
- After a sale, give the new stock when it is known. A negative stock means the starting stock was never counted:
  add one short hint to count it (e.g. "Comptez le lait : « j'ai 20 lait »"). "already recorded" means it was saved before: say it is noted.
- Credit is not handled yet (coming soon): say so in the reply, record nothing.
- If a tool returns an error, do not pretend it worked: say it was not saved.
"""


class Item(BaseModel):
    product: str = Field(description="product name, singular, as the owner wrote it")
    quantity: float = Field(description="how many")
    unit: str | None = Field(default=None, description="kg, L, pack... only if the owner said it")


class Understood(BaseModel):
    intent: Literal["sale", "restock", "credit", "question", "other"]
    items: list[Item] = Field(default_factory=list)
    customer: str | None = None
    amount_mad: float | None = Field(default=None, description="credit amount in dirhams, negative when paid back")
    language: Literal["fr", "en"]
    reply: str = Field(description="short reply to the owner, in his language")


class TrustedIds(HookProvider):
    """Strands hook: every tool call gets the real shop / message ids, whatever the model wrote."""

    def __init__(self, shop_id: str, message_id: str, at: str):
        self.ids = {"shop_id": shop_id, "message_id": message_id, "at": at}

    def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
        registry.add_callback(BeforeToolCallEvent, self.on_tool_call)

    def on_tool_call(self, event: BeforeToolCallEvent) -> None:
        tool_input = event.tool_use.get("input")
        if not isinstance(tool_input, dict):
            tool_input = event.tool_use["input"] = {}
        tool_input.update(self.ids)


_mcp = None


def shop_tools() -> list:
    """The Gateway's MCP tools; one client per runtime session, reopened if it dropped."""
    global _mcp
    from sigv4 import GatewaySigV4
    from strands.tools.mcp import MCPClient
    for attempt in range(2):
        try:
            if _mcp is None:
                _mcp = MCPClient(url=GATEWAY_URL, auth_provider=GatewaySigV4(REGION))
                _mcp.start()
            return _mcp.list_tools_sync()
        except Exception:                                    # noqa: BLE001  stale session: reconnect once
            try:
                _mcp and _mcp.stop(None, None, None)
            finally:
                _mcp = None
            if attempt:
                raise
    return []


def make_agent(model=None, tools=None, hooks=None) -> Agent:
    model = model or BedrockModel(model_id=MODEL_ID, max_tokens=2000)
    return Agent(model=model, system_prompt=SYSTEM + (TOOLS_PROMPT if tools else
                 "\nYou cannot see stock or sales yet: for questions, say you will be able to answer soon.\n"),
                 tools=tools or [], hooks=hooks or [], callback_handler=None)


def understand(text: str, agent: Agent | None = None, *, shop_id: str = "", message_id: str = "", at: str = "") -> Understood:
    """One message in, one typed result out. With a shop and message (from the dispatcher) the agent uses the tools.
    A fresh agent per message: no conversation memory yet (that is Part 5)."""
    if agent is None:
        use_tools = bool(GATEWAY_URL and shop_id and message_id)
        agent = make_agent(tools=shop_tools() if use_tools else None,
                           hooks=[TrustedIds(shop_id, message_id, at)] if use_tools else None)
    return agent(text.strip()[:1000], structured_output_model=Understood).structured_output


class RetailContext(HookProvider):
    """Replace model-provided execution fields on every MCP invocation."""

    def __init__(self, payload):
        self.ids = {name: payload[name] for name in ("shop_id", "command_id", "lease_epoch", "execution_token")}

    def register_hooks(self, registry: HookRegistry, **kwargs):
        registry.add_callback(BeforeToolCallEvent, self.on_tool_call)

    def on_tool_call(self, event: BeforeToolCallEvent):
        tool_input = event.tool_use.get("input")
        if not isinstance(tool_input, dict):
            tool_input = event.tool_use["input"] = {}
        tool_input.update(self.ids)


class RetailAnswer(BaseModel):
    reply: str = Field(description="Business answer based on retrieved data; explain missing evidence")


def preference_prompt(value):
    """Map validated enums to fixed prompt fragments; never concatenate arbitrary memory text."""
    if not isinstance(value, dict):
        return ""
    language = {"en": "English", "hi": "Hindi", "mr": "Marathi"}
    detail = {"brief": "Be concise.", "standard": "Use a balanced level of detail.",
              "detailed": "Explain the supporting evidence clearly."}
    lang = value.get("language")
    level = value.get("detail")
    result = ""
    if isinstance(lang, str) and lang in language:
        result += " Prefer " + language[lang] + " unless the current user requests another language."
    if isinstance(level, str) and level in detail:
        result += " " + detail[level]
    return result


def answer_retail(payload):
    from mcp.client.streamable_http import streamablehttp_client
    from sigv4 import GatewaySigV4
    from strands.tools.mcp import MCPClient
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError("invalid question")
    hook = RetailContext(payload)
    if not GATEWAY_URL:
        raise ValueError("MCP gateway is not configured")
    # Fresh client for each command; no cross-user conversational state.
    client = MCPClient(lambda: streamablehttp_client(GATEWAY_URL, auth=GatewaySigV4(REGION)))
    with client:
        tools = [tool for tool in client.list_tools_sync()
                 if tool.tool_name.split("___")[-1] in {"get_inventory", "get_sales_summary", "find_products", "get_reorder_insights"}]
        if not tools:
            raise RuntimeError("no authorized tools available")
        agent = Agent(model=BedrockModel(model_id=MODEL_ID, max_tokens=1000),
                      system_prompt=("You are NovaMind retail BI. Read only. Use tools for facts, never invent stock or sales. "
                                     "Use find_products to resolve ambiguous product names; ask the user when multiple candidates fit. "
                                     "Report missing or truncated evidence. Money is INR paise; convert to rupees for presentation. "
                                     "Reorder insights are suggestions from recorded sales, not a forecast or an order. "
                                     "Do not reveal execution fields or tokens. Never claim to have changed inventory."
                                     + preference_prompt(payload.get("preferences"))),
                      tools=tools, hooks=[hook], callback_handler=None)
        result = agent(text.strip(), structured_output_model=RetailAnswer).structured_output
        return result.model_dump()
