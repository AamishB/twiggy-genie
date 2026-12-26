"""Genie's agent loop: the LLM chooses tools, we execute them over MCP, with the policy gate in between."""
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from openai import AsyncOpenAI

from app.agent import policy
from app.agent.prompt import system_prompt
from app.config import get_settings

MAX_TOOL_RESULT_CHARS = 8000


@dataclass
class TurnStats:
    llm_calls: int = 0
    tool_calls: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    reply: str = ""
    messages: list[dict] = field(default_factory=list)  # this turn's messages, saved as history


def _compact_history(turns: list[list[dict]]) -> list[dict]:
    """Earlier turns: only what was said. The latest turn: everything, including tool results."""
    messages: list[dict] = []
    for index, turn in enumerate(turns):
        if index == len(turns) - 1:
            messages.extend(turn)
        else:
            messages.extend(
                m for m in turn
                if m["role"] == "user" or (m["role"] == "assistant" and m.get("content") and not m.get("tool_calls"))
            )
    return messages


def _tool_specs(tools) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema},
        }
        for t in tools
    ]


class Genie:
    def __init__(self, profile: dict, mcp: Client, tool_specs: list[dict]):
        settings = get_settings()
        self.settings = settings
        self.profile = profile
        self.mcp = mcp
        self.tool_specs = tool_specs
        self.llm = AsyncOpenAI(api_key=settings.openrouter_api_key, base_url=settings.llm_base_url)

    async def _execute(self, call: dict, user_message: str, state: policy.OrderState) -> tuple[bool, str]:
        name = call["name"]
        try:
            arguments = json.loads(call["arguments"] or "{}")
        except json.JSONDecodeError:
            return False, json.dumps({"code": "INVALID_ARGUMENTS", "message": "Arguments were not valid JSON."})
        
        if name == "search_restaurants" and state.price_cap:
            requested = arguments.get("max_price") or state.price_cap
            arguments["max_price"] = min(requested, state.price_cap)

        if name == "place_order":
            decision = policy.check_place_order(state, user_message, arguments)
            if not decision.allowed:
                return False, json.dumps({"code": "USER_CONFIRMATION_REQUIRED", "message": decision.reason})
            arguments = decision.arguments

        result = await self.mcp.call_tool(name, arguments)
        ok = not result.is_error
        if ok and result.structured_content is not None:
            text = json.dumps(result.structured_content, separators=(",", ":"), ensure_ascii=False)
        else:
            text = " ".join(getattr(block, "text", "") for block in result.content)
        policy.after_tool(state, name, ok, result.structured_content, text)
        return ok, text[:MAX_TOOL_RESULT_CHARS]

    async def run_turn(
        self, history: list[list[dict]], user_message: str, state: policy.OrderState, stats: TurnStats
    ) -> AsyncIterator[dict]:
        """Run one user message to completion, yielding events as they happen."""
        started = time.perf_counter()
        state.turn += 1
        policy.note_user_message(state, user_message)
        user_entry = {"role": "user", "content": user_message}
        messages = [{"role": "system", "content": system_prompt(self.profile)}, *_compact_history(history), user_entry]
        stats.messages.append(user_entry)

        for _ in range(self.settings.llm_max_steps):
            stats.llm_calls += 1
            stream = await self.llm.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                tools=self.tool_specs,
                temperature=0.2,
                max_tokens=self.settings.llm_max_tokens,
                stream=True,
                stream_options={"include_usage": True},
                extra_body={"usage": {"include": True}, "reasoning": self.settings.llm_reasoning},
            )

            text, calls = "", {}
            finish_reason = None
            async for chunk in stream:
                if chunk.usage:
                    stats.prompt_tokens += chunk.usage.prompt_tokens or 0
                    stats.completion_tokens += chunk.usage.completion_tokens or 0
                    cost = getattr(chunk.usage, "cost", None) or (chunk.usage.model_extra or {}).get("cost")
                    stats.cost_usd += float(cost or 0)
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                finish_reason = chunk.choices[0].finish_reason or finish_reason
                if delta.content:
                    text += delta.content
                    yield {"type": "text", "data": delta.content}
                for piece in delta.tool_calls or []:
                    slot = calls.setdefault(piece.index, {"id": "", "name": "", "arguments": ""})
                    if piece.id:
                        slot["id"] = piece.id
                    if piece.function and piece.function.name:
                        slot["name"] += piece.function.name
                    if piece.function and piece.function.arguments:
                        slot["arguments"] += piece.function.arguments

            assistant: dict = {"role": "assistant", "content": text or None}
            if calls:
                assistant["tool_calls"] = [
                    {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                    for c in calls.values()
                ]
            messages.append(assistant)
            stats.messages.append(assistant)

            if not calls:
                if not text:
                    text = (
                        "Sorry, I ran out of room before answering. Please try again."
                        if finish_reason == "length"
                        else "Sorry, I didn't get that. Could you say it again?"
                    )
                    stats.messages[-1]["content"] = text
                    yield {"type": "text", "data": text}
                stats.reply = text
                break

            for call in calls.values():
                stats.tool_calls.append(call["name"])
                yield {"type": "tool_call", "data": {"name": call["name"], "arguments": call["arguments"]}}
                ok, result = await self._execute(call, user_message, state)
                yield {"type": "tool_result", "data": {"name": call["name"], "ok": ok}}
                tool_entry = {"role": "tool", "tool_call_id": call["id"], "content": result}
                messages.append(tool_entry)
                stats.messages.append(tool_entry)
        else:
            stats.reply = "Sorry, I couldn't finish that. Could you say it another way?"
            stats.messages.append({"role": "assistant", "content": stats.reply})
            yield {"type": "text", "data": stats.reply}

        stats.latency_s = time.perf_counter() - started
        yield {"type": "done", "data": {"tool_calls": len(stats.tool_calls), "cost_usd": stats.cost_usd}}


@asynccontextmanager
async def open_genie(profile: dict, mcp_url: str, token: str):
    """Connect to Twiggy's MCP server as this user and return a ready Genie."""
    settings = get_settings()
    if not settings.openrouter_api_key or not settings.llm_model:
        raise RuntimeError("Set OPENROUTER_API_KEY and LLM_MODEL to use Genie.")
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {token}"}, timeout=httpx2.Timeout(30.0, read=120.0)
        ) as http_client,
        Client(streamable_http_client(mcp_url, http_client=http_client)) as client,
    ):
        tools = await client.list_tools()
        yield Genie(profile, client, _tool_specs(tools.tools))