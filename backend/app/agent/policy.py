"""Code-enforced ordering rules for Genie. No LLM involved: the model can't talk its way past these."""
import json
import re
from dataclasses import asdict, dataclass

YES_STARTS = {
    "yes", "yeah", "yep", "yup", "y", "ok", "okay", "sure", "confirm", "confirmed",
    "go", "place", "haan", "han", "ha", "ji", "theek", "thik", "correct",
}
CHANGE_WORDS = {
    "but", "change", "swap", "remove", "add", "instead", "not", "no", "wait", "cancel",
    "make", "without", "more", "less", "different", "another", "replace",
}
MAX_YES_WORDS = 8
CART_CHANGING_TOOLS = {"add_to_cart", "update_cart_item"}

PRICE_CAP_AFTER = re.compile(
    r"(?:rs\.?|₹|inr)?\s*(\d{2,5})\s*(?:rs|rupees|₹)?\s*(?:ke\s+andar|tak|se\s+kam)\b",
    re.IGNORECASE,
)
PRICE_CAP = re.compile(
    r"\b(?:under|below|less than|within|up ?to|max(?:imum)?|budget(?: of)?)\s*(?:rs\.?|₹|inr)?\s*(\d{2,5})\b",
    re.IGNORECASE,
)


def extract_price_cap(message: str) -> int | None:
    """The price limit a user states: 'under 150' or, in Hinglish, '150 ke andar' -> 150."""
    match = PRICE_CAP.search(message) or PRICE_CAP_AFTER.search(message)
    return int(match.group(1)) if match else None


def is_plain_yes(message: str) -> bool:
    """A short, unconditional yes. 'Yes but make it two' is not a yes."""
    words = re.sub(r"[^\w\s]", " ", message.lower()).split()
    if not words or len(words) > MAX_YES_WORDS:
        return False
    if CHANGE_WORDS & set(words):
        return False
    return words[0] in YES_STARTS


@dataclass
class OrderState:
    """Per-conversation memory the gate relies on. Saved with the conversation."""

    turn: int = 0
    pending_confirmation_id: str | None = None
    pending_total: int | None = None
    preview_turn: int | None = None
    high_value_asked_turn: int | None = None
    price_cap: int | None = None
    cap_asked_turn: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "OrderState":
        return cls(**(data or {}))


@dataclass
class Decision:
    allowed: bool
    arguments: dict
    reason: str = ""

def note_user_message(state: OrderState, message: str) -> None:
    """A newly stated limit replaces the old one: the user named the number themselves."""
    cap = extract_price_cap(message)
    if cap is not None:
        state.price_cap = cap

def check_place_order(state: OrderState, user_message: str, arguments: dict) -> Decision:
    if state.pending_confirmation_id is None or state.preview_turn is None:
        return Decision(False, arguments, "No preview has been shown. Call preview_order and show it to the user first.")

    # The yes must answer the message that asked for it: the preview, or the high-value question
    asked_turns = [t for t in (state.preview_turn, state.high_value_asked_turn, state.cap_asked_turn) if t is not None]
    if max(asked_turns) != state.turn - 1:
        return Decision(False, arguments, "The user's reply wasn't to the preview. Call preview_order again and ask for a yes.")
    if not is_plain_yes(user_message):
        return Decision(False, arguments, "The user hasn't clearly said yes. Ask them to confirm the preview.")
    
    if state.price_cap and state.pending_total and state.pending_total > state.price_cap:
        named = [int(n) for n in re.findall(r"\d+", user_message)]  
        if not any(n >= state.pending_total for n in named):
            state.cap_asked_turn = state.turn
            return Decision(
                False,
                arguments,
                f"The total ₹{state.pending_total} is above the user's limit of ₹{state.price_cap}. "
                f"Ask if they accept ₹{state.pending_total}; they must reply with that amount.",
            )
        state.price_cap = state.pending_total  # they agreed to this number

    # A plain yes straight after the amount question is the user's confirmation, whatever the model passed
    amount_confirmed = state.high_value_asked_turn == state.turn - 1
    return Decision(
        True,
        {
            "confirmation_id": state.pending_confirmation_id,  # ours, never the model's
            "confirm_high_value": amount_confirmed,
            "confirm_over_budget": amount_confirmed,
        },
    )


def error_code(text: str) -> str | None:
    try:
        return json.loads(text).get("code")
    except (ValueError, AttributeError):
        return None


AMOUNT_QUESTIONS = {"HIGH_VALUE_NEEDS_CONFIRMATION", "OVER_BUDGET_NEEDS_CONFIRMATION"}


def after_tool(state: OrderState, name: str, ok: bool, structured: dict | None, text: str) -> None:
    """Update the gate's memory from what a tool just did."""
    if name == "preview_order" and ok and structured:
        state.pending_confirmation_id = structured["confirmation_id"]
        state.pending_total = structured["total"]
        state.preview_turn = state.turn
        state.high_value_asked_turn = None
    elif name == "place_order":
        if ok:
            state.pending_confirmation_id = state.pending_total = state.preview_turn = None
            state.high_value_asked_turn = None
        elif error_code(text) in AMOUNT_QUESTIONS:
            state.high_value_asked_turn = state.turn  # the server asked the user to confirm an amount
    elif name in CART_CHANGING_TOOLS and ok:
        state.pending_confirmation_id = state.pending_total = state.preview_turn = None
        state.high_value_asked_turn = None