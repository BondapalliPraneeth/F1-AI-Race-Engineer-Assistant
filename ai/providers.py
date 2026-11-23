"""LLM provider adapters. Only constructed when LLM_PROVIDER and LLM_API_KEY are set in the environment."""
from __future__ import annotations

import json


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


class OpenAIProvider:
    """OpenAI Chat Completions adapter. The engineer loop speaks Anthropic-shaped messages, so this translates
    them to and from OpenAI's tool-calling format; the loop and the grounding guard are unchanged."""
    name = "openai"

    def __init__(self, api_key: str, model: str, base_url: str | None = None, name: str = "openai"):
        import openai
        self.name = name
        self._client = openai.OpenAI(api_key=api_key, base_url=base_url, timeout=60.0)
        self.model = model

    @staticmethod
    def _convert(system: str, messages: list[dict]) -> list[dict]:
        out: list[dict] = [{"role": "system", "content": system}]
        for m in messages:
            c = m["content"]
            if isinstance(c, str):
                out.append({"role": m["role"], "content": c})
            elif m["role"] == "assistant":
                text = "".join(b.get("text", "") for b in c if b.get("type") == "text")
                calls = [{"id": b["id"], "type": "function",
                          "function": {"name": b["name"], "arguments": json.dumps(b["input"])}}
                         for b in c if b.get("type") == "tool_use"]
                msg: dict = {"role": "assistant", "content": text or None}
                if calls:
                    msg["tool_calls"] = calls
                out.append(msg)
            else:  # user turn made of tool_result blocks
                for b in c:
                    out.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": b["content"]})
        return out

    def step(self, system: str, messages: list[dict], tools: list[dict]) -> dict:
        specs = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                   "parameters": t["input_schema"]}} for t in tools]
        resp = self._client.chat.completions.create(model=self.model, messages=self._convert(system, messages),
                                                    tools=specs, max_completion_tokens=1200)
        msg = resp.choices[0].message
        uses = [{"id": tc.id, "name": tc.function.name, "input": json.loads(tc.function.arguments or "{}")}
                for tc in (msg.tool_calls or [])]
        raw = ([{"type": "text", "text": msg.content}] if msg.content else []) + \
              [{"type": "tool_use", **u} for u in uses]
        return {"text": msg.content or "", "tool_uses": uses, "raw_content": raw}
