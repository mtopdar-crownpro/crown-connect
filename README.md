# Crown Connect

One mobile and web app for the jewellery community, whether or not a jeweller uses a Nimbus ERP
(CrownLite, CrownPro, CrownBiz, Crown 24K). Requirements: *Crown Connect Functional and Technical
Requirements Document* (FR-01 to FR-15).

## Repository layout

| Path | What it is |
| --- | --- |
| `backend/` | FastAPI API (Python 3.12+), PostgreSQL, Alembic migrations |
| `contracts/openapi.json` | Generated API contract shared by every client |
| `apps/mobile/` | Flutter app for Android, iOS and web (coming in step 2) |
| `apps/admin/` | React/TypeScript admin console (coming in step 2) |
| `docs/` | Build plan and decisions |

## Run the API locally

```bash
cd backend
uv sync
export CC_DATABASE_URL=postgresql+psycopg://crown:crown@localhost:5432/crown
uv run alembic upgrade head
uv run python -m app.seed --admin-email admin@example.com --admin-password 'change-me'
uv run uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for interactive API docs.

## Run on a server with Docker

```bash
cp .env.example .env    # set real secrets
docker compose up -d --build
docker compose exec api uv run python -m app.seed --admin-email you@example.com --admin-password '...'
```

## Tests

```bash
cd backend && uv run pytest
```

Tests encode the acceptance criteria from the requirements document (for example FR-03: 10 g of
916 at INR 7,000/g pure = INR 64,120).

## News, events and learning videos

Editors and moderators work through `/v1/admin/content`, `/v1/admin/events` and `/v1/admin/learning`:
create, submit, review, publish, correct and unpublish, with a history for each item. A second person
must approve every version. While only one person runs the desk, set `CC_ALLOW_SELF_REVIEW=true`; those
approvals are marked in the history. Corrections to a live item stay hidden until approved.

## Important limits right now

- **News, events and videos are invented samples** titled `[SAMPLE]`; the sample video links do not play.

- **Rates are sample data** from the `SAMPLE` provider until a licensed feed is contracted (spec 10.6).
  Admins can publish manual rates, always labelled manual with a reason.
- **ERP connectors** will be mock adapters behind the canonical contract (spec 5.2) until each
  product's API is confirmed.
