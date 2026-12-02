# Streamline Chat

A compact streaming chat playground built to show the full path from a browser prompt to an incrementally rendered response. The project uses FastAPI, Server-Sent Events, and a React + TypeScript interface.

> **Default mode is a demo mock, not an AI model.** It replies with `Local demo reply: <your message>` one word at a time. This is free and demonstrates the chat UI, streaming, and cancellation flow. To get answers from an AI model, configure an OpenAI-compatible API key; API usage may cost money.

## Architecture

```mermaid
flowchart LR
  U[React chat UI] -->|POST /chat · X-API-Key| A[FastAPI]
  A --> V[Pydantic validation]
  V --> R[Per-key sliding-window limiter]
  R -->|SSE token / done / error| U
  R --> L{LLM_API_KEY configured?}
  L -->|No| M[Local mock model]
  L -->|Yes| X[OpenAI-compatible API]
  X -->|streamed chunks| R
  A --> J[Structured JSON logs]
```

Each request is validated before generation. Authentication and a process-local per-key sliding-window limit protect the endpoint. Model output is streamed as `token` events, followed by `done`; upstream failures are sent as an `error` event. Closing the browser request cancels generation. Logs include request ID, outcome, total latency, and time to first token, but never include the prompt or API key.

## Run locally

Requirements: Python 3.11+ and Node.js 20+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env  # Optional: export values from this file in your shell
uvicorn app.main:app --reload
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL (normally `http://localhost:5173`). The defaults use `dev-chat-key` and the local echo mock. No LLM account, API key, or credits are needed for mock mode. To get model-generated replies, export `LLM_API_KEY`, and optionally set `LLM_BASE_URL` and `LLM_MODEL` before starting FastAPI. The browser uses `VITE_CHAT_API_KEY` and `VITE_API_URL` at build time; for local development the default key and API URL match the sample configuration. **A browser-bundled API key is suitable only for this local portfolio demo.** A deployed app should put user authentication and secret storage behind a trusted backend or gateway.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `CHAT_API_KEY` | `dev-chat-key` | Expected `X-API-Key` header |
| `RATE_LIMIT_REQUESTS` | `10` | Allowed requests per key in the window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding rate-limit window |
| `LLM_API_KEY` | empty | Empty selects local mock mode |
| `LLM_BASE_URL` | OpenAI API URL | OpenAI-compatible API base URL |
| `LLM_MODEL` | `gpt-4o-mini` | Upstream model name |
| `LLM_RETRY_ATTEMPTS` | `2` | Retries on upstream connection/HTTP errors before output |
| `VITE_API_URL` | `http://localhost:8000` | Backend URL embedded in frontend build |
| `VITE_CHAT_API_KEY` | `dev-chat-key` | Demo key embedded in frontend build |

The limiter is in memory and applies per process. For multiple workers or replicas, replace it with a shared store such as Redis. This sample accepts one configured API key.

## API

`POST /chat` requires `Content-Type: application/json` and `X-API-Key`.

```json
{"message":"What makes SSE useful?","conversation_id":"optional","tone":"helpful"}
```

`message` must contain 1–4000 characters. `tone` may be `helpful`, `concise`, or `creative`. Responses use `text/event-stream`; events contain JSON data, for example `event: token` with `{"text":"Hello "}`. Authentication failures return `401`, invalid input returns `422`, and rate-limit failures return `429` with `Retry-After`. An upstream failure after streaming begins is represented as an SSE `error` event because the HTTP response has already started.

## Latency

These are instrumentation definitions and example local-demo targets, not benchmark results. Actual values depend on the model, network, and machine. Every completed or cancelled request logs measurements in milliseconds.

| Metric | What it measures | Example local-demo target |
| --- | --- | --- |
| Time to first token (TTFT) | Request start to first emitted model text | Under 1,000 ms in mock mode |
| Total latency | Request start to completion, error, or cancellation | Proportional to response length; mock emits a word about every 60 ms |
| Upstream retry delay | Backoff before a retry after a connection/HTTP error | 250 ms, then 500 ms (plus network time) |

## Tests and container

```bash
pytest
```

Tests cover API-key authentication, validation, streaming in mock mode, and rate limiting. Build and run the combined frontend/backend image with:

```bash
docker build -t streamline-chat .
docker run --rm -p 8000:8000 -e CHAT_API_KEY=dev-chat-key streamline-chat
```

Then open `http://localhost:8000`. This Docker command also runs in free mock mode. To use a real model, pass `-e LLM_API_KEY=...` to `docker run` (and configure billing with your model provider if required). The GitHub Actions workflow runs the pytest suite and builds the frontend on pushes and pull requests.

## Deploy a live demo

The included `render.yaml` configures a free Render web service using the Dockerfile. Push the project to GitHub, sign in to [Render](https://render.com), choose **New → Blueprint**, connect the repository, and apply the `streamline-chat-demo` service. Render will build and deploy the app, then provide its public `onrender.com` URL. The demo stays in local mock mode, so it does not need an LLM key or incur model API charges. Free Render services sleep after 15 minutes without traffic and may take about a minute to wake.

## Project map

- `app/main.py` — FastAPI routes, authentication, SSE lifecycle, request logs, and production static UI mount.
- `app/llm.py` — mock generator and retrying OpenAI-compatible SSE client.
- `app/limiter.py` — in-memory per-key sliding-window limiter.
- `app/schemas.py` and `app/config.py` — request validation and environment settings.
- `frontend/src/App.tsx` — chat state, streaming parser, cancellation, and retry UI.
- `tests/test_api.py` — API behavior tests.
