# Decisions

Each entry: what we chose, why, and what we gave up.

## Stack and deployment

### Python with FastAPI, and React with Vite

- **Why:** I know Python and React well, and FastAPI fits an API-first project with typed request and response models.
- **Trade-off:** two languages in one repo, and TypeScript types don't come from the Python models automatically.

### One URL, with FastAPI serving the frontend

- **Why:** one deploy and one domain, so no CORS setup and login cookies work without cross-site settings.
- **Trade-off:** the frontend isn't served from a CDN, so static files load a little slower for distant users.

### Render Starter and Neon, both in Singapore

- **Why:** Singapore is the region closest to India that both offer, and keeping the app and database together keeps every query fast. Starter is always on, so the judges' automated tests never hit a one-minute cold start.
- **Trade-off:** about $7 a month, which I must cancel after judging.

### Docker for deploys

- **Why:** one image can build React with Node and run Python, which makes the one-URL setup possible. The same image runs the same way anywhere.
- **Trade-off:** slower builds than Render's native Python runtime, and one more file to maintain.

### uv for dependencies

- **Why:** a deterministic lockfile and one tool for Python versions, environments and packages.
- **Trade-off:** less familiar to some reviewers than pip with requirements.txt.

## Catalogue schema and seed

### SQLAlchemy 2.0 with Alembic, not SQLModel

- **Why:** it's the industry standard, fully typed, and gives direct access to the Postgres features our guardrails rely on: arrays and check constraints. With SQLModel we'd drop down to SQLAlchemy for those anyway.
- **Trade-off:** more code and vocabulary than SQLModel for simple tables.

### Dataset IDs (R001, D0001) as primary keys

- **Why:** the brief's automated tests use these IDs, for example `get_menu` on R001. They're already unique, so generating new ones would only add a mapping layer.
- **Trade-off:** string keys are slightly larger than integers, which doesn't matter at 3,000 rows.

### Allergens as a Postgres array

- **Why:** "no dish containing peanut" becomes one simple query (`NOT allergens && ARRAY['peanut']`), with no join table.
- **Trade-off:** it ties us to Postgres. Moving to another database would need a join table.

### Price as integer rupees

- **Why:** floats can't represent money exactly (0.1 + 0.2 ≠ 0.3). Totals must be exact when compared against the ₹2,000 limit.
- **Trade-off:** paise can't be stored, which is fine because the dataset has whole-rupee prices only.

### veg_type as text with a check constraint, not an ENUM

- **Why:** changing a Postgres ENUM in a migration is painful, and a check constraint gives the same protection.
- **Trade-off:** the allowed values are written in the constraint and must be kept in step with the Python code.

### Check constraints in the database

- **Why:** defence in depth. If a value slips past Python validation through a bug, the database still refuses it. Spice level allows 0 because the README says 1–5 but the data contains 430 dishes at 0. The data wins.
- **Trade-off:** rules live in two places (Python and the database), so a change must be made in both.

### Sync SQLAlchemy with pool_pre_ping

- **Why:** sync code is simpler to write and debug, and our traffic is small. Neon suspends after 5 idle minutes and drops connections, so without `pool_pre_ping` the first request after a quiet spell fails with "SSL connection has been closed unexpectedly". With it, SQLAlchemy checks each connection and reconnects quietly.
- **Trade-off:** a tiny extra check per request, and async parts (like the MCP server) must call the database carefully.

### Neon branches: dev for local work, main for production

- **Why:** test carts and orders from my laptop never reach the database the judges use.
- **Trade-off:** every migration and seed must be applied to both branches.

### Seed: validate first, then upsert in one transaction

- **Why:** every row is checked before the database is touched, so bad data fails fast with a precise error naming the row and field. Upsert updates rows in place, so carts and orders that reference dish IDs stay valid, which delete-and-reinsert would break. One transaction means the data is never half-loaded.
- **Trade-off:** rows removed from the dataset are never deleted from the database. That would need a separate clean-up step.

### Restaurant descriptions stored unchanged

- **Why:** they contain prompt injections, but raw data stays raw. The defence goes where data leaves the system, through the MCP tools and the agent.
- **Trade-off:** every layer that outputs descriptions must remember this. It can't be fixed in one place at load time.

### Migrations run on container start

- **Why:** production's schema always matches the deployed code. If a migration fails, the app doesn't start and Render keeps the previous version running.
- **Trade-off:** safe only with one instance. Several instances would race to migrate, and we'd then need a separate release step.

## Users and auth

### UUID user ids

- **Why:** sequential ids (1, 2, 3) can be guessed and reveal how many users exist. UUIDs can't be guessed. Isolation still never relies on this alone: every query filters by the logged-in user.
- **Trade-off:** longer ids that are harder to read in logs.

### Profile fields on the user row

