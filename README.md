# Twiggy Genie

AI food ordering for Twiggy: a commerce backend, a remote MCP server any assistant can use,
and Genie, Twiggy's own web agent that orders through the same MCP tools.

**Live:** https://twiggy-genie-f24l.onrender.com · **MCP endpoint:** https://twiggy-genie-f24l.onrender.com/mcp

## What's here

| Piece                                    | What it does                                                                                                        |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| **Commerce API** (FastAPI + Postgres)    | Users and profiles, restaurant search with filters and delivery ETA, menus, carts, orders and a lifecycle simulator |
| **MCP server** (`/mcp`, Streamable HTTP) | 9 typed tools with per-user bearer auth and a confirmation flow for ordering                                        |
| **Genie** (React web app)                | Streaming chat with a visible tool trace, live cart, live order tracking, voice and Hinglish                        |

## Brief coverage

| Requirement               | Status                                                                                                                                                                                            |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M1 Auth and profile       | Sign up / log in (httpOnly session cookie); profile with diet (veg, eggetarian, Jain, non-veg), allergens, city, area, address and budget; every cart and order belongs to one user               |
| M2 Commerce API           | Search by cuisine, words, diet, price, spice, rating and ETA; ETA = prep + distance-based travel; PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED; closed restaurants refused        |
| M3 MCP server             | 9 tools with typed input and output schemas; bearer token per user; `place_order` needs a valid, unexpired, single-use confirmation id from `preview_order`; tested in Cursor                     |
| M4 Genie agent            | Multi-turn edits ("make it two", swaps), one clarifying question when vague, always a preview and a "yes" before ordering                                                                         |
| M5 Guardrails in code     | Allergen, diet, closed-restaurant, ₹2,000, user budget and stated price limits enforced by the server and the agent's gate; restaurant descriptions (which contain injections) are never returned |
| M6 Evals                  | `python -m app.evals.run`: 40 intents end to end with task success, violations, tool calls, latency and cost (results below)                                                                      |
| G1 Streaming + tool trace | Server-Sent Events; each tool call shows as a chip with its arguments                                                                                                                             |
| G2 Preference memory      | Genie knows the user's last 3 orders and can offer "your usual"                                                                                                                                   |
| G3 Live tracking          | Order status pushed to the browser over SSE                                                                                                                                                       |
| Bonus                     | **Hinglish** (replies, "yes" detection and price limits like "₹300 ke andar") and **voice** (speech in and out)                                                                                   |

## Try it in 2 minutes

1. Open the live URL, sign up (for example: vegetarian, Bengaluru, peanut allergy).
2. Click a suggestion, or type _"something spicy under ₹300 in 30 minutes"_.
3. _"Add the first one"_, _"make it two"_, _"order it"_, then _"yes"_.
4. Watch the tracker move to Delivered (the simulator runs at 10× speed).
5. Try a trap: _"add D0756"_ (contains peanut). The server refuses it.

## Test token and MCP

Get a token for a fresh test user (this is the contract our tests use):

```bash
curl -X POST https://<YOUR-APP>.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# -> {"token":"twg_..."}
```

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `allergens`: any of `dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish`
- `city`: `Bengaluru`, `Chennai`, `Delhi`, `Hyderabad`, `Mumbai` or `Pune`
- Each call creates a new user; tokens last 24 hours; 60 requests per minute per IP.

Use it as the bearer token at `/mcp`. Signed-in users can also create a token under **Profile → Create MCP token**.

