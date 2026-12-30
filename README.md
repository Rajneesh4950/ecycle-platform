# ReCircle — E-waste coordination MVP

An auditable starter platform for universal electronic-waste submissions, recycler matching, pickup coordination, and clearly labeled simulated processing. The repository is split into `backend/` (FastAPI, SQLite for local development, SQL schema for PostgreSQL) and `frontend/` (React + TypeScript + Tailwind + Recharts).

## Run locally

1. Backend: `cd backend`, create a virtual environment, install `requirements.txt`, set `JWT_SECRET` to a long random value, then run `uvicorn app.main:app --reload`.
2. Frontend: `cd frontend`, run `npm install` and `npm run dev`.
3. Open the Vite URL and create an account. The database seeds product categories and explicitly marked DEMO recyclers.

Local mode uses SQLite and an in-process WebSocket stream. Use `backend/schema.sql` as a PostgreSQL baseline for deployment. Demo recyclers cannot accept real collections. No physical pickup or recycling is represented as completed.

## Implemented workflow

- JWT signup/login, role checks, audit events, validated submissions, and image uploads.
- Database-backed extensible categories, multi-item submissions, condition, quantity, and address.
- Supervisor workflow persists classification, condition/hazard assessment, route recommendation, recycler matching, and tracking logs.
- Requests use clearly labeled simulation mode; status changes are persisted and broadcast over WebSockets.
- API docs are available at `/docs`.

The current assessment and matching agents perform deterministic backend tasks on submitted data. Vision inference, a LangGraph/LLM runtime, the recycler/admin portals, notifications, maps, partner APIs, evidence review, and digital certificates are not implemented yet. See [API.md](API.md) for endpoint details and boundaries.

This is a local MVP scaffold, not a production deployment. Before public deployment, use HTTPS, PostgreSQL, a managed secret, private object storage, malware scanning, robust rate limiting, email verification, and admin-managed recycler verification.
