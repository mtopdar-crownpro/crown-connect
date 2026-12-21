# Build plan (agreed 17 Dec 2026)

1. **Foundation**: repo, API contract, sign-in and organisations, database, test server.
2. **P0 MVP**: rates with history and stale badges, regional rates, three calculators, alerts,
   news, events, learning, basic directory, ERP enquiry form, admin console. English and Hindi.
3. **P1 community**: verified listings, suppliers, jobs, buy/sell enquiries, discussion groups with
   moderation, ERP connector framework with mock adapters for all four products.
4. **P2 and go live**: premium plan switches, basic analytics, deployed web app, Android test build.

Swappable until external dependencies are ready: licensed rate feed, real ERP connectors, app store
publishing.

## Step 1 status
- [x] FastAPI backend: auth (register, login, refresh), profile and preferences, organisations
- [x] Rates: markets, latest with stale flag, history, compare, admin manual publish, idempotent ingestion
- [x] Calculators FR-03/04/05 with Decimal arithmetic, matching the spec's examples
- [x] PostgreSQL schema via Alembic, sample seed data, audit log, uniform error envelope
- [x] Docker and docker-compose for the server
- [ ] Push to GitHub (waiting for GitHub connection)
- [ ] Deploy to the cloud server

## Step 2 status
- [x] Flutter app: sign-in, rates with history, three calculators, English and Hindi
- [ ] Regional comparison and favourite markets, saved calculations
- [ ] Alerts, news, events, learning, directory, ERP enquiry form
- [ ] Admin console