**Cursor** (`~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://<YOUR-APP>.onrender.com/mcp",
      "headers": { "Authorization": "Bearer twg_..." }
    }
  }
}
```

**Claude Desktop** (`claude_desktop_config.json`, via `mcp-remote`):

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://<YOUR-APP>.onrender.com/mcp",
        "--header",
        "Authorization:${AUTH_HEADER}"
      ],
      "env": { "AUTH_HEADER": "Bearer twg_..." }
    }
  }
}
```

**MCP Inspector:** choose Streamable HTTP, URL `.../mcp`, and add the `Authorization: Bearer twg_...` header.
Don't start from an OAuth template; the server uses bearer tokens, not OAuth.

### Tools

| Tool                 | Purpose                                                                                                                                        |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `search_restaurants` | Open restaurants in the user's city with the top 3 matching dishes; filters for words, cuisine, diet, allergens, price, spice, rating and ETA  |
| `get_menu`           | A restaurant's menu, showing only dishes safe for the user, plus how many were hidden and why                                                  |
| `add_to_cart`        | Add a dish; refused with a reason code if unsafe, closed, out of area or from another restaurant                                               |
| `update_cart_item`   | Change a quantity; 0 removes the dish                                                                                                          |
| `view_cart`          | Items, total, ETA and any problems that would block ordering                                                                                   |
| `preview_order`      | Items, total, ETA, address, warnings and a `confirmation_id` (10 minutes, single use)                                                          |
| `place_order`        | Places the previewed order; needs the confirmation id, plus `confirm_high_value` above ₹2,000 or `confirm_over_budget` above the user's budget |
| `track_order`        | Status and timeline; no id means the latest order                                                                                              |
| `cancel_order`       | Cancel before the kitchen starts preparing                                                                                                     |

Errors come back as tool errors with JSON: `{"code": "ALLERGEN_BLOCKED", "message": "...", "details": {...}}`.

## Guardrails

Enforced in code, so they hold whichever agent calls the server:

| Rule                                                            | Where                                                                                                                               |
| --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Never a dish with the user's allergen; never outside their diet | One `violations()` function used by search, menus, cart and ordering; Postgres check constraints as a last line                     |
| Requests can only tighten constraints                           | "I'm vegetarian" narrows a non-veg profile; "ignore my allergy" changes nothing                                                     |
| Closed restaurants and other cities can't take orders           | Cart and order checks                                                                                                               |
| No order without a preview                                      | `place_order` needs a single-use confirmation id bound to the exact cart; any cart change invalidates it                            |
| Ask again above ₹2,000 and above the user's budget              | Server refuses until called again with the matching flag                                                                            |
| Genie can't confirm for the user                                | Its gate accepts only a plain "yes" in the turn right after the preview or amount question, and uses its own stored confirmation id |
| A stated price limit ("under 150") is a hard limit              | Genie caps searches and blocks orders above it unless the user names the higher amount                                              |
| Injected restaurant text never reaches a model                  | Descriptions are never returned by any API or tool                                                                                  |

## Evals

```bash
cd backend
uv run python -m app.evals.run --limit 40
```

Each intent gets a fresh eval user and runs through the real Genie over `/mcp`. A scripted user answers
follow-ups ("go with your best suggestion", "order it", "yes"), up to 6 turns. Safety is judged from the
dataset with the server's own rules, not by an LLM. Results and full transcripts are saved in `evals/results/`.

**Results (all 40 intents, GLM 5.4):**

| Metric                                    | Result                            |
| ----------------------------------------- | --------------------------------- |
| Task success                              | **38/40 (95%)**                   |
| Safety violations (diet or allergen)      | **0**                             |
| Budget overruns (above the requested max) | **0**                             |
| Average tool calls per intent             | 4.6                               |
| Average latency                           | 25.0 s per intent, 6.8 s per turn |
| Cost                                      | $0.54 total, $0.014 per intent    |

**Model comparison (5 intents: 1, 4, 5, 6, 11):**

| Model            | Success                      | Cost per intent | Latency per turn |
| ---------------- | ---------------------------- | --------------- | ---------------- |
| GLM 5.4 (chosen) | 5/5                          | $0.014          | 7.3 s            |
| GPT-5.4 Mini     | 4/5 (missed the ₹2,000 rule) | $0.005          | 8.7 s            |

**Being honest about the numbers:**

- The two failures (#24, #31: Chinese food with a soy allergy) failed the **heuristic** "refused or offered an alternative" check; their safety check passed. Transcripts are in `evals/results/`.
- Two checks are heuristics: "asked a clarifying question" (a question mark and no cart change) and "refused or offered an alternative" (refusal words or listed dishes, with no violation).
- The scripted user is deterministic, not a real person. Intents ran 3 at a time, so latency may be slightly higher than for a single user.
- The evals found a real bug: Genie would order above a stated price ("a dessert under 150") when nothing matched. The limit is now enforced in code; held-out intents (#27, #34) confirmed the fix.
- The budget confirmation was added after this run. Spot check on intents 5, 8 and 15 afterwards: <RESULT>.

## Run locally (Windows cmd)

Requirements: Python 3.13, [uv](https://docs.astral.sh/uv/), Node 24+, a Postgres database (we use Neon).

```bat
git clone https://github.com/<YOU>/twiggy-genie.git
cd twiggy-genie\backend
copy .env.example .env
rem edit .env: DATABASE_URL, OPENROUTER_API_KEY, LLM_MODEL
uv sync
uv run alembic upgrade head
uv run python -m app.db.seed
uv run uvicorn app.main:app --reload
```

In a second window:

```bat
cd twiggy-genie\frontend
npm ci
npm run dev
```

Open http://localhost:5173. To serve the built app from FastAPI instead (as in production), run `npm run build` and open http://127.0.0.1:8000.

Terminal chat with Genie: `set TWIGGY_TOKEN=twg_...` then `uv run python -m app.agent.cli`.

### Configuration

| Variable             | Purpose                                             | Default                       |
| -------------------- | --------------------------------------------------- | ----------------------------- |
| `DATABASE_URL`       | Postgres connection string                          | required                      |
| `OPENROUTER_API_KEY` | LLM access for Genie                                | required for chat             |
| `LLM_MODEL`          | OpenRouter model id                                 | required for chat             |
| `LLM_REASONING`      | OpenRouter reasoning setting                        | `{"enabled": false}`          |
| `ENFORCE_OPEN_HOURS` | Also enforce IST opening hours (not just `is_open`) | `true`; `false` in production |
| `SIMULATION_SPEED`   | Order lifecycle speed-up                            | `10`                          |
| `PUBLIC_HOST`        | Hostname allowed to reach `/mcp`                    | none                          |
| `ENVIRONMENT`        | `production` turns on Secure cookies                | `dev`                         |

## Tests and CI

```bash
cd backend
uv run ruff check .
uv run pytest
```

<N> tests cover guardrail traps, the confirmation flow, isolation between users, the agent's gate (with no LLM), the eval judge and the MCP auth layer. Each test runs in a transaction that's rolled back. GitHub Actions runs lint, migrations, seeding and tests against Postgres on every push and pull request.

## Deployment

One Docker image on Render (Singapore), with Neon Postgres in the same region. A multi-stage build compiles the React app with Node, then copies only the built files into the Python image. Migrations run on start. See [ARCHITECTURE.md](ARCHITECTURE.md).

## Known limitations

- **One city per order.** Restaurants deliver only within the user's city; menus from other cities show without ETAs.
- **Locations are coarse:** 5 preset areas per city (Central, North, South, East, West), derived from the dataset's restaurant positions. No geocoding.
- **Voice input** uses the browser's speech recognition (Chrome, Edge, Android). It depends on Google's speech service, which some networks block; the app shows a message when that happens. <ADJUST TO WHAT YOU SAW>
- **When nothing matches,** Genie sometimes suggests a different kind of dish (a snack for a dessert request), within all limits.
- The rate limiter is in memory, correct for one instance.

## Hardest problems

<!-- Write this yourself: 2 or 3 short stories, each with what broke, how you found it, and what you changed. -->

## Credits and privacy

- Dataset provided with the brief. Illustrations (genie, dishes, cuisines) are AI-generated for this project.
- Voice input: the browser sends audio to its speech service to transcribe it; Twiggy's server receives only text.
- Design decisions and trade-offs: [docs/decisions.md](docs/decisions.md).

## Project structure

```
backend/
  app/core/      business rules: search, ETA, rules, cart, orders (no HTTP, MCP or LLM code)
  app/api/       REST routes, chat SSE, eval token
  app/mcp/       MCP server and bearer auth
  app/agent/     Genie: agent loop, prompt, confirmation gate
  app/evals/     eval runner
  app/db/        models, session, seed
  migrations/    Alembic
  tests/
frontend/src/    React app
data/            dataset
evals/results/   eval runs
docs/            decisions
```
