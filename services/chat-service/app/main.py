import os
import uuid
from datetime import datetime

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .llm import generate_reply
from .models import ChatAuditLog, Conversation, Message
from .schemas import ChatRequest

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8081")
AGENT_SERVICE_URL = os.getenv("AGENT_SERVICE_URL", "http://localhost:8082")

app = FastAPI(title="chat-service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


def ensure_chat_schema(db: Session):
    db.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS chatter_user_id UUID"))
    db.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS chatter_email TEXT"))
    db.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS visitor_label TEXT"))
    db.commit()


def error_response(status_code: int, message: str):
    return JSONResponse(status_code=status_code, content={"error": message})


def parse_uuid(raw_id: str, label: str = "UUID") -> uuid.UUID:
    try:
        return uuid.UUID(raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error": f"Invalid {label}"}) from exc


async def fetch_agent(agent_id: str) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(f"{AGENT_SERVICE_URL}/agents/public/{agent_id}")
        except httpx.HTTPError:
            raise HTTPException(status_code=503, detail={"error": "Agent service unavailable"})

    if response.status_code != 200:
        raise HTTPException(status_code=404, detail={"error": "Agent not found"})

    return response.json().get("data", {})


async def verify_api_key(x_api_key: str):
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(
                f"{AUTH_SERVICE_URL}/auth/verify-apikey",
                headers={"x-api-key": x_api_key},
            )
        except httpx.HTTPError:
            raise HTTPException(status_code=503, detail={"error": "Auth service unavailable"})

    if response.status_code != 200:
        raise HTTPException(status_code=401, detail={"error": "Invalid API key"})

    payload = response.json().get("data", {})
    return payload


async def verify_user_with_auth_service(token: str) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(
                f"{AUTH_SERVICE_URL}/auth/verify",
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError:
            raise HTTPException(status_code=503, detail={"error": "Auth service unavailable"})

    if response.status_code != 200:
        raise HTTPException(status_code=401, detail={"error": "Invalid or expired token"})

    payload = response.json().get("data", {})
    if "userId" not in payload:
        raise HTTPException(status_code=401, detail={"error": "Invalid auth payload"})

    return payload


async def verify_bearer_and_get_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"error": "Missing bearer token"})

    token = authorization.replace("Bearer ", "", 1).strip()

    await verify_user_with_auth_service(token)

    return token


async def require_logged_user(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"error": "Login required"})

    token = authorization.replace("Bearer ", "", 1).strip()
    return await verify_user_with_auth_service(token)


async def try_verify_bearer_user(authorization: str | None) -> dict | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.replace("Bearer ", "", 1).strip()
    try:
        return await verify_user_with_auth_service(token)
    except HTTPException:
        return None


async def require_admin(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"error": "Missing bearer token"})

    token = authorization.replace("Bearer ", "", 1).strip()
    user = await verify_user_with_auth_service(token)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail={"error": "Admin access required"})
    return user


