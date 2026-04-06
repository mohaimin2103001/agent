from pydantic import BaseModel, Field


class ContextMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    agentId: str
    message: str = Field(min_length=1)
    conversationId: str | None = None
    contextMessages: list[ContextMessage] | None = None
    sessionId: str | None = None
