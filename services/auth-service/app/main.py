import uuid
import os

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import ApiKey, User
from .schemas import LoginRequest, SignupRequest
from .security import create_access_token, hash_api_key, hash_password, verify_password, verify_token

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@example.com").lower()

app = FastAPI(title="auth-service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


def ensure_auth_schema(db: Session):
    db.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user'"))
    db.commit()


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Missing bearer token"})
    return authorization.replace("Bearer ", "", 1).strip()


def parse_uuid(raw_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Invalid token payload"}) from exc


@app.post("/auth/signup")
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    ensure_auth_schema(db)

    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": "Email already exists"})

    role = "admin" if payload.email.lower() == ADMIN_EMAIL else "user"
    user = User(email=payload.email, password=hash_password(payload.password), role=role)
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(str(user.id))
    return {"data": {"token": token}}


@app.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ensure_auth_schema(db)

    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Invalid credentials"})

    if user.email.lower() == ADMIN_EMAIL and user.role != "admin":
        user.role = "admin"
        db.commit()
        db.refresh(user)

    token = create_access_token(str(user.id))
    return {"data": {"token": token}}


@app.get("/auth/verify")
def verify_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_auth_schema(db)

    token = extract_bearer_token(authorization)
    try:
        claims = verify_token(token)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Invalid or expired token"})

    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Invalid token payload"})

    user = db.query(User).filter(User.id == parse_uuid(user_id)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "User not found"})

    return {"data": {"userId": str(user.id), "email": user.email, "role": user.role}}


@app.get("/auth/verify-apikey")
def verify_apikey(x_api_key: str | None = Header(default=None, alias="x-api-key"), db: Session = Depends(get_db)):
    if not x_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Missing API key"})

    hashed = hash_api_key(x_api_key)
    api_key = db.query(ApiKey).filter(ApiKey.key_hash == hashed).first()
    if not api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Invalid API key"})

    return {"data": {"userId": str(api_key.user_id)}}


@app.get("/auth/users")
def list_users(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    ensure_auth_schema(db)
    token = extract_bearer_token(authorization)

    try:
        claims = verify_token(token)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "Invalid or expired token"})

    actor = db.query(User).filter(User.id == parse_uuid(claims.get("sub", ""))).first()
    if not actor or actor.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"error": "Admin access required"})

    users = db.query(User).order_by(User.created_at.desc()).all()
    return {
        "data": [
            {
                "id": str(user.id),
                "email": user.email,
                "role": user.role,
                "createdAt": user.created_at.isoformat() if user.created_at else None,
            }
            for user in users
        ]
    }


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return fastapi_json_response(exc.status_code, exc.detail)
    return fastapi_json_response(exc.status_code, {"error": "Request failed"})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_, __):
    return fastapi_json_response(400, {"error": "Invalid request payload"})


def fastapi_json_response(status_code: int, content: dict):
    return JSONResponse(status_code=status_code, content=content)
