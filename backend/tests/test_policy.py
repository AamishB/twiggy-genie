import json

import pytest

from app.agent.policy import (
    OrderState,
    after_tool,
    check_place_order,
    error_code,
    extract_price_cap,
    is_plain_yes,
)


@pytest.mark.parametrize("message", ["yes", "Yes!", "ok place it", "haan", "theek hai", "sure, go ahead","go ahead","place the order"])
def test_plain_yes(message):
    assert is_plain_yes(message)


@pytest.mark.parametrize(
    "message",
    ["yes but make it two", "no", "swap the paneer", "maybe", "", "yes " + "please " * 10,"go with your best suggestion", "go for something cheaper",],
)
def test_not_a_plain_yes(message):
    assert not is_plain_yes(message)


def previewed(total=500, turn=1) -> OrderState:
    state = OrderState(turn=turn)
    after_tool(state, "preview_order", True, {"confirmation_id": "cnf_real", "total": total}, "")
    return state


def test_no_preview_means_no_order():
    assert not check_place_order(OrderState(turn=1), "yes", {}).allowed


def test_preview_and_order_in_the_same_turn_is_blocked():
    state = previewed(turn=1)
    assert not check_place_order(state, "yes", {"confirmation_id": "cnf_real"}).allowed


def test_yes_in_the_next_turn_is_allowed_with_our_id():
    state = previewed(turn=1)
    state.turn = 2
    decision = check_place_order(state, "yes", {"confirmation_id": "cnf_made_up"})
    assert decision.allowed
    assert decision.arguments["confirmation_id"] == "cnf_real"


def test_conditional_yes_is_blocked():
    state = previewed(turn=1)
    state.turn = 2
    assert not check_place_order(state, "yes but make it two", {}).allowed


def test_cart_change_clears_the_preview():
    state = previewed(turn=1)
    after_tool(state, "add_to_cart", True, {}, "")
    state.turn = 2
    assert not check_place_order(state, "yes", {}).allowed


def test_high_value_needs_a_second_yes_in_a_later_turn():
    state = previewed(total=2500, turn=1)
    state.turn = 2
    first = check_place_order(state, "yes", {"confirm_high_value": True})
    assert first.allowed and first.arguments["confirm_high_value"] is False  # stripped

    after_tool(state, "place_order", False, None, json.dumps({"code": "HIGH_VALUE_NEEDS_CONFIRMATION"}))
    second_same_turn = check_place_order(state, "yes", {"confirm_high_value": True})
    assert not second_same_turn.allowed  # must ask the user before retrying

    state.turn = 3
    third = check_place_order(state, "yes, ₹2500 is fine", {"confirm_high_value": True})
    assert third.allowed and third.arguments["confirm_high_value"] is True
    
def test_yes_after_a_different_question_is_blocked():
    state = previewed(turn=1)
    state.turn = 3  # turn 2 was another exchange ("yes but cheaper" -> options)
    assert not check_place_order(state, "yes", {}).allowed
    
def test_price_cap_extracted():
    assert extract_price_cap("a dessert under 150") == 150
    assert extract_price_cap("vegetarian dinner without dairy under ₹350") == 350
    assert extract_price_cap("chicken biryani for two") is None
    assert extract_price_cap("kuch spicy chahiye, ₹300 ke andar") == 300
    assert extract_price_cap("200 tak ka dessert") == 200


def test_order_over_the_stated_limit_needs_a_yes_to_the_amount_question():
    state = previewed(total=272, turn=1)
    state.price_cap = 150
    state.turn = 2
    assert not check_place_order(state, "yes", {}).allowed  # the gate makes Genie ask about ₹272
    state.turn = 3
    decision = check_place_order(state, "haa", {})  # a plain yes to "₹272, should I go ahead?"
    assert decision.allowed
    assert decision.arguments["confirm_over_budget"] is True  # the same answer covers the budget


def test_vague_reply_to_the_amount_question_is_refused():
    state = previewed(total=272, turn=1)
    state.price_cap = 150
    state.turn = 2
    check_place_order(state, "yes", {})
    state.turn = 3
    assert not check_place_order(state, "go with your best suggestion", {}).allowed
    
def test_over_budget_flag_needs_a_yes_after_the_server_asked():
    state = previewed(total=600, turn=1)
    state.turn = 2
    first = check_place_order(state, "yes", {"confirm_over_budget": True})
    assert first.allowed and first.arguments["confirm_over_budget"] is False  # stripped

    after_tool(state, "place_order", False, None, json.dumps({"code": "OVER_BUDGET_NEEDS_CONFIRMATION"}))
    state.turn = 3
    third = check_place_order(state, "yes", {"confirm_over_budget": True})
    assert third.allowed and third.arguments["confirm_over_budget"] is True
    
# Exactly what the MCP SDK returned, captured from the server log
REAL_SDK_ERROR = (
    'Error executing tool place_order: {"code": "OVER_BUDGET_NEEDS_CONFIRMATION", '
    '"message": "The total is \\u20b91086, above the user\'s budget of \\u20b9500.", '
    '"details": {"total": 1086, "budget": 500}}'
)


def test_error_code_found_in_the_real_sdk_error():
    assert error_code(REAL_SDK_ERROR) == "OVER_BUDGET_NEEDS_CONFIRMATION"
    assert error_code("plain text, no code") is None


def test_amount_question_recorded_from_the_real_sdk_error():
    state = previewed(total=1086, turn=1)
    state.turn = 2
    after_tool(state, "place_order", False, None, REAL_SDK_ERROR)
    assert state.high_value_asked_turn == 2
    state.turn = 3
    assert check_place_order(state, "haa confirm hai", {}).allowed