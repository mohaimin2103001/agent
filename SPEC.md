# AI Agent Management Platform — Full Spec

---

## What We're Building

A SaaS platform where users sign up, create AI chatbot "agents", and embed them on any website.

---

## Tech Stack

| Layer            | Tech                                         |
| ---------------- | -------------------------------------------- |
| Backend          | Node.js + Hono (TypeScript)                  |
| Database         | NeonDB (serverless Postgres) via Drizzle ORM |
| Frontend         | Next.js 15+ (TypeScript)                     |
| LLM              | OpenRouter API (free models only)            |
| Package Manager  | pnpm                                         |
| Containerization | Docker + Docker Compose                      |

---

## Architecture — 3 Backend Services

One monorepo, three separate Hono apps. Each runs on its own port, has its own Drizzle schema, and owns its domain completely. They talk to each other via simple HTTP calls.

```
/
├── services/
│   ├── auth-service/      (port 8081)
│   ├── agent-service/     (port 8082)
│   └── chat-service/      (port 8083)
├── frontend/              (port 3000)
├── docker-compose.yml
├── .env.example
└── README.md
```

### Who Does What

**auth-service** — signup, login, JWT generation, token verification  
**agent-service** — agent CRUD, API key management, analytics  
**chat-service** — public chat, conversations, messages, webhook firing, LLM calls

### Inter-Service Communication

chat-service calls agent-service to validate an agent exists before chatting.  
chat-service calls auth-service to verify API key on programmatic requests.  
Both via plain HTTP using the internal Docker network (or localhost in dev).

---

## Folder Structure Per Service

Every service follows the same type of structure:

```
auth-service/
├── src/
│   ├── index.ts           ← Hono app entry, mounts all routes
│   ├── modules/
│   │   └── auth/
│   │       ├── routes.ts  ← route definitions
│   │       ├── service.ts ← business logic
│   │       └── schema.ts  ← Drizzle table definitions
│   └── lib/
│       └── db.ts          ← Neon + Drizzle client
├── Dockerfile
├── .env.example
└── package.json
```

Same pattern for agent-service and chat-service.

---

## Database Schema

All services share one NeonDB database but each owns specific tables.

### auth-service owns:

```sql
users (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email       TEXT UNIQUE NOT NULL,
  password    TEXT NOT NULL,  -- bcrypt hashed
  created_at  TIMESTAMP DEFAULT NOW()
)
```

### agent-service owns:

```sql
agents (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name          TEXT NOT NULL,
  system_prompt TEXT NOT NULL,
  temperature   DECIMAL(3,2) DEFAULT 0.7,  -- between 0.0 and 1.0
  model         TEXT NOT NULL DEFAULT 'stepfun-ai/step-3.5-flash:free',
  webhook_url   TEXT,  -- nullable, optional
  created_at    TIMESTAMP DEFAULT NOW()
)

api_keys (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  key_hash   TEXT NOT NULL,  -- store SHA-256 hash only, NEVER the raw key
  created_at TIMESTAMP DEFAULT NOW()
)
```

### chat-service owns:

```sql
conversations (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  agent_id   UUID NOT NULL,  -- no FK since cross-service
  started_at TIMESTAMP DEFAULT NOW()
)

messages (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
  content         TEXT NOT NULL,
  created_at      TIMESTAMP DEFAULT NOW()
)
```

---

## All API Endpoints

### auth-service (port 8081)

```
POST /auth/signup
Body:    { email, password }
Returns: { token }  (JWT)
Errors:  400 if email exists, 400 if missing fields

POST /auth/login
Body:    { email, password }
Returns: { token }
Errors:  401 if wrong credentials

GET /auth/verify
Headers: Authorization: Bearer <token>
Returns: { userId, email }
Errors:  401 if invalid/expired token

GET /auth/verify-apikey
Headers: x-api-key: <raw_key>
Returns: { userId }
Errors:  401 if invalid key
```

### agent-service (port 8082)

All routes except `/agents/public/:id` require `Authorization: Bearer <token>`.

