"""LLM provider adapters. Only constructed when LLM_PROVIDER and LLM_API_KEY are set in the environment."""
from __future__ import annotations


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str):
        import anthropic
        self._client = anthropic.Anthropic(api_key=api_key, timeout=60.0)
        self.model = model

    def step(self, system: str, messages: list[dict], tools: list[dict]) -> dict:
        resp = self._client.messages.create(model=self.model, max_tokens=1200, system=system,
                                            messages=messages, tools=tools)
        text = "".join(b.text for b in resp.content if b.type == "text")
        uses = [{"id": b.id, "name": b.name, "input": dict(b.input)} for b in resp.content if b.type == "tool_use"]
        return {"text": text, "tool_uses": uses, "raw_content": [b.model_dump() for b in resp.content]}