async def check_agent_ownership(agent_id: str, token: str):
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(
                f"{AGENT_SERVICE_URL}/agents/{agent_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError:
            raise HTTPException(status_code=503, detail={"error": "Agent service unavailable"})

    if response.status_code != 200:
        raise HTTPException(status_code=404, detail={"error": "Agent not found or not owned by user"})


async def fire_webhook_if_new_conversation(webhook_url: str | None, agent_id: str, conversation_id: str):
    if not webhook_url:
        return

    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            response = await client.post(
                webhook_url,
                headers={"Content-Type": "application/json"},
                json={"event": "conversation.started", "agentId": agent_id, "conversationId": conversation_id},
            )
            print(
                "webhook delivery attempted:",
                {
                    "destination": webhook_url,
                    "statusCode": response.status_code,
                    "agentId": agent_id,
                    "conversationId": conversation_id,
                },
            )
        except Exception as exc:
            # Keep chat responsive even if webhook delivery fails.
            print(f"webhook delivery failed: {exc}")


@app.post("/chat")
async def chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    ensure_chat_schema(db)
    agent = await fetch_agent(payload.agentId)

    bearer_user = await try_verify_bearer_user(authorization)
    api_user = None
    if x_api_key:
        api_user = await verify_api_key(x_api_key)

    persist_history = bearer_user is not None or api_user is not None

    actor_user_id = None
    actor_email = None
    if bearer_user:
        actor_user_id = parse_uuid(bearer_user["userId"], "userId")
        actor_email = bearer_user.get("email")
    elif api_user:
        actor_user_id = parse_uuid(api_user["userId"], "userId")
        actor_email = "programmatic-api-key"

    visitor_ip = request.client.host if request and request.client else "unknown"
    visitor_label = f"ip:{visitor_ip}"

    conversation = None
    should_trigger_webhook = False
    thread_key: str | None = None

    if persist_history:
        if payload.conversationId:
            conversation = (
                db.query(Conversation)
                .filter(
                    Conversation.id == parse_uuid(payload.conversationId, "conversationId"),
                    Conversation.agent_id == parse_uuid(payload.agentId, "agentId"),
                )
                .first()
            )
            if not conversation:
                raise HTTPException(status_code=404, detail={"error": "Conversation not found"})
            thread_key = str(conversation.id)
        else:
            conversation = Conversation(
                agent_id=parse_uuid(payload.agentId, "agentId"),
                chatter_user_id=actor_user_id,
                chatter_email=actor_email,
                visitor_label=visitor_label,
            )
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
            should_trigger_webhook = True
            thread_key = str(conversation.id)

        if conversation.chatter_user_id and actor_user_id and conversation.chatter_user_id != actor_user_id:
            raise HTTPException(status_code=403, detail={"error": "Conversation belongs to a different user"})

    llm_messages = [{"role": "system", "content": agent.get("system_prompt", "You are helpful")}]
    if not thread_key:
        if payload.conversationId and payload.conversationId.strip():
            thread_key = payload.conversationId.strip()
        elif payload.sessionId and payload.sessionId.strip():
            thread_key = f"anon:{payload.sessionId.strip()}"
        else:
            thread_key = f"anon:{uuid.uuid4()}"

        if not payload.conversationId:
            should_trigger_webhook = True

    if should_trigger_webhook and thread_key:
        background_tasks.add_task(
            fire_webhook_if_new_conversation,
            agent.get("webhook_url"),
            payload.agentId,
            thread_key,
        )

    if persist_history and conversation:
        user_message = Message(conversation_id=conversation.id, role="user", content=payload.message)
        db.add(user_message)
        db.commit()

        history = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(10)
            .all()
        )
        history = list(reversed(history))
        llm_messages += [{"role": message.role, "content": message.content} for message in history]
    else:
        context_messages = payload.contextMessages or []
        llm_messages += [
            {"role": message.role, "content": message.content}
            for message in context_messages[-10:]
            if message.role in ["user", "assistant"] and message.content.strip()
        ]
        llm_messages.append({"role": "user", "content": payload.message})

    audit_user = ChatAuditLog(
        agent_id=parse_uuid(payload.agentId, "agentId"),
        thread_key=thread_key,
        chatter_user_id=actor_user_id,
        chatter_email=actor_email,
        visitor_label=visitor_label,
        role="user",
        content=payload.message,
    )
    db.add(audit_user)
    db.commit()

    reply = await generate_reply(
        messages=llm_messages,
        model=agent.get("model", "openai/gpt-oss-120b"),
        temperature=float(agent.get("temperature", 0.7)),
    )

    if persist_history and conversation:
        assistant_message = Message(conversation_id=conversation.id, role="assistant", content=reply)
        db.add(assistant_message)
        db.commit()

    audit_assistant = ChatAuditLog(
        agent_id=parse_uuid(payload.agentId, "agentId"),
        thread_key=thread_key,
        chatter_user_id=actor_user_id,
        chatter_email=actor_email,
        visitor_label=visitor_label,
        role="assistant",
        content=reply,
    )
    db.add(audit_assistant)
    db.commit()

    return {"data": {"reply": reply, "conversationId": str(conversation.id) if conversation else thread_key}}


@app.get("/conversations/{agent_id}")
async def list_conversations(agent_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_chat_schema(db)
    token = await verify_bearer_and_get_token(authorization)
    await check_agent_ownership(agent_id, token)

    records = db.query(Conversation).filter(Conversation.agent_id == parse_uuid(agent_id, "agentId")).order_by(Conversation.started_at.desc()).all()

    data = []
    for conversation in records:
        message_count = db.query(func.count(Message.id)).filter(Message.conversation_id == conversation.id).scalar() or 0
        first_user_message = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id, Message.role == "user")
            .order_by(Message.created_at.asc())
            .first()
        )
        data.append(
            {
                "id": str(conversation.id),
                "startedAt": conversation.started_at.isoformat() if isinstance(conversation.started_at, datetime) else None,
                "messageCount": int(message_count),
                "firstMessage": first_user_message.content if first_user_message else "",
                "chatterUserId": str(conversation.chatter_user_id) if conversation.chatter_user_id else None,
                "chatterEmail": conversation.chatter_email,
                "visitor": conversation.visitor_label,
            }
        )

    return {"data": data}


@app.get("/conversations/{conversation_id}/messages")
async def get_messages(conversation_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_chat_schema(db)
    token = await verify_bearer_and_get_token(authorization)

    conversation = db.query(Conversation).filter(Conversation.id == parse_uuid(conversation_id, "conversationId")).first()
    if not conversation:
        raise HTTPException(status_code=404, detail={"error": "Conversation not found"})

    await check_agent_ownership(str(conversation.agent_id), token)

    records = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
        .all()
    )

    return {
        "data": {
            "messages": [
                {
                    "role": message.role,
                    "content": message.content,
                    "createdAt": message.created_at.isoformat() if isinstance(message.created_at, datetime) else None,
                }
                for message in records
            ]
        }
    }


@app.get("/conversations/public/{agent_id}/mine")
async def list_my_conversations_for_agent(agent_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_chat_schema(db)
    user = await require_logged_user(authorization)
    user_id = parse_uuid(user["userId"], "userId")

    records = (
        db.query(Conversation)
        .filter(
            Conversation.agent_id == parse_uuid(agent_id, "agentId"),
            Conversation.chatter_user_id == user_id,
        )
        .order_by(Conversation.started_at.desc())
        .all()
    )

    data = []
    for conversation in records:
        message_count = db.query(func.count(Message.id)).filter(Message.conversation_id == conversation.id).scalar() or 0
        first_user_message = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id, Message.role == "user")
            .order_by(Message.created_at.asc())
            .first()
        )
        data.append(
            {
                "id": str(conversation.id),
                "startedAt": conversation.started_at.isoformat() if isinstance(conversation.started_at, datetime) else None,
                "messageCount": int(message_count),
                "firstMessage": first_user_message.content if first_user_message else "",
            }
        )

    return {"data": data}


@app.get("/conversations/public/{conversation_id}/messages")
async def get_my_conversation_messages(conversation_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_chat_schema(db)
    user = await require_logged_user(authorization)
    user_id = parse_uuid(user["userId"], "userId")

    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == parse_uuid(conversation_id, "conversationId"),
            Conversation.chatter_user_id == user_id,
        )
        .first()
    )
    if not conversation:
        raise HTTPException(status_code=404, detail={"error": "Conversation not found"})

    records = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
        .all()
    )

    return {
        "data": {
            "messages": [
                {
                    "role": message.role,
                    "content": message.content,
                    "createdAt": message.created_at.isoformat() if isinstance(message.created_at, datetime) else None,
                }
                for message in records
            ]
        }
    }