```
POST /agents
Body:    { name, system_prompt, temperature, model, webhook_url? }
Returns: { agent }  (201)

GET /agents
Returns: { agents: [...] }

DELETE /agents/:id
Returns: 204 No Content
Errors:  404 if not found or not owned by user

GET /agents/:id
Returns: { agent }  ← includes all fields including webhook_url, model

GET /agents/public/:id       ← NO AUTH — used by chat-service
Returns: { id, name, system_prompt, temperature, model, webhook_url }

GET /agents/:id/analytics
Returns: { totalConversations, totalMessages, lastActivity }
Note: analytics data is fetched from chat-service internally

POST /apikeys
Returns: { key }  ← raw key shown ONCE here, then never again
Note: on second call, revoke old key and generate new one

GET /apikeys
Returns: { hasKey: true/false, createdAt? }
Note: never return the actual key, just whether it exists
```

### chat-service (port 8083)

```
POST /chat
Body:    { agentId, message, conversationId? }
Auth:    Either public (no auth) OR x-api-key header for programmatic use
Returns: { reply, conversationId }

Flow inside POST /chat:
  1. Validate agentId → GET agent-service/agents/public/:id
  2. If x-api-key present → verify via auth-service/auth/verify-apikey
  3. If conversationId given → use it, else create new conversation
  4. If NEW conversation → immediately POST webhook (fire & forget)
  5. Save user message
  6. Build messages array: [{ role: system, content: agent.system_prompt }, ...last 10 messages]
  7. Call OpenRouter with agent.model and agent.temperature
  8. Save AI response
  9. Return { reply, conversationId }

GET /conversations/:agentId
Returns: list of conversations for that agent
  Each item: { id, startedAt, messageCount, firstMessage }
  Note: this endpoint is called by dashboard — requires agent ownership check
  Auth: Bearer token → verify with auth-service → then check agent belongs to user via agent-service

GET /conversations/:conversationId/messages
Returns: { messages: [{ role, content, createdAt }] }
Auth: Bearer token required
```

---

## LLM Integration

Uses the `openai` npm package as an HTTP client — but pointed at OpenRouter, not OpenAI. No OpenAI account or payment needed. OpenRouter's API is fully compatible with the OpenAI SDK format, so we reuse it and just swap the `baseURL`. Lives in `chat-service/src/lib/llm.ts`.

```typescript
import OpenAI from "openai";

const client = new OpenAI({
  apiKey: process.env.OPENROUTER_API_KEY,
  baseURL: "https://openrouter.ai/api/v1",
  defaultHeaders: {
    "HTTP-Referer": "http://localhost:3000",
    "X-Title": "AI Agent Platform",
  },
});

export async function generateReply(
  messages: { role: string; content: string }[],
  model: string,
  temperature: number,
): Promise<string> {
  try {
    const res = await client.chat.completions.create({
      model,
      messages,
      temperature,
    });
    return res.choices[0]?.message?.content?.trim() ?? "No response";
  } catch {
    try {
      // fallback to a different reliable free model
      const res = await client.chat.completions.create({
        model: "openai/gpt-oss-20b:free",
        messages,
        temperature,
      });
      return res.choices[0]?.message?.content?.trim() ?? "No response";
    } catch {
      return "I'm temporarily unavailable. Please try again in a moment.";
    }
  }
}
```

### Available Free Models (shown in agent creation dropdown)

```typescript
export const FREE_MODELS = [
  {
    label: "StepFun Step 3.5 Flash — 256K ctx (Default)",
    value: "stepfun-ai/step-3.5-flash:free",
  },
  { label: "MiniMax M2.5 — 196K ctx", value: "minimax/minimax-m2.5:free" },
  {
    label: "NVIDIA Nemotron 3 Super — 262K ctx",
    value: "nvidia/nemotron-3-super:free",
  },
  {
    label: "Qwen3 Next 80B — 262K ctx",
    value: "qwen/qwen3-next-80b-a3b-instruct:free",
  },
  {
    label: "OpenAI gpt-oss-120b — 131K ctx",
    value: "openai/gpt-oss-120b:free",
  },
  { label: "OpenAI gpt-oss-20b — 131K ctx", value: "openai/gpt-oss-20b:free" },
  {
    label: "Mistral Small 3.1 24B — 128K ctx",
    value: "mistralai/mistral-small-3.1-24b-instruct:free",
  },
  { label: "Z.ai GLM 4.5 Air — 131K ctx", value: "z-ai/glm-4.5-air:free" },
  {
    label: "NVIDIA Nemotron Nano 30B — 256K ctx",
    value: "nvidia/nemotron-3-nano-30b-a3b:free",
  },
  {
    label: "Arcee Trinity Large — 131K ctx",
    value: "arcee-ai/trinity-large-preview:free",
  },
];
```

