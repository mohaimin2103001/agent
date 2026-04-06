import hashlib
import os
import uuid
from datetime import datetime

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import Agent, ApiKey
from .schemas import AgentCreateRequest

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8081")
CHAT_SERVICE_URL = os.getenv("CHAT_SERVICE_URL", "http://localhost:8083")

app = FastAPI(title="agent-service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


def error_response(status_code: int, message: str):
    return JSONResponse(status_code=status_code, content={"error": message})


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def parse_uuid(raw_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error": "Invalid UUID"}) from exc


def get_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"error": "Missing bearer token"})
    return authorization.replace("Bearer ", "", 1).strip()


def verify_user_with_auth_service(token: str) -> dict:
    try:
        response = httpx.get(
            f"{AUTH_SERVICE_URL}/auth/verify",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10.0,
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail={"error": "Auth service unavailable"})

    if response.status_code != 200:
        raise HTTPException(status_code=401, detail={"error": "Invalid or expired token"})

    payload = response.json().get("data", {})
    if "userId" not in payload:
        raise HTTPException(status_code=401, detail={"error": "Invalid auth payload"})
    return payload


def require_admin(user_payload: dict):
    if user_payload.get("role") != "admin":
        raise HTTPException(status_code=403, detail={"error": "Admin access required"})


@app.post("/agents", status_code=201)
def create_agent(payload: AgentCreateRequest, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)

    agent = Agent(
        user_id=parse_uuid(user["userId"]),
        name=payload.name,
        system_prompt=payload.system_prompt,
        temperature=payload.temperature,
        model=payload.model,
        webhook_url=payload.webhook_url,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)

    return {
        "data": {
            "agent": {
                "id": str(agent.id),
                "user_id": str(agent.user_id),
                "name": agent.name,
                "system_prompt": agent.system_prompt,
                "temperature": float(agent.temperature),
                "model": agent.model,
                "webhook_url": agent.webhook_url,
                "created_at": agent.created_at.isoformat() if isinstance(agent.created_at, datetime) else None,
            }
        }
    }


@app.get("/agents")
def list_agents(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    agents = db.query(Agent).filter(Agent.user_id == user_id).order_by(Agent.created_at.desc()).all()

    return {
        "data": {
            "agents": [
                {
                    "id": str(agent.id),
                    "name": agent.name,
                    "system_prompt": agent.system_prompt,
                    "temperature": float(agent.temperature),
                    "model": agent.model,
                    "webhook_url": agent.webhook_url,
                    "created_at": agent.created_at.isoformat() if isinstance(agent.created_at, datetime) else None,
                }
                for agent in agents
            ]
        }
    }


@app.delete("/agents/{agent_id}", status_code=204)
def delete_agent(agent_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    agent = db.query(Agent).filter(Agent.id == parse_uuid(agent_id), Agent.user_id == user_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "Agent not found"})

    db.delete(agent)
    db.commit()


@app.get("/agents/{agent_id}")
def get_agent(agent_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    agent = db.query(Agent).filter(Agent.id == parse_uuid(agent_id), Agent.user_id == user_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "Agent not found"})

    return {
        "data": {
            "agent": {
                "id": str(agent.id),
                "user_id": str(agent.user_id),
                "name": agent.name,
                "system_prompt": agent.system_prompt,
                "temperature": float(agent.temperature),
                "model": agent.model,
                "webhook_url": agent.webhook_url,
                "created_at": agent.created_at.isoformat() if isinstance(agent.created_at, datetime) else None,
            }
        }
    }


@app.get("/agents/public/{agent_id}")
def get_agent_public(agent_id: str, db: Session = Depends(get_db)):
    agent = db.query(Agent).filter(Agent.id == parse_uuid(agent_id)).first()
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "Agent not found"})

    return {
        "data": {
            "id": str(agent.id),
            "name": agent.name,
            "system_prompt": agent.system_prompt,
            "temperature": float(agent.temperature),
            "model": agent.model,
            "webhook_url": agent.webhook_url,
        }
    }


