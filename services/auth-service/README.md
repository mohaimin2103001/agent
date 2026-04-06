# auth-service

Authentication and user management service built with FastAPI.

## Responsibilities

- User signup and login
- JWT token verification
- API key verification support for chat writes
- Admin user listing
- Role assignment (`user` / `admin`)

## Main Endpoints

- `POST /auth/signup`
- `POST /auth/login`
- `GET /auth/verify`
- `GET /auth/verify-apikey`
- `GET /auth/users` (admin)

## Environment Variables

- `DATABASE_URL` (required): shared Postgres connection string
- `JWT_SECRET` (required): JWT signing secret
- `ADMIN_EMAIL` (optional): default `admin@example.com`; matching account is treated as admin

## Local Run

```bash
cd services/auth-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8081
```

## Docker Run

```bash
docker compose up --build auth-service
```

## Data Notes

- Users are stored in the shared DB with role metadata.
- Login auto-promotes the configured `ADMIN_EMAIL` account to admin if needed.

## Error Model

All errors return:

```json
{ "error": "message" }
```