---

## Webhook Behavior

When a new conversation is created (i.e., first message, no conversationId provided):

```typescript
// fire and forget — never await this, never fail the chat request because of it
if (agent.webhook_url) {
  fetch(agent.webhook_url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agentId: agent.id, conversationId }),
  }).catch(() => {}); // silently ignore errors
}
```

---

## API Key System

- One key per user. Generating a new one revokes the old one.
- Raw key is `crypto.randomUUID()` or similar random string.
- Store `SHA-256` hash in DB, never the raw key.
- Show raw key to user **exactly once** right after generation — after that it's gone.
- On programmatic chat, user sends `x-api-key: <raw_key>` header. chat-service forwards to auth-service for verification (auth-service hashes incoming key and compares with stored hash).

---

## Frontend Pages

Single Next.js app, TypeScript, with these routes:

```
/login               ← public
/signup              ← public
/dashboard           ← protected, lists all agents
/agent/[id]          ← protected, agent detail: analytics + conversations
/chat/[agentId]      ← public, the actual chat UI
```

JWT stored in `localStorage`. Attach to all dashboard API calls as `Authorization: Bearer <token>`. If missing or expired → redirect to `/login`.

The chat widget is just the `/chat/[agentId]` page itself. To embed it anywhere:

```html
<iframe
  src="https://yourapp.com/chat/AGENT_ID"
  width="400"
  height="600"></iframe>
```

That's the micro-frontend. No extra setup needed.

### Page-by-Page Expectations

**`/login` and `/signup`**  
Simple centered form. Email + password. Submit → call auth-service. Store token → redirect to dashboard.

**`/dashboard`**  
Shows all agents as cards. Each card: agent name, model badge, total conversations count, "Open" button, "Delete" button.  
Top right: "Create Agent" button → opens a modal or side panel.  
Also show the user's API key section: button to generate key, show it once in a copyable input, warn "copy it now, you won't see it again."

**Create Agent form includes:**

- Agent name (text input)
- System prompt (textarea, large)
- Temperature (slider 0.0 → 1.0, default 0.7)
- Model (dropdown from FREE_MODELS list)
- Webhook URL (optional text input)

**`/agent/[id]`**  
Two sections:

1. **Analytics bar** — Total Conversations | Total Messages | Last Activity (timestamp)
2. **Conversations list** — table/list with: timestamp, message count, first message preview. Click → expand or navigate to show full message thread.

**`/chat/[agentId]`**  
A chat bubble UI. Show agent name at top. Message thread in the middle. Input at the bottom. On send:

- POST `/chat` with `{ agentId, message, conversationId }` (conversationId stored in component state, starts null)
- Save returned `conversationId` in state for next message
- Append user message immediately (optimistic), then append AI reply when response comes back
- Show a typing/loading indicator while waiting

---

## UI/UX Requirements

- **Dark mode** by default. Background around `#0f0f0f` or similar deep dark. Cards with slight elevation.
- **Primary accent color** — pick one vibrant color and stick to it (purple, teal, or indigo work great).
- **Typography** — use Inter from Google Fonts. Clean hierarchy.
- **No raw HTML tables** — use cards, clean list items with good spacing.
- **Responsive** — dashboard should work on mobile. Cards go single column below 768px.
- **Loading states** — buttons show spinner while fetching. Chat shows typing dots.
- **Empty states** — don't show blank page if no agents. Show a friendly prompt to create one.
- **Toast notifications** — success/error feedback on create/delete/generate key operations.
- **Smooth transitions** — 150–200ms ease transitions on hover/interactive states.

