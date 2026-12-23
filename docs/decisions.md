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
