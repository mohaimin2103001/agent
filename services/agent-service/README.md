# agent-service

Agent configuration and ownership service built with FastAPI.

## Responsibilities

- Create/list/delete agents per user
- Expose public agent metadata for chat clients
- Agent analytics aggregation via chat-service
- API key generation/rotation metadata per user
- Webhook test endpoint for dashboard validation
- Admin-level global agent view

## Main Endpoints

- `POST /agents`
- `GET /agents`
- `GET /agents/{agent_id}`
- `DELETE /agents/{agent_id}`
- `GET /agents/public/{agent_id}`
- `GET /agents/{agent_id}/analytics`
- `POST /agents/{agent_id}/webhook-test`
- `POST /apikeys`
- `GET /apikeys`
- `GET /admin/agents` (admin)

## Environment Variables

- `DATABASE_URL` (required): shared Postgres connection string
- `AUTH_SERVICE_URL` (required in distributed runtime)
- `CHAT_SERVICE_URL` (required in distributed runtime)

## Local Run

```bash
cd services/agent-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8082
```

## Docker Run

```bash
docker compose up --build agent-service
```

## Webhook Test Endpoint

`POST /agents/{agent_id}/webhook-test`

- Requires bearer token
- Allowed for agent owner or admin
- Sends a test POST to saved `webhook_url`
- Returns status:
  - `success` boolean
  - `statusCode` from destination (if available)
  - `message`
  - `destination`

## Error Model

All errors return:

```json
{ "error": "message" }
```
