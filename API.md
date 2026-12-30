# API contract (MVP)

Base URL: `http://localhost:8000`. Protected requests use `Authorization: Bearer <JWT>`.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | Public | Create a user account and issue a 12-hour token |
| POST | `/api/auth/login` | Public | Verify credentials and issue a token |
| GET | `/api/categories` | Public | Read the extensible product category list |
| POST | `/api/upload` | Authenticated | Store a JPEG, PNG, or WebP image (5 MB maximum) |
| POST | `/api/requests` | Authenticated | Create a multi-item request, execute assessment/matching steps, and record audit and event rows |
| GET | `/api/requests` | Authenticated | List the caller's requests; admin role can list all |
| POST | `/api/requests/{id}/simulate/advance` | Authenticated | Advance one persisted simulated workflow stage |
| GET | `/api/analytics` | Authenticated | Return request counts and the caller's seven-day item totals |
| WS | `/api/ws/requests/{id}?access_token=...` | Authenticated | Subscribe to status event broadcasts for an owned request (admin can subscribe to any) |

Request creation body:

```json
{
  "items": [{"category": "Batteries & power banks", "description": "Small battery pack", "condition": "Unknown", "quantity": 2, "image_key": null}],
  "address": "12 Green Street, Central",
  "preferred_time": "Weekend"
}
```

New requests start as `SIMULATED`. Event responses include a `simulated` field. Demo recyclers are unverified seed records and no partner API is contacted.

## Workflow boundary

Current backend agents are deterministic task handlers: they save user-provided category/condition, flag battery-related categories, recommend a generic route, select a matching DEMO listing, and persist tracking actions. There is no vision model, LLM/LangGraph runtime, outbound notification provider, external map, real recycler API, evidence review screen, or admin management UI in this MVP. Agent names in logs describe backend tasks that ran; they do not claim model inference. The PostgreSQL schema is a deployment baseline; SQLite is used by the local runnable API.
