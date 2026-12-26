"""Genie over HTTP: one user message in, a stream of Server-Sent Events out."""
import json
import logging
import uuid
from datetime import timedelta

import anyio
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agent.genie import TurnStats, open_genie
from app.agent.policy import OrderState
from app.api.auth import ProfileOut
from app.api.deps import CurrentUser, DbSession
from app.config import get_settings
from app.core import orders as order_core
from app.core.auth import issue_token, revoke_token
from app.core.errors import NotFound
from app.core.ratelimit import RateLimiter
from app.db.models import Conversation, User
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])

chat_limiter = RateLimiter(limit=20, window_seconds=600)  # protects LLM credits
GENIE_TOKEN_TTL = timedelta(minutes=10)
MAX_TURNS_KEPT = 20
CART_TOOLS = {"add_to_cart", "update_cart_item", "preview_order", "place_order"}


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: uuid.UUID | None = None


class ChatMessageOut(BaseModel):
    role: str
    content: str


class ConversationOut(BaseModel):
    id: uuid.UUID
    messages: list[ChatMessageOut]


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _start(user_id: uuid.UUID, conversation_id: uuid.UUID | None):
    """Load or create the conversation and mint a short-lived MCP token for Genie."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        conversation = None
        if conversation_id is not None:
            conversation = db.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id, Conversation.user_id == user_id
                )
            )
            if conversation is None:
                raise NotFound("CONVERSATION_NOT_FOUND", "No such conversation.")
        if conversation is None:
            conversation = Conversation(user_id=user_id, turns=[], state={})
            db.add(conversation)
            db.flush()
        token = issue_token(db, user, "mcp", GENIE_TOKEN_TTL, label="genie")
        profile = ProfileOut.model_validate(user).model_dump(mode="json")
        recent = [o for o in order_core.list_orders(db, user, limit=6) if o.status != "CANCELLED"][:3]
        profile["recent_orders"] = [
            ", ".join(f"{i.quantity}× {i.name} [{i.dish_id}]" for i in o.items) + f" from {o.restaurant_name} [{o.restaurant_id}]"
            for o in recent
        ]
        db.commit()
        return conversation.id, list(conversation.turns), dict(conversation.state), token, profile


def _finish(conversation_id: uuid.UUID, turns: list, state: dict, token: str) -> None:
    with SessionLocal() as db:
        conversation = db.get(Conversation, conversation_id)
        conversation.turns = turns[-MAX_TURNS_KEPT:]  # assign a new value so it's saved
        conversation.state = state
        revoke_token(db, token)
        db.commit()


@router.post("")
async def chat(body: ChatIn, user: CurrentUser) -> StreamingResponse:
    chat_limiter.check(str(user.id))
    conversation_id, turns, state_data, token, profile = await anyio.to_thread.run_sync(
        _start, user.id, body.conversation_id
    )

    async def events():
        state = OrderState.from_dict(state_data)
        stats = TurnStats()
        yield _sse("meta", {"conversation_id": str(conversation_id)})
        try:
            async with open_genie(profile, get_settings().mcp_internal_url, token) as genie:
                async for event in genie.run_turn(turns, body.message, state, stats):
                    yield _sse(event["type"], event["data"])
                    data = event["data"]
                    if event["type"] == "tool_result" and data["ok"] and data["name"] in CART_TOOLS:
                        yield _sse("cart_changed", {})
        except Exception:
            logger.exception("Genie turn failed")
            yield _sse("error", {"message": "Genie hit a problem. Please try again."})
        finally:
            # Save even if the browser disconnected, so the gate's state isn't lost
            with anyio.CancelScope(shield=True):
                saved_turns = turns + [stats.messages] if stats.reply else turns
                await anyio.to_thread.run_sync(_finish, conversation_id, saved_turns, state.to_dict(), token)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/latest", response_model=ConversationOut | None)
def latest(user: CurrentUser, db: DbSession) -> ConversationOut | None:
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(1)
    )
    if conversation is None:
        return None
    visible = [
        ChatMessageOut(role=m["role"], content=m["content"])
        for turn in conversation.turns
        for m in turn
        if m["role"] == "user" or (m["role"] == "assistant" and m.get("content") and not m.get("tool_calls"))
    ]
    return ConversationOut(id=conversation.id, messages=visible)