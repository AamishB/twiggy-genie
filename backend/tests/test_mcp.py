import json
from contextlib import nullcontext

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from app.core.cart import add_to_cart, view_cart
from app.mcp.server import call_as_user

TOOLS_LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}


def test_mcp_without_token_is_rejected(client):
    assert client.post("/mcp", json=TOOLS_LIST).status_code == 401


def test_mcp_with_unknown_token_is_rejected(client):
    response = client.post("/mcp", json=TOOLS_LIST, headers={"Authorization": "Bearer twg_nope"})
    assert response.status_code == 401


def test_session_cookie_token_is_not_an_mcp_token(client):
    client.post("/api/auth/signup", json={
        "email": "mcp@example.com", "password": "correct horse", "name": "M",
        "diet": "veg", "city": "Pune",
    })
    session = client.cookies.get("twiggy_session")
    client.cookies.clear()
    response = client.post("/mcp", json=TOOLS_LIST, headers={"Authorization": f"Bearer {session}"})
    assert response.status_code == 401


def test_eval_token_gets_past_auth(client):
    token = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"}).json()["token"]
    response = client.post(
        "/mcp",
        json=TOOLS_LIST,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
    )
    assert response.status_code != 401


def test_business_errors_become_tool_errors_with_codes(db, make_user):
    user = make_user()
    with pytest.raises(ToolError) as error:
        call_as_user(lambda: nullcontext(db), user.id, lambda s, u: add_to_cart(s, u, "D9999"))
    assert json.loads(str(error.value))["code"] == "DISH_NOT_FOUND"


def test_tools_act_as_the_token_user(db, make_user):
    alice = make_user()
    result = call_as_user(lambda: nullcontext(db), alice.id, lambda s, u: view_cart(s, u))
    assert result.item_count == 0