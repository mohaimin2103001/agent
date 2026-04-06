# AI Agent Management Platform (FastAPI + Next.js)

## What This Platform Does

This project provides a full multi-service AI agent platform where users can:

- Create custom AI agents with model, prompt, temperature, and webhook settings
- Share public chat links for those agents
- Keep personal conversation history when logged in
- Use API keys for server-to-server usage
- Embed agents into external websites using a generated HTML tag
- Run admin monitoring to inspect users, agents, and activity

## Documentation Map

- Overall docs: this file
- Frontend docs: [frontend/README.md](frontend/README.md)
- Auth service docs: [services/auth-service/README.md](services/auth-service/README.md)
- Agent service docs: [services/agent-service/README.md](services/agent-service/README.md)
- Chat service docs: [services/chat-service/README.md](services/chat-service/README.md)

## Setup Instructions

1. Clone the repository.
2. Copy environment file:

```bash
cp .env.example .env
```


3. Fill required values in `.env`:
- `DATABASE_URL` (Neon Postgres URL)
- `JWT_SECRET`
- `OPENROUTER_API_KEY`
- `GEMINI_API_KEY`

4. Docker path:

```bash
docker compose up --build
```

5. Open app at `http://localhost:3100`.

## Required Environment Variables

Root `.env` values used by Docker compose:

- `DATABASE_URL`: shared Postgres/Neon DB connection string
- `JWT_SECRET`: JWT signing secret for auth-service
- `ADMIN_EMAIL`: account that gets admin privileges
- `OPENROUTER_API_KEY`: OpenRouter API key for chat model calls
- `GEMINI_API_KEY`: Gemini API key for health/fallback checks
- `AUTH_SERVICE_URL`: internal service URL (docker default: `http://auth-service:8081`)
- `AGENT_SERVICE_URL`: internal service URL (docker default: `http://agent-service:8082`)
- `CHAT_SERVICE_URL`: internal service URL (docker default: `http://chat-service:8083`)
- `NEXT_PUBLIC_AUTH_URL`: browser-visible auth API URL
- `NEXT_PUBLIC_AGENT_URL`: browser-visible agent API URL
- `NEXT_PUBLIC_CHAT_URL`: browser-visible chat API URL

### Docker Run Notes (Windows + Mac + Linux)

- Make sure Docker Desktop (or Docker Engine) is installed and running.
- From the project root, run:

```bash
docker compose up --build -d
```

- Confirm all containers are healthy/running:

```bash
docker compose ps
```

- Expected published ports:
  - `frontend` -> `3100` (container port `3000`)
  - `auth-service` -> `8081`
  - `agent-service` -> `8082`
  - `chat-service` -> `8083`

Service-to-service traffic inside Docker uses container DNS names (`auth-service`, `agent-service`, `chat-service`) through `docker-compose.yml`, so backend services do not rely on `localhost` internally.

### Manual Local Run (without Docker)

1. Start each backend service in its own terminal:

```bash
cd services/auth-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8081
```

```bash
cd services/agent-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8082
```

```bash
cd services/chat-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8083
```

2. Start frontend:

```bash
cd frontend
npm install
npm run dev
```

## Architecture Diagram

```text
                          +----------------------+
                          |      Frontend        |
                          |      Next.js         |
                          |      :3100           |
                          +----------+-----------+
                                     |
          ------------------------------------------------------
          |                         |                          |
          v                         v                          v
+-------------------+      +-------------------+      +-------------------+
|   auth-service    |      |   agent-service   |      |   chat-service    |
|      FastAPI      |      |      FastAPI      |      |      FastAPI      |
|       :8081       |      |       :8082       |      |       :8083       |
+---------+---------+      +---------+---------+      +---------+---------+
          |                          |                          |
          |                          +---------+----------------+
          |                                    |
          v                                    v
                 +-----------------------------------------+
                 |         Neon Postgres (shared DB)       |
                 +-----------------------------------------+

chat-service --> OpenRouter (gpt-oss-120b)
chat-service --> Gemini API (fallback/alternate)
```

## Feature Summary

- Authentication with JWT and role-based admin access
- Agent lifecycle management (create/list/delete/public profile)
- Conversation persistence by identity mode:
  - logged-in user: saved and user-linked
  - API-key caller: saved and tracked as programmatic
  - anonymous visitor: no user history persistence
- Admin insights:
  - user listing
  - all-agent analytics summary
  - cross-thread activity timeline
- Provider health diagnostics (OpenRouter and Gemini)
- Webhook dispatch on new conversation creation
- Manual webhook test button per agent
- Website embed widget generation for each agent

## Core Flows

### 1. User Dashboard Flow

1. User logs in and receives JWT.
2. Dashboard loads profile, agent list, and API key status.
3. User creates agent with prompt/model/temperature/webhook URL.
4. User can open agent detail, chat, generate API key, test webhook, or generate embed tag.

### 2. Shared Chat Flow

1. Visitor opens shared chat URL `/chat/{agentId}`.
2. Agent public configuration is loaded from agent-service.
3. If visitor is logged in, chat history is persisted and visible to that user later.
4. If visitor is anonymous, chat runs without user history persistence.
5. Admin can still inspect activity through audit logs.

### 3. Webhook Flow (Automatic)

1. A new saved conversation starts in chat-service.
2. chat-service triggers async webhook call using agent `webhook_url`.
3. Payload includes conversation context:
   - `agentId`
   - `conversationId`

### 4. Webhook Flow (Manual Test)