- **Why:** each user has exactly one profile, so a separate table would only add a join.
- **Trade-off:** if users ever needed several addresses, they'd need their own table.

### One token table, scoped by kind

- **Why:** web sessions and MCP tokens share one verification path, with expiry and revocation. The `kind` field means a session cookie can't be used as an MCP bearer token, or the reverse.
- **Trade-off:** one table serves two purposes, so every query must filter by kind.

### SHA-256 for tokens, bcrypt for passwords

- **Why:** passwords are short and guessable, so they need a deliberately slow hash. Tokens are 256 random bits, so guessing is impossible and a fast hash is safe. A fast, unsalted hash also lets us look tokens up by hash, which bcrypt's random salt prevents.
- **Trade-off:** bcrypt reads only the first 72 bytes of a password, so longer passwords are rejected with a clear error.

### Constant-time login failure

- **Why:** an unknown email still runs bcrypt against a dummy hash, so a failed login takes the same time and returns the same message whether or not the email exists. This prevents user enumeration.
- **Trade-off:** signup still reveals that an email is registered, because users need to be told. This is the normal compromise.

### Session cookie: httpOnly, SameSite=Lax, Secure in production

- **Why:** page scripts can't read the cookie, so an injected script can't steal it. SameSite=Lax stops other sites sending POSTs with it, which blocks CSRF. Secure keeps it on HTTPS in production.
- **Trade-off:** Secure is off locally, because local development uses plain HTTP.

### response_model as an allow-list

- **Why:** routes return only the fields in their output schema, so `password_hash` can never leave the API, even by accident.
- **Trade-off:** each new field must be added to the schema to appear in responses.

### Eval endpoint: open, rate-limited, ignores unknown fields

- **Why:** the judges' tests call it without a key, so it must be open. 60 requests a minute per IP stops anyone filling the database. Unknown fields are ignored because we don't control the judges' requests, but every field we use is strictly validated. Each call creates a fresh user with a 24-hour token.
- **Trade-off:** anyone can create eval users within the rate limit.

### In-memory rate limiter

- **Why:** simple and correct for one instance. The real client IP comes from Render's proxy headers, so visitors don't share one limit.
- **Trade-off:** limits reset on restart and aren't shared between instances. Several instances would need Redis.

### Delivery coordinates derived from city and area

- **Why:** no client can set coordinates, so nothing can move a user next to a restaurant to fake a short ETA. City centres come from the dataset's restaurant positions, with 4 areas about 4 km out.
- **Trade-off:** coarse locations. Real addresses would need a geocoding service.

## Search, menus and ETA

### ETA = dish prep + travel

