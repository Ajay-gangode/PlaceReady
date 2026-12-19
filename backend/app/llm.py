"""The only file that talks to Groq. One function: chat_json()."""
import asyncio
import json

import httpx

from .config import GROQ_API_KEY, GROQ_MODEL

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMError(Exception):
    """Raised when Groq cannot give a usable answer."""


async def chat_json(system: str, user: str, temperature: float = 0.8, max_tokens: int = 1200) -> dict:
    """Sends a prompt to Groq and returns the JSON object the model answered with."""
    if not GROQ_API_KEY:
        raise LLMError("GROQ_API_KEY is not set in backend/.env")
    payload = {
        "model": GROQ_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},   # ask Groq for valid JSON
    }
    if "gpt-oss" in GROQ_MODEL:
        payload["reasoning_effort"] = "low"           # these models "think" first; keep it short
        payload["max_tokens"] = max_tokens + 1200     # thinking counts towards max_tokens
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}

    problem = "unknown error"
    async with httpx.AsyncClient(timeout=60) as client:
        for attempt in range(3):
            try:
                r = await client.post(GROQ_URL, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                problem = f"network error: {exc.__class__.__name__}"
                await asyncio.sleep(1 + attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:      # busy: wait and try again
                problem = f"Groq is busy ({r.status_code})"
                await asyncio.sleep(2 * (attempt + 1))
                continue
            if r.status_code in (400, 404) and "model" in r.text and "json_validate_failed" not in r.text:
                raise LLMError(f"Groq model '{GROQ_MODEL}' is not available. Pick a current model from "
                               "console.groq.com/docs/models and set GROQ_MODEL in backend/.env")
            if r.status_code != 200:
                if "json_validate_failed" in r.text:
                    problem = "model returned invalid JSON"
                    continue
                raise LLMError(f"Groq error {r.status_code}: {r.text[:200]}")
            try:
                data = json.loads(r.json()["choices"][0]["message"]["content"])
            except (KeyError, IndexError, ValueError, TypeError):
                problem = "model returned invalid JSON"
                continue
            if isinstance(data, dict):
                return data
            problem = "model returned JSON that is not an object"
    raise LLMError(f"Groq request failed: {problem}")
