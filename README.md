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

## Important limits right now

- **Rates are sample data** from the `SAMPLE` provider until a licensed feed is contracted (spec 10.6).
  Admins can publish manual rates, always labelled manual with a reason.
- **Push notifications** go to a stub that only logs. Alerts always reach the in-app inbox. To go
  live, implement `PushSender` in `backend/app/services/notifications.py`, use it in
  `app/worker.py`, and run `python -m app.worker` as a service.
- **ERP connectors** will be mock adapters behind the canonical contract (spec 5.2) until each
  product's API is confirmed.