- **Why:** travel is straight-line distance × 1.3 (roads aren't straight) at 25 km/h, rounded up so we never promise a time we can't meet. Checked on the data: intent #1 (≤ 30 minutes in Bengaluru) still has matching dishes.
- **Trade-off:** no traffic or time-of-day effects.

### One rules module for diet and allergens

- **Why:** search, menus, the cart and MCP all call `violations()`, so they can never disagree, and a fix in one place fixes all of them.
- **Trade-off:** none worth noting. This is the main reason the module exists.

### Constraints only tighten

- **Why:** a request can make the diet stricter or add allergens, never loosen them. "I'm vegetarian" narrows a nonveg profile; "ignore my allergy" changes nothing. Loosening requires editing the profile.
- **Trade-off:** a user who genuinely wants a one-off exception must change their profile first.

### Restaurant descriptions never leave the API

- **Why:** some contain prompt injections, and no feature needs them. With no field to carry the text, it can't reach an agent.
- **Trade-off:** users don't see restaurant descriptions.

### Delivery only within the user's city

- **Why:** cross-city delivery is meaningless. Menus from other cities still show, marked `delivers_to_you: false` with no ETA, so a test calling `get_menu` on any restaurant still works.
- **Trade-off:** no "nearby city" delivery.

### Search returns restaurants with their top 3 matching dishes

- **Why:** one tool call can answer "something spicy under ₹300", so the agent makes fewer calls and uses fewer tokens.
- **Trade-off:** the agent must call `get_menu` to see more than 3 dishes from a restaurant.

### Filtering in Python, not SQL

- **Why:** one city is 20 restaurants and about 500 dishes, filtered in milliseconds. The ETA is computed anyway, and the code stays readable.
- **Trade-off:** wouldn't scale to a real catalogue, which would need SQL filters and indexes.

### Times always in IST

- **Why:** Render runs on UTC, 5:30 behind IST. Server time would shift every restaurant's hours by 5.5 hours, a bug invisible on an IST laptop. Windows also needs the `tzdata` package for timezones.
- **Trade-off:** single-country assumption, which is fine because all six cities are in India.

### Open question: enforce opening hours?

- **Evidence:** at 00:33 IST, intent #1 returned nothing, because 108 of 120 restaurants open 10:00–23:00.
- **Options:** enforce `is_open` only, which is what the README requires and works at any hour, or also enforce IST hours, which is more realistic but fails night-time tests. It's controlled by `ENFORCE_OPEN_HOURS`.
- **Decision:** pending.

## Cart and guardrails

### One cart per user, from one restaurant

- **Why:** one kitchen and one delivery, as in real food apps; adding from another restaurant needs replace_cart.
- **Trade-off:** no mixed or group carts.

### One guardrail gate for every cart change

- **Why:** add and update both call check_dish (exists, allergen, diet, delivery city, open), so no path can skip it.
- **Trade-off:** every new cart operation must remember to use it.

### Re-check the cart against the current profile

- **Why:** a check is only true when it runs (time of check to time of use). A new allergy must flag existing lines.
- **Trade-off:** a slightly heavier cart view.

## Orders

### Confirmation id bound to the cart

- **Why:** random, single-use, 10 minutes, tied to the user and a fingerprint of dishes, quantities and prices. Proven by experiment: without the fingerprint, a user who previewed 1 dish would be charged for 2.
- **Trade-off:** any cart change means a new preview.

### Lock the confirmation row

- **Why:** two simultaneous place_order calls can't both use one confirmation.
- **Trade-off:** none in practice.

### Status calculated, not stored

- **Why:** background jobs stop on every Render deploy; the clock never does. Only cancellation is stored.
- **Trade-off:** can't model random real-world delays.

### Simulator at 10× speed

- **Why:** a full lifecycle is visible in about 3 minutes.
- **Trade-off:** the "arrives at" time is demo time; the UI says so.

### Opening hours not enforced in production

- **Evidence:** at 00:33 IST, intent #1 returned nothing, because 108 of 120 restaurants open 10:00–23:00. Evals must be reproducible at any hour, and the README only requires is_open.
- **Trade-off:** less realistic. ENFORCE_OPEN_HOURS=true switches it back on.

## MCP

### Own bearer middleware instead of the SDK's OAuth

- **Why:** we issue our own tokens, and the brief asks for a bearer token per user. One auth path for web and MCP.
- **Trade-off:** clients expecting OAuth discovery must be given a token.

### Identity only from the token

- **Why:** no tool takes a user id, so neither an agent nor an injection can act as someone else.
- **Trade-off:** none.

### Business errors as tool errors with codes

- **Why:** agents react to codes such as ALLERGEN_BLOCKED; the message tells them exactly what to do next.
- **Trade-off:** error messages are part of the API and must be kept accurate.

## Genie

### Genie uses our own MCP over HTTP

- **Why:** the same tools and guardrails as any client; no shortcuts.
- **Trade-off:** one extra local hop per tool call.

### The confirmation gate in code

- **Why:** the model invented a confirmation id (CONF-83921) and could say yes on the user's behalf. The gate accepts only a plain yes in the turn right after the preview and uses its own stored id.
- **Trade-off:** a user who answers something else must see the preview again.

### Reasoning off

- **Why:** GLM 5.4 spent its whole 700-token output on hidden reasoning and replied with nothing.
- **Trade-off:** possibly weaker on very complex requests; evals show it isn't needed here.

### Model: GLM 5.4

- **Why:** 5/5 vs GPT-5.4 Mini's 4/5 on the same intents (Mini missed the ₹2,000 rule), and faster per turn.
- **Trade-off:** about 3× Mini's cost per intent ($0.014 vs $0.005).

## Evals

### Scripted user; safety judged from the dataset

- **Why:** deterministic and free; ground truth instead of an LLM's opinion.
- **Trade-off:** two checks are heuristics, labelled as such in the report.

### Stated price limit moved into code

- **Evidence:** #34 ordered ₹272 for "a dessert under 150" after a vague "go with your best suggestion". Held-out intents #27 and #34 caught what tuning on #20 alone would have missed.
- **Trade-off:** the user must name a higher amount to go above their own limit.

## Frontend and extras

### One URL

- **Why:** FastAPI serves the built React app: no CORS, cookies just work, one deploy.
- **Trade-off:** no CDN for static files.

### Budget confirmation in the server

- **Why:** hidden tests use their own agent; a warning depends on their prompt, a refusal doesn't.
- **Trade-off:** one extra confirmation for orders above the user's budget.

### Voice in the browser

- **Why:** no server cost. Diagnosed carefully: the microphone recorded, but Chrome's speech service was aborted on one network; it worked on a phone.
- **Trade-off:** depends on Google's speech service being reachable.

### Known risk: cross-city test dishes

- **Why:** the brief's tests use D0001 (Bengaluru). If a test user is in another city, delivery-area rules refuse it. Kept, because cross-city delivery is wrong.
- **Trade-off:** a possible hidden-test failure, accepted deliberately.
