"""AgentCore Runtime entry point: POST /invocations {"text", "shop_id", "message_id", "at"} -> the Understood result.

shop_id / message_id / at come from the dispatcher (the WhatsApp routing), never from the message text."""
import os
from bedrock_agentcore.runtime import BedrockAgentCoreApp

from shop_agent import understand, answer_retail

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload, context=None):
    if isinstance(payload, dict) and payload.get("mode") == "retail_question":
        return answer_retail(payload)
    if os.environ.get("RETAIL_ONLY") == "true":
        raise ValueError("unsupported invocation mode")
    text = (payload or {}).get("text", "")
    if not text.strip():
        return {"intent": "other", "items": [], "language": "en", "reply": ""}
    p = payload or {}
    return understand(text, shop_id=p.get("shop_id", ""), message_id=p.get("message_id", ""), at=p.get("at", "")).model_dump()


if __name__ == "__main__":
    app.run()
