import os
from typing import Any

import httpx

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"


async def call_openrouter(messages: list[dict[str, str]], model: str, temperature: float) -> str:
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is missing")

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:3000",
        "X-Title": "AI Agent Platform",
    }
    # OpenRouter's current model ids for these models do not use the legacy ':free' suffix.
    normalized_model = model.replace(":free", "")

    payload: dict[str, Any] = {
        "model": normalized_model,
        "messages": messages,
        "temperature": temperature,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(OPENROUTER_URL, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        if isinstance(content, str) and content.strip():
            return content.strip()
        return "No response"


async def call_gemini(messages: list[dict[str, str]], temperature: float) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing")

    prompt_lines = []
    for message in messages:
        prompt_lines.append(f"{message['role'].upper()}: {message['content']}")

    payload = {
        "contents": [{"parts": [{"text": "\n".join(prompt_lines)}]}],
        "generationConfig": {"temperature": temperature},
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{GEMINI_URL}?key={GEMINI_API_KEY}", json=payload)
        response.raise_for_status()
        data = response.json()

        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts and "text" in parts[0] and parts[0]["text"].strip():
                return parts[0]["text"].strip()
        return "No response"


async def generate_reply(messages: list[dict[str, str]], model: str, temperature: float) -> str:
    openrouter_models = {
        "openai/gpt-oss-120b",
        "openai/gpt-oss-120b:free",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-20b:free",
    }

    try:
        if model in openrouter_models:
            return await call_openrouter(messages, model, temperature)
        if model == "google/gemini-2.0-flash":
            return await call_gemini(messages, temperature)
        return await call_openrouter(messages, "openai/gpt-oss-120b", temperature)
    except Exception:
        try:
            if model != "google/gemini-2.0-flash":
                return await call_gemini(messages, temperature)
            return await call_openrouter(messages, "openai/gpt-oss-120b", temperature)
        except Exception:
            return "I'm temporarily unavailable. Please try again in a moment."