1. In Dashboard, click `Test Webhook` for an agent.
2. Frontend calls `POST /agents/{agent_id}/webhook-test`.
3. agent-service sends test payload to configured webhook URL.
4. Dashboard toast displays success/failure with status details.

## API Documentation

### auth-service (8081)

#### POST /auth/signup
Request:
```json
{ "email": "user@example.com", "password": "secret123" }
```
Response:
```json
{ "data": { "token": "jwt-token" } }
```

#### POST /auth/login
Request:
```json
{ "email": "user@example.com", "password": "secret123" }
```
Response:
```json
{ "data": { "token": "jwt-token" } }
```

#### GET /auth/verify
Headers: `Authorization: Bearer <token>`
Response:
```json
{ "data": { "userId": "uuid", "email": "user@example.com" } }
```

#### GET /auth/verify-apikey
Headers: `x-api-key: <raw-key>`
Response:
```json
{ "data": { "userId": "uuid" } }
```

### agent-service (8082)

#### POST /agents
Headers: `Authorization: Bearer <token>`
Request:
```json
{
  "name": "Support Agent",
  "system_prompt": "You are a concise support bot.",
  "temperature": 0.7,
  "model": "openai/gpt-oss-120b:free",
  "webhook_url": "https://example.com/hook"
}
```
Response:
```json
{ "data": { "agent": { "id": "uuid", "name": "Support Agent" } } }
```

#### GET /agents
Headers: `Authorization: Bearer <token>`
Response:
```json
{ "data": { "agents": [] } }
```

#### GET /agents/:id
Headers: `Authorization: Bearer <token>`
Response:
```json
{ "data": { "agent": { "id": "uuid" } } }
```

#### GET /agents/public/:id
Response:
```json
{ "data": { "id": "uuid", "name": "Public Agent" } }
```

#### DELETE /agents/:id
Headers: `Authorization: Bearer <token>`
Response: `204 No Content`

#### GET /agents/:id/analytics
Headers: `Authorization: Bearer <token>`
Response:
```json
{
  "data": {
    "totalConversations": 0,
    "totalMessages": 0,
    "lastActivity": null
  }
}
```

#### POST /agents/:id/webhook-test
Headers: `Authorization: Bearer <token>`
Response:
```json
{
  "data": {
    "success": true,
    "statusCode": 200,
    "message": "Webhook delivered",
    "destination": "https://example.com/hook"
  }
}
```

#### POST /apikeys
Headers: `Authorization: Bearer <token>`
Response:
```json
{ "data": { "key": "raw-key-visible-once" } }
```

#### GET /apikeys
Headers: `Authorization: Bearer <token>`
Response:
```json
{ "data": { "hasKey": true, "createdAt": "2026-03-30T00:00:00Z" } }
```

### chat-service (8083)

#### POST /chat
Request:
```json
{ "agentId": "uuid", "message": "Hello", "conversationId": null }
```
Headers (optional): `x-api-key: <raw-key>`
Response:
```json
{ "data": { "reply": "Hi there", "conversationId": "uuid" } }
```

#### GET /conversations/:agentId
Headers: `Authorization: Bearer <token>`
Response:
```json
{
  "data": [
    {
      "id": "uuid",
      "startedAt": "2026-03-30T00:00:00Z",
      "messageCount": 2,
      "firstMessage": "Hello"
    }
  ]
}
```

#### GET /conversations/:conversationId/messages
Headers: `Authorization: Bearer <token>`
Response:
```json
{
  "data": {
    "messages": [
      { "role": "user", "content": "Hello", "createdAt": "2026-03-30T00:00:00Z" }
    ]
  }
}
```

## AI Tools Usage

- Tools used: GPT-5.3-Codex for architecture translation and implementation scaffolding.
- Estimated time saved: ~6-8 hours.
- Helpful prompt example: "Convert this Node.js microservice spec into FastAPI services with the same APIs and Docker setup."
- One challenge faced: preserving original multi-service boundaries while changing backend language/runtime.

## Agent Embed Widget

- In Dashboard -> each agent now has an `HTML Tag` button.
- Copy the generated tag and paste it inside the target website's `<body>`.
- The script renders a floating chat button; clicking it opens an embedded chat panel for that agent.

Example tag:

```html
<script src="http://localhost:3000/embed-agent.js" data-agent-id="YOUR_AGENT_ID" data-title="Chat with us"></script>
```

## Webhook Testing Guide

How to verify webhook works:

1. Open `https://webhook.site` and copy your unique URL.
2. Save that URL in an agent's webhook field.
3. Click `Test Webhook` from dashboard agent card.
4. Confirm success toast in dashboard.
5. Confirm request arrival at webhook.site.

You can also verify automatic webhook dispatch by sending the first logged-in message in a new conversation for that agent.

## Troubleshooting

- Dashboard stuck on loading:
  - clear invalid local token and login again
  - confirm auth-service is healthy on `:8081`
- Admin page not showing users:
  - ensure login email matches `ADMIN_EMAIL`
  - log out and log back in to refresh role token path
- Webhook not arriving:
  - confirm webhook URL is reachable from Docker host
  - test with webhook.site first
  - check destination returns HTTP 2xx

## Production Notes

- Replace local URLs with real domain and TLS endpoints.
- Restrict CORS to allowed origins.
- Use managed secrets store for API keys and JWT secret.
- Add structured logging + retry policy for webhook delivery if guaranteed delivery is required.

## Tech Choices

- FastAPI over Spring Boot: faster iteration in Python, excellent async support, concise code.
- NeonDB: managed serverless Postgres with low operational overhead.
- Micro-service architecture: clear bounded contexts (auth, agent, chat), easier scaling and isolated ownership.
