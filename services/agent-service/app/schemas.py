from pydantic import BaseModel, Field


class AgentCreateRequest(BaseModel):
    name: str = Field(min_length=1)
    system_prompt: str = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0.0, le=1.0)
    model: str = Field(default="openai/gpt-oss-120b")
    webhook_url: str | None = None
