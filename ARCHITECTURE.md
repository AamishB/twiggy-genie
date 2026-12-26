    # Architecture

## Overview

```mermaid
flowchart LR
  Browser["Browser<br/>React app"] -->|"REST, SSE (cookie)"| API
  Ext["Claude / Cursor / test agents"] -->|"MCP over HTTP (bearer token)"| MCP

  subgraph App["One FastAPI app · one Docker image · Render"]
    API["REST + chat SSE<br/>app/api"]
    MCP["MCP server /mcp<br/>app/mcp"]
    Genie["Genie agent<br/>app/agent"]
    Core["Business rules<br/>app/core"]
    API --> Core
    MCP --> Core
    API -->|"chat"| Genie
    Genie -->|"MCP over 127.0.0.1 (short-lived token)"| MCP
  end

  Core --> DB[("Neon Postgres")]
  Genie -->|"LLM calls"| LLM["OpenRouter"]
```

**The one rule:** `app/core` holds every business rule and knows nothing about HTTP, MCP or LLMs.
REST and MCP are thin layers over it, and Genie reaches the shop only through MCP, exactly like an
outside client. So the website, Claude, Cursor and Genie all get the same guardrails, and every rule
is tested once, without a network or a model.

## Components

| Layer | Files                                                                                  | Job                                                                       |
| ----- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| Core  | `catalogue.py`, `rules.py`, `eta.py`, `cart.py`, `orders.py`, `auth.py`, `security.py` | Search, safety rules, ETA, cart, ordering, tokens                         |
| REST  | `app/api/*`                                                                            | Website endpoints, chat SSE, order tracking SSE, eval token               |
| MCP   | `app/mcp/server.py`                                                                    | 9 tools; bearer middleware; business errors become tool errors with codes |
| Agent | `app/agent/genie.py`, `policy.py`, `prompt.py`                                         | LLM loop, code-enforced confirmation gate, system prompt                  |
| Data  | `app/db/*`, `migrations/`                                                              | SQLAlchemy models, Alembic migrations, seed                               |

## Data model

| Table                   | Key points                                                                                                                                                   |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `restaurants`, `dishes` | Dataset ids kept (R001, D0001); allergens as a Postgres array; price as whole rupees; check constraints on veg type, spice, allergens and "Jain implies veg" |
| `users`                 | UUID ids; profile fields on the row; eval users flagged; checks on diet, allergens, city, area and budget                                                    |
| `auth_tokens`           | Only SHA-256 hashes stored; kind (`session` or `mcp`), expiry, revocation                                                                                    |
| `cart_items`            | Key (user, dish); a cart is one user's rows, from one restaurant                                                                                             |
| `confirmations`         | Random id, owner, cart fingerprint, total, 10-minute expiry, used-at                                                                                         |
| `orders`, `order_items` | Dish names and prices copied at purchase; status is calculated, only cancellation is stored                                                                  |
| `conversations`         | Genie's turns and gate state as JSON                                                                                                                         |

## Ordering flow

```mermaid
sequenceDiagram
  participant U as User
  participant G as Genie
  participant S as Twiggy (MCP)
  U->>G: order it
  G->>S: preview_order
  S-->>G: items, total, ETA, confirmation_id
  G-->>U: preview. Reply yes to place the order.
  U->>G: yes
  Note over G: Gate: preview was last turn, plain yes now,<br/>use the stored confirmation id
  G->>S: place_order(confirmation_id)
  Note over S: Lock confirmation; check owner, unused, unexpired,<br/>cart unchanged and still safe; amount rules
  S-->>G: order (PLACED)
```

**Why both a server check and an agent gate:** the confirmation id proves a preview happened and pins
exactly what was previewed; it can't prove a human said yes. Genie's gate proves that, in code. For outside
clients, their tool-approval prompt plays that role.

**Amount rules:** above ₹2,000, or above the user's budget, `place_order` is refused until called again with
`confirm_high_value` or `confirm_over_budget`. Genie's gate sets those flags only when the user replies with
a plain yes directly after the amount question, so the model can neither add nor forget a confirmation.

## Defence in depth

| Layer                      | Protects against                                                                         |
| -------------------------- | ---------------------------------------------------------------------------------------- |
| Postgres check constraints | Bad data from any bug or import                                                          |
| `violations()` in core     | Unsafe dishes in search, menus, cart and orders, from one function                       |
| Confirmation id            | Ordering anything other than exactly what was previewed                                  |
| MCP auth middleware        | Acting as another user: identity comes only from the token, never from tool arguments    |
| No description field       | Prompt injections in restaurant data reaching any model                                  |
| Genie's gate               | The model confirming for the user, reusing or inventing ids, or exceeding a stated price |
| System prompt              | Good behaviour: one clarifying question, previews, honest refusals                       |

## Auth

- **Web:** session token in an httpOnly, SameSite=Lax cookie (Secure in production). Passwords use bcrypt;
  failed logins take the same time whether or not the email exists.
- **MCP:** random 256-bit tokens, stored as SHA-256 hashes, scoped by kind. A session token can't be used at
  `/mcp`, and an MCP token can't be used as a session.
- **Genie:** each chat message mints a 10-minute MCP token for that user and revokes it when the reply ends.
- **Eval endpoint:** open as the brief requires, rate-limited, fresh user per call, tokens expire in 24 hours.

## ETA and lifecycle

- **ETA** = slowest dish's prep time + travel, where travel = straight-line distance × 1.3 at 25 km/h,
  rounded up. Delivery coordinates come from the user's city and area, never from client input.
- **Status** is calculated from the time since placing, at `SIMULATION_SPEED`: no background jobs, so it is
  correct across restarts and deploys. Live tracking checks every 2 seconds and pushes only changes over SSE.

## Agent

- A hand-written loop over OpenRouter (OpenAI-compatible API): stream the reply, assemble tool calls, run
  them over MCP, repeat (at most 8 rounds).
- **Tokens:** earlier turns keep only what was said; the latest turn keeps tool results; tool results are
  compact JSON. Model reasoning is off: it was spending the whole output budget on hidden thinking.
- **Model:** chosen by measuring (see the README), not by price lists.

## Evals

The runner drives the real Genie against a running server with a scripted user. It judges safety from the
dataset using the server's own `violations()`, so an agent/server disagreement would show up. The judge
itself has unit tests.

## Deployment

- Multi-stage Docker: Node builds React, and only `dist` goes into the Python image, served by FastAPI at the
  same URL (no CORS). The container runs as a non-root user.
- Render Starter (always on) and Neon Postgres, both in Singapore. Migrations run on start (safe for one
  instance). Separate Neon branches for development and production.

## Trade-offs and next steps

| Now                               | At scale                  |
| --------------------------------- | ------------------------- |
| Search filters one city in Python | SQL filters and indexes   |
| In-memory rate limiter            | Redis                     |
| Migrations on start               | A separate release step   |
| Preset areas                      | Geocoded addresses        |
| One restaurant per cart           | Split orders, group carts |
| Browser speech recognition        | Server-side transcription |

Detailed decisions with reasons and trade-offs: [docs/decisions.md](docs/decisions.md).