@app.get("/agents/{agent_id}/analytics")
def get_agent_analytics(agent_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    agent = db.query(Agent).filter(Agent.id == parse_uuid(agent_id), Agent.user_id == user_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "Agent not found"})

    try:
        response = httpx.get(f"{CHAT_SERVICE_URL}/internal/analytics/{agent_id}", timeout=10.0)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail={"error": "Chat service unavailable"})

    if response.status_code != 200:
        raise HTTPException(status_code=503, detail={"error": "Unable to fetch analytics"})

    return {"data": response.json().get("data", {})}


@app.post("/agents/{agent_id}/webhook-test")
def test_agent_webhook(agent_id: str, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    agent = db.query(Agent).filter(Agent.id == parse_uuid(agent_id)).first()
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "Agent not found"})

    if agent.user_id != user_id and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail={"error": "Not allowed to test this webhook"})

    if not agent.webhook_url:
        raise HTTPException(status_code=400, detail={"error": "Webhook URL is empty"})

    payload = {
        "event": "webhook.test",
        "agentId": str(agent.id),
        "agentName": agent.name,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "sampleConversationId": f"test-{uuid.uuid4()}",
    }

    try:
        response = httpx.post(
            agent.webhook_url,
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=10.0,
        )
    except httpx.TimeoutException:
        return {
            "data": {
                "success": False,
                "statusCode": None,
                "message": "Webhook test timed out",
                "destination": agent.webhook_url,
                "payload": payload,
            }
        }
    except httpx.HTTPError as exc:
        return {
            "data": {
                "success": False,
                "statusCode": None,
                "message": f"Webhook request failed: {str(exc)}",
                "destination": agent.webhook_url,
                "payload": payload,
            }
        }

    return {
        "data": {
            "success": 200 <= response.status_code < 300,
            "statusCode": response.status_code,
            "message": "Webhook delivered" if 200 <= response.status_code < 300 else "Webhook endpoint returned non-2xx",
            "destination": agent.webhook_url,
            "payload": payload,
        }
    }


@app.get("/admin/agents")
def admin_list_agents(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    require_admin(user)

    agents = db.query(Agent).order_by(Agent.created_at.desc()).all()
    out = []
    for agent in agents:
        analytics = {"totalConversations": 0, "totalMessages": 0, "lastActivity": None}
        try:
            response = httpx.get(f"{CHAT_SERVICE_URL}/internal/analytics/{agent.id}", timeout=6.0)
            if response.status_code == 200:
                analytics = response.json().get("data", analytics)
        except httpx.HTTPError:
            pass

        out.append(
            {
                "id": str(agent.id),
                "name": agent.name,
                "ownerUserId": str(agent.user_id),
                "model": agent.model,
                "createdAt": agent.created_at.isoformat() if isinstance(agent.created_at, datetime) else None,
                "analytics": analytics,
            }
        )

    return {"data": out}


@app.post("/apikeys")
def create_or_rotate_api_key(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    raw_key = str(uuid.uuid4())
    key_hash = hash_api_key(raw_key)

    existing = db.query(ApiKey).filter(ApiKey.user_id == user_id).first()
    if existing:
        db.delete(existing)
        db.commit()

    new_key = ApiKey(user_id=user_id, key_hash=key_hash)
    db.add(new_key)
    db.commit()

    return {"data": {"key": raw_key}}


@app.get("/apikeys")
def get_api_key_status(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = get_bearer(authorization)
    user = verify_user_with_auth_service(token)
    user_id = parse_uuid(user["userId"])

    key = db.query(ApiKey).filter(ApiKey.user_id == user_id).first()
    return {
        "data": {
            "hasKey": key is not None,
            "createdAt": key.created_at.isoformat() if key and isinstance(key.created_at, datetime) else None,
        }
    }


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return error_response(exc.status_code, exc.detail["error"])
    return error_response(exc.status_code, "Request failed")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_, __):
    return error_response(400, "Invalid request payload")
