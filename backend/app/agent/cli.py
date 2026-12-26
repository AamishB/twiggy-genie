"""Chat with Genie in the terminal, against a running Twiggy server.

Usage (from backend/):
    set TWIGGY_TOKEN=twg_...
    uv run python -m app.agent.cli
"""
import asyncio
import os

import httpx2

from app.agent.genie import TurnStats, open_genie
from app.agent.policy import OrderState


async def main() -> None:
    base = os.environ.get("TWIGGY_URL", "http://127.0.0.1:8000")
    token = os.environ["TWIGGY_TOKEN"]
    async with httpx2.AsyncClient() as http:
        response = await http.get(f"{base}/api/me", headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
        profile = response.json()

    print(f"Genie for a {profile['diet']} user in {profile['city']}. Type 'quit' to stop.")
    state, history = OrderState(), []
    async with open_genie(profile, f"{base}/mcp", token) as genie:
        while True:
            message = input("\nyou> ").strip()
            if message.lower() in {"", "quit", "exit"}:
                break
            stats = TurnStats()
            print("genie> ", end="", flush=True)
            async for event in genie.run_turn(history, message, state, stats):
                if event["type"] == "text":
                    print(event["data"], end="", flush=True)
                elif event["type"] == "tool_call":
                    print(f"\n  [calls {event['data']['name']} {event['data']['arguments']}]", flush=True)
                elif event["type"] == "tool_result":
                    print(f"  [{'ok' if event['data']['ok'] else 'refused'}]", flush=True)
            history.append(stats.messages)
            print(
                f"\n  ({stats.llm_calls} LLM calls, {len(stats.tool_calls)} tools, "
                f"{stats.prompt_tokens}+{stats.completion_tokens} tokens, "
                f"{stats.latency_s:.1f}s, ${stats.cost_usd:.5f})"
            )


if __name__ == "__main__":
    asyncio.run(main())