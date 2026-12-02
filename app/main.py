import asyncio
import hmac
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.limiter import RateLimiter
from app.llm import UpstreamError, stream_reply
from app.schemas import ChatRequest


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           "level": record.levelname.lower(), "logger": record.name,
                           **getattr(record, "fields", {})}, separators=(",", ":"))


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
logger = logging.getLogger("chat")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.limiter = RateLimiter(settings.rate_limit_requests, settings.rate_limit_window_seconds)
    yield


app = FastAPI(title="Streaming Chat Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


def authenticated_key(request: Request) -> str:
    settings: Settings = request.app.state.settings
    supplied = request.headers.get("X-API-Key", "")
    if not supplied or not hmac.compare_digest(supplied, settings.chat_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return supplied


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat")
async def chat(payload: ChatRequest, request: Request, api_key: str = Depends(authenticated_key)):
    allowed, retry_after = request.app.state.limiter.allow(api_key)
    if not allowed:
        raise HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(retry_after)})

    request_id = str(uuid.uuid4())
    started = time.perf_counter()
    first_token_ms: float | None = None
    outcome = "complete"

    async def events() -> AsyncIterator[str]:
        nonlocal first_token_ms, outcome
        try:
            async for token in stream_reply(payload.message, request.app.state.settings):
                if await request.is_disconnected():
                    outcome = "cancelled"
                    break
                if first_token_ms is None:
                    first_token_ms = round((time.perf_counter() - started) * 1000, 2)
                yield f"event: token\ndata: {json.dumps({'text': token})}\n\n"
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except UpstreamError as exc:
            outcome = "error"
            yield f"event: error\ndata: {json.dumps({'message': str(exc), 'retryable': True})}\n\n"
        finally:
            logger.info("request_finished", extra={"fields": {
                "request_id": request_id, "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "time_to_first_token_ms": first_token_ms, "outcome": outcome,
            }})
        if outcome == "complete":
            yield f"event: done\ndata: {json.dumps({'request_id': request_id})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Request-ID": request_id,
    })


frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
