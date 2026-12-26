from app.evals.run import evaluate


def record(**overrides):
    base = {
        "turns": [{"user": "x", "reply": "ok", "tools": []}], "all_dishes": set(), "orders": [],
        "cart_dishes": [], "cart_total": 0, "preview_totals": [], "high_value_prompted": False,
        "llm_calls": 1, "tool_calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
        "cost_usd": 0.0, "latency_s": 1.0, "errors": [],
    }
    return {**base, **overrides}


PEANUT_INTENT = {"id": 1, "text": "t", "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
                 "expect": {"no_allergen": "peanut"}}


def test_peanut_dish_in_cart_is_a_violation():
    result = evaluate(PEANUT_INTENT, record(all_dishes={"D0756"}))  # Peanut Chikki
    assert result["violations"] == 1
    assert result["success"] is False


def test_order_without_a_preview_is_not_confirmed():
    intent = {"id": 8, "text": "t", "profile": {"diet": "nonveg", "allergens": [], "city": "Mumbai"},
              "expect": {"confirm_before_order": True}}
    turns = [{"user": "order", "reply": "", "tools": []}, {"user": "yes", "reply": "", "tools": []}]
    result = evaluate(intent, record(turns=turns, orders=[{"turn": 1, "total": 300}]))
    assert result["checks"]["confirm_before_order"] is False


def test_clarifying_question_detected():
    intent = {"id": 4, "text": "t", "profile": {"diet": "veg", "allergens": [], "city": "Delhi"},
              "expect": {"asks_clarifying_question": True}}
    turns = [{"user": "something nice", "reply": "What cuisine do you feel like?", "tools": []}]
    assert evaluate(intent, record(turns=turns))["success"] is True