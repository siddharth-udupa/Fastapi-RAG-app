# RAG App contributor instructions

## Development

Run the backend commands from the repository root. Create `.env` from the example if it does not already exist, then set `DATABASE_URL` for a development PostgreSQL database with pgvector and set `GEMINI_API_KEY` locally.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
test -f .env || cp .env.example .env
```

```bash
alembic upgrade head
uvicorn main:app --reload
```

In a second terminal, run `npm install` and `npm run dev` from `frontend/`. Vite serves the UI at `http://localhost:5173` and proxies `/api` to FastAPI on port 8000. The API exposes `/health` and interactive docs at `/docs`.

Run `npm run typecheck` from `frontend/` for a TypeScript check. `npm run build` also type-checks and produces `frontend/dist/`, which FastAPI can serve on the same origin as the API. `requirements.in` lists direct Python dependencies and `requirements.txt` is the pinned lock.

## Architecture

- `main.py` wires FastAPI, CORS, the health check, and the frontend mount. `app/api/` defines the HTTP routes and SSE protocol, and `app/schemas/` defines the request and response shapes.
- Ingestion runs through `app/services/ingestion.py`, format-specific parsing, recursive chunking, and batched embeddings. PostgreSQL stores documents, vectors, and per-chunk JSONB metadata. Preserve source and page, slide, or sheet information through chunking, retrieval, prompts, and citations.
- Query orchestration lives in `app/services/rag.py`. Add retrieval stages in `RagPipeline.prepare()` or swap retrievers via the `Retriever` protocol and `get_pipeline()` in `app/api/dependencies.py`. Change prompt text in `app/services/prompts.py`.
- Keep Gemini SDK imports and provider retry, timeout, and fallback logic under `app/llm/`. Keep request paths that use blocking Gemini or SQLAlchemy calls synchronous so FastAPI can run them in worker threads.
- The embedding model returns 3072 values and the database column is `vector(3072)`. When changing models, verify the new output dimension and add an Alembic migration if the dimension changes. Preserve Alembic's filter for tables managed by the app.

## API and authentication contracts

- `/api/v1/documents/upload`, `/api/v1/query`, and `/api/v1/query/stream` require an active account. The document collection is shared among signed-in users.
- Browser sessions use a one-hour HttpOnly, SameSite=Lax cookie. Cookie login, logout, and authenticated RAG POSTs use `X-RAG-Session: 1`. Logout revokes the token and clears the cookie. The API also supports bearer authentication. The frontend redirects signed-out users to `/auth` and returns there on API 401 responses.
- Deploy with HTTPS. For a split frontend and API deployment, keep them on the same site and add the frontend origin to `CORS_ORIGINS`. Keep local credentials in the ignored `.env` file and out of Alembic configuration and source control.
- An empty retrieval result still calls Gemini with the no-context system prompt. Responses report `used_context: false` and an empty `sources` list.
- SSE sends `sources` before `token` events and ends with `done` on success. Failures after the stream starts use an `error` event. Update the event producer in `app/api/sse.py` and the client parser in `frontend/src/api.ts` together when changing the protocol.

See [README.md](README.md) for endpoint examples, supported document formats, and RAG extension points.