---

## Docker Setup

Each service has its own `Dockerfile`. Root has `docker-compose.yml`.

### Service Dockerfile pattern (same for all 3):

```dockerfile
FROM node:20-alpine

WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN npm install -g pnpm && pnpm install --frozen-lockfile

COPY . .
RUN pnpm build

CMD ["pnpm", "start"]
```

### Frontend Dockerfile:

```dockerfile
FROM node:20-alpine

WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN npm install -g pnpm && pnpm install --frozen-lockfile

COPY . .
RUN pnpm build

CMD ["pnpm", "start"]
```

### docker-compose.yml:

```yaml
version: "3.8"

services:
  auth-service:
    build: ./services/auth-service
    ports:
      - "8081:8081"
    env_file: .env

  agent-service:
    build: ./services/agent-service
    ports:
      - "8082:8082"
    env_file: .env
    depends_on:
      - auth-service

  chat-service:
    build: ./services/chat-service
    ports:
      - "8083:8083"
    env_file: .env
    depends_on:
      - auth-service
      - agent-service

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    env_file: .env
    depends_on:
      - auth-service
      - agent-service
      - chat-service
```

---

## Environment Variables

Single `.env` at root (shared by docker-compose). Each service reads only what it needs.

```env
# Database (shared — all services hit same NeonDB)
DATABASE_URL=postgresql://...neon.tech/...

# Auth
JWT_SECRET=some-random-secret-string

# LLM
OPENROUTER_API_KEY=sk-or-...

# Service URLs (used for inter-service HTTP calls)
AUTH_SERVICE_URL=http://auth-service:8081
AGENT_SERVICE_URL=http://agent-service:8082
CHAT_SERVICE_URL=http://chat-service:8083

# Frontend
NEXT_PUBLIC_AUTH_URL=http://localhost:8081
NEXT_PUBLIC_AGENT_URL=http://localhost:8082
NEXT_PUBLIC_CHAT_URL=http://localhost:8083
```

`.env.example` at root with these keys but empty values.

---

## CORS

Every Hono service must enable CORS for the frontend origin:

```typescript
import { cors } from "hono/cors";
app.use("*", cors({ origin: "*" })); // fine for local dev / assignment
```

---

## Error Response Format

All error responses must follow this shape, always:

```json
{ "error": "Human readable message here" }
```

All success responses:

```json
{ "data": { ... } }
```

Or for lists:

```json
{ "data": [...] }
```

---

## README Requirements

The submitted README must include exactly these sections:

1. **Setup Instructions** — step by step from clone to running locally. Include Docker path AND manual `pnpm dev` path.
2. **Architecture Diagram** — ASCII or image showing the 3 services + frontend + NeonDB + OpenRouter relationships.
3. **API Documentation** — every endpoint listed with example request body and example response.
4. **AI Tools Usage:**
   - Tools used (e.g., Claude Sonnet 4.6 for planning, Antigravity Gemini 3.1 Pro for code)
   - Estimated time saved
   - One example helpful prompt
   - One challenge faced
5. **Tech Choices** — brief note explaining why Hono over Spring Boot, why NeonDB, why micro-service architecture.

---

## What Good Looks Like (Definition of Done)

- `docker-compose up` → everything starts, no errors
- Can sign up → log in → create an agent → visit `/chat/[agentId]` without logging in → chat with it → real AI response comes back
- Conversations appear in dashboard under that agent
- Analytics counts are correct
- API key can be generated, copied, and used via `x-api-key` header to hit `/chat`
- Webhook fires when a new conversation starts (verifiable with a requestbin URL)
- All pages look polished and work on mobile
- No console errors, no crashes, no broken states

---

## What Not to Build

Don't waste time on these:

- Session persistence across browser restarts for public chat (out of scope)
- Rate limiting on API keys
- Email verification
- Webhook retries or queues
- Real-time streaming (bonus — do it last only if time permits)
- Any form of user roles or teams