@app.get("/internal/analytics/{agent_id}")
def internal_analytics(agent_id: str, db: Session = Depends(get_db)):
    ensure_chat_schema(db)
    agent_uuid = parse_uuid(agent_id, "agentId")
    conversations = db.query(Conversation).filter(Conversation.agent_id == agent_uuid).all()

    conversation_ids = [conversation.id for conversation in conversations]

    total_messages = 0
    last_message = None
    if conversation_ids:
        total_messages = (
            db.query(func.count(Message.id))
            .filter(Message.conversation_id.in_(conversation_ids))
            .scalar()
            or 0
        )
        last_message = (
            db.query(Message)
            .filter(Message.conversation_id.in_(conversation_ids))
            .order_by(Message.created_at.desc())
            .first()
        )

    return {
        "data": {
            "totalConversations": len(conversations),
            "totalMessages": int(total_messages),
            "lastActivity": last_message.created_at.isoformat() if last_message else None,
        }
    }


@app.get("/admin/activity")
async def admin_activity(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_chat_schema(db)
    await require_admin(authorization)

    logs = db.query(ChatAuditLog).order_by(ChatAuditLog.created_at.desc()).limit(600).all()
    grouped: dict[str, list[ChatAuditLog]] = {}
    for log in logs:
        grouped.setdefault(log.thread_key, []).append(log)

    payload = []
    for thread_key, group in grouped.items():
        ordered = list(reversed(group))
        first = ordered[0]
        payload.append(
            {
                "conversationId": thread_key,
                "agentId": str(first.agent_id),
                "startedAt": first.created_at.isoformat() if first.created_at else None,
                "chatterUserId": str(first.chatter_user_id) if first.chatter_user_id else None,
                "chatterEmail": first.chatter_email,
                "visitor": first.visitor_label,
                "messageCount": len(ordered),
                "messages": [
                    {
                        "role": message.role,
                        "content": message.content,
                        "createdAt": message.created_at.isoformat() if message.created_at else None,
                    }
                    for message in ordered
                ],
            }
        )

    payload.sort(key=lambda item: item["startedAt"] or "", reverse=True)
    payload = payload[:100]

    return {"data": payload}


@app.get("/health/providers")
async def provider_health():
    openrouter_status = {"status": "down", "detail": "unknown"}
    gemini_status = {"status": "down", "detail": "unknown"}

    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    gemini_key = os.getenv("GEMINI_API_KEY", "")

    if not openrouter_key:
        openrouter_status = {"status": "down", "detail": "missing key"}
    else:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.get(
                    "https://openrouter.ai/api/v1/models",
                    headers={"Authorization": f"Bearer {openrouter_key}"},
                )
            if response.status_code == 200:
                openrouter_status = {"status": "up", "detail": "reachable"}
            elif response.status_code == 429:
                openrouter_status = {"status": "rate_limited", "detail": "too many requests"}
            else:
                openrouter_status = {"status": "down", "detail": f"http {response.status_code}"}
        except Exception:
            openrouter_status = {"status": "down", "detail": "request failed"}

    if not gemini_key:
        gemini_status = {"status": "down", "detail": "missing key"}
    else:
        try:
            payload = {
                "contents": [{"parts": [{"text": "ping"}]}],
                "generationConfig": {"temperature": 0.0},
            }
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                    json=payload,
                )
            if response.status_code == 200:
                gemini_status = {"status": "up", "detail": "reachable"}
            elif response.status_code == 429:
                gemini_status = {"status": "rate_limited", "detail": "too many requests"}
            else:
                gemini_status = {"status": "down", "detail": f"http {response.status_code}"}
        except Exception:
            gemini_status = {"status": "down", "detail": "request failed"}

    return {"data": {"openrouter": openrouter_status, "gemini": gemini_status}}


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return error_response(exc.status_code, exc.detail["error"])
    return error_response(exc.status_code, "Request failed")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_, __):
    return error_response(400, "Invalid request payload")
