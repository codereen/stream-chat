import asyncio
import json
from collections.abc import AsyncIterator

import httpx

from app.config import Settings


class UpstreamError(Exception):
    pass


async def stream_reply(message: str, settings: Settings) -> AsyncIterator[str]:
    """Yield response text from an OpenAI-compatible API or the local mock."""
    if settings.mock_mode:
        answer = f"Local demo reply: {message}"
        for piece in answer.split(" "):
            await asyncio.sleep(0.06)
            yield piece + " "
        return

    url = f"{settings.llm_base_url}/chat/completions"
    payload = {
        "model": settings.llm_model,
        "stream": True,
        "messages": [{"role": "user", "content": message}],
    }
    last_error: Exception | None = None
    for attempt in range(settings.retry_attempts + 1):
        emitted = False
        try:
            timeout = httpx.Timeout(connect=10, read=60, write=10, pool=10)
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST", url,
                    headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            return
                        try:
                            chunk = json.loads(data)
                            content = chunk["choices"][0]["delta"].get("content")
                        except (ValueError, KeyError, IndexError, TypeError):
                            continue
                        if content:
                            emitted = True
                            yield content
            return
        except (httpx.HTTPError, OSError) as exc:
            last_error = exc
            if emitted:
                break
            if attempt < settings.retry_attempts:
                await asyncio.sleep(0.25 * (2 ** attempt))
    raise UpstreamError("The language model is temporarily unavailable") from last_error
