"""LLM access for the agents.

`ClaudeLLM` calls the Claude API (model `claude-opus-5-5` by default) with adaptive thinking,
an explicit effort level, structured JSON output and strict tools. Server-side refusal
fallbacks are on, so a policy decline is retried on a fallback model inside the same call.
`get_llm()` returns the fake client only when MEDIGUIDE_LLM_PROVIDER=fake (tests, sample run).
"""

import json
from dataclasses import dataclass, field
from typing import Protocol

from app.agents.specs import AgentSpec
from app.agents.tools import ToolHandler, dumps
from app.core.config import get_settings

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AgentError(Exception):
    pass


@dataclass
class LLMResult:
    output: dict
    model: str
    usage: dict = field(default_factory=dict)
    tool_calls: list[dict] = field(default_factory=list)


class LLM(Protocol):
    def run(
        self, spec: AgentSpec, payload: dict, tools: ToolHandler | None = None
    ) -> LLMResult: ...


def render_payload(payload: dict) -> str:
    """Wrap each input in a named tag. Fetched text stays clearly marked as data."""
    parts = []
    for key, value in payload.items():
        body = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1)
        parts.append(f"<{key}>\n{body}\n</{key}>")
    return "\n\n".join(parts)


class ClaudeLLM:
    def __init__(self, client=None, model: str | None = None) -> None:
        import anthropic

        settings = get_settings()
        self.client = client or anthropic.Anthropic()
        self.model = model or settings.llm_model
        self.max_rounds = settings.llm_max_tool_rounds

    def run(self, spec: AgentSpec, payload: dict, tools: ToolHandler | None = None) -> LLMResult:
        messages: list[dict] = [{"role": "user", "content": render_payload(payload)}]
        usage = {"input_tokens": 0, "output_tokens": 0}
        tool_calls: list[dict] = []
        kwargs = {}
        if spec.tools:
            kwargs["tools"] = [t.as_api() for t in spec.tools]
        for _ in range(self.max_rounds + 1):
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=spec.system,
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={
                    "effort": spec.effort,
                    "format": {"type": "json_schema", "schema": spec.schema},
                },
                betas=[FALLBACK_BETA],
                fallbacks="default",
                **kwargs,
            )
            usage["input_tokens"] += resp.usage.input_tokens
            usage["output_tokens"] += resp.usage.output_tokens
            if resp.stop_reason == "refusal":
                raise AgentError(f"{spec.name}: model declined the request")
            if resp.stop_reason == "max_tokens":
                raise AgentError(f"{spec.name}: output truncated")
            if resp.stop_reason == "tool_use":
                if tools is None:
                    raise AgentError(f"{spec.name}: tool call without a tool handler")
                messages.append({"role": "assistant", "content": resp.content})
                results = []
                for block in resp.content:
                    if block.type != "tool_use":
                        continue
                    result = tools(block.name, dict(block.input))
                    tool_calls.append({"name": block.name, "input": dict(block.input)})
                    results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": dumps(result)}
                    )
                messages.append({"role": "user", "content": results})
                continue
            text = next((b.text for b in resp.content if b.type == "text"), None)
            if text is None:
                raise AgentError(f"{spec.name}: no output")
            try:
                output = json.loads(text)
            except json.JSONDecodeError as exc:
                raise AgentError(f"{spec.name}: invalid JSON output") from exc
            return LLMResult(output=output, model=resp.model, usage=usage, tool_calls=tool_calls)
        raise AgentError(f"{spec.name}: too many tool rounds")


def get_llm() -> LLM:
    provider = get_settings().llm_provider
    if provider == "fake":
        from app.agents.fake import FakeLLM

        return FakeLLM()
    if provider == "anthropic":
        return ClaudeLLM()
    raise ValueError(f"Unknown LLM provider {provider!r}")
