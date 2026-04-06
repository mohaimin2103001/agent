# frontend

Next.js dashboard and chat UI.

## Responsibilities

- Signup/login UX
- Agent management dashboard
- Webhook test action per agent
- Embed HTML tag generator per agent
- Shared chat page for public links
- Admin monitoring pages

## Main Routes

- `/login`
- `/signup`
- `/dashboard`
- `/agent/[id]`
- `/chat/[agentId]`
- `/admin`

## Environment Variables

- `NEXT_PUBLIC_AUTH_URL` (required): auth-service base URL
- `NEXT_PUBLIC_AGENT_URL` (required): agent-service base URL
- `NEXT_PUBLIC_CHAT_URL` (required): chat-service base URL

## Local Run

```bash
cd frontend
npm install
npm run dev
```

## Docker Run

```bash
docker compose up --build frontend
```

## Embed Widget Asset

- Script path: `/embed-agent.js`
- Generated from dashboard HTML Tag action
- Add script tag inside external site body to show floating chat launcher

Example:

```html
<script src="http://localhost:3100/embed-agent.js" data-agent-id="YOUR_AGENT_ID" data-title="Chat with us"></script>
```
