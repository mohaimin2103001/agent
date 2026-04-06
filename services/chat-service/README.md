# chat-service

Conversation runtime and audit service built with FastAPI.

## Responsibilities

- Public and authenticated chat handling
- Conversation and message persistence rules
- AI model response orchestration
- Provider health checks (OpenRouter and Gemini)
- Admin activity timeline and analytics
- New conversation webhook dispatch

## Main Endpoints

- `POST /chat`
- `GET /conversations/{agent_id}` (owner scope)
- `GET /conversations/{conversation_id}/messages` (owner scope)
- `GET /conversations/public/{agent_id}/mine` (logged-in user shared-link history)
- `GET /conversations/public/{conversation_id}/messages` (logged-in user shared-link history)
- `GET /internal/analytics/{agent_id}`
- `GET /admin/activity` (admin)
- `GET /health/providers`

## Environment Variables

- `DATABASE_URL` (required): shared Postgres connection string
- `AUTH_SERVICE_URL` (required in distributed runtime)
- `AGENT_SERVICE_URL` (required in distributed runtime)
- `OPENROUTER_API_KEY` (optional but recommended)
- `GEMINI_API_KEY` (optional but recommended)

## Local Run

```bash
cd services/chat-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8083
```

## Docker Run

```bash
docker compose up --build chat-service
```

## Persistence Rules

- Logged-in bearer user: history persisted and user-linked.
- API key caller: history persisted and tagged as programmatic API user.
- Anonymous caller: no user conversation persistence, but audit records are still created.

## Webhook Behavior

- Trigger: first saved message of a newly created conversation.
- Dispatch payload fields:
  - `agentId`
  - `conversationId`
- Dispatch is async background task.

## Error Model

All errors return:

```json
{ "error": "message" }
```
