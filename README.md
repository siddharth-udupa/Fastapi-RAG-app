# RAG App — FastAPI + pgvector + Gemini

A small, readable Retrieval-Augmented Generation system built for learning.
It is intentionally split into small modules so each RAG concept can be
replaced or extended without rewriting the app.

---

## What it does

1. You upload a document (PDF, Word, PowerPoint, Excel, plain text, Markdown,
   CSV/JSON/YAML, HTML, ...).
2. It is parsed, split into recursive chunks, embedded, and stored in PostgreSQL
   (with the `pgvector` extension). Each chunk keeps metadata such as its
   source file, file type and page/slide/sheet number.
3. You ask a question.
4. A copy of the question is embedded for cosine search. BM25 searches the
   same question text for keyword matches. PostgreSQL combines the rankings,
   applies any source filters, and returns up to 20 candidate chunks.
5. A local MiniLM cross-encoder scores each candidate against the question.
   Gemini receives the original question and up to five chunks in descending
   relevance order.
6. With `TAVILY_API_KEY` set, Gemini decides whether it needs public web search.
   If it requests `web_search`, the backend sends the search query to Tavily
   and adds up to five results to the original prompt. Gemini then generates
   the final answer, which the chat streams with document citations and URLs
   for any web sources used.

---

## The two flows

### Ingestion

```
file bytes
   │  app/services/parsing.py :: parse_document()       ← format-specific parser
   ▼
sections of text (+ page/slide/sheet metadata)
   │  app/services/chunking.py :: chunk_document()      ← recursive splitter
   ▼
chunks (text + metadata attached to every chunk)
   │  app/llm/embeddings.py :: embed_documents()       ← one batched API call
   ▼
vectors (3072 floats each)
   │  SQLAlchemy
   ▼
documents + document_chunks tables (metadata stored as JSONB)
```

Supported extensions: `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.txt`, `.md`,
`.markdown`, `.csv`, `.tsv`, `.json`, `.yaml`, `.yml`, `.xml`, `.log`,
`.html`, `.htm`. Office files are read from their OOXML zip contents with the
standard library, so no extra Python packages are required. Unsupported or
image-only files are rejected with a clear 400 error.

### Query

```
question
   │  app/llm/embeddings.py :: embed_query()          ← embed the original question
   │  app/services/retrieval.py :: retrieve_chunks()  ← cosine + BM25, fuse ranks
   │                                                   and apply metadata filters
   ▼
up to 20 candidate chunks
   │  app/services/reranking.py :: rerank_chunks()   ← local CPU relevance scores
   ▼
RagContext (up to 5 chunks)
   │  app/services/prompts.py :: build_user_prompt()   ← context construction
   ▼
prompt + system instruction
   │  app/llm/chat.py :: choose_web_search()         ← when TAVILY_API_KEY is set
   │  app/services/web_search.py :: search_web()     ← when Gemini requests search
   ▼
original prompt + any web results
   │  app/llm/chat.py                                 ← final Gemini answer
   ▼
answer (streamed or complete)
```

The query flow is orchestrated by `RagPipeline` in
`app/services/rag.py`. That file is the best place to start reading.

---

## Project layout

```
main.py                      FastAPI app, /health, CORS, frontend mount
app/
  core/
    config.py                Settings loaded from .env (one source of truth)
    db.py                    Engine, session factory, get_db dependency
  llm/                       ← the library boundary: only this package
    client.py                Shared client (imports google-genai)
    chat.py                  Full + streamed answers, model fallback
    embeddings.py            Embedding calls (documents vs queries)
    policy.py                Retry / timeout / fallback decisions
    errors.py                LLMUnavailableError
  models/
    document.py              Document (1) ── DocumentChunk (many, with vector)
  schemas/
    document.py              Upload request/response shapes
    query.py                 Query request/response shapes
  services/                  ← application logic (no provider SDK imports)
    parsing.py               Format parsers -> text sections + metadata
    chunking.py              Recursive splitting, metadata on every chunk
    ingestion.py             files -> chunks -> embeddings -> DB
    retrieval.py             Hybrid search, metadata filters, RetrievedChunk
    prompts.py               System prompts + context formatting
    generation.py            Prompt building and optional web search orchestration
    web_search.py            Tavily search adapter
    rag.py                   RagPipeline: prepare() / answer() / stream()
    reranking.py             Local cross-encoder for candidate relevance
  api/                       ← HTTP layer
    dependencies.py          get_pipeline (swap retrievers in one place)
    documents.py             POST /documents/upload
    messages.py              User-facing error text
    query.py                 POST /query, POST /query/stream
    sse.py                   SSE formatting + event stream
    router.py                Route wiring
frontend/                    React + TypeScript + Vite + Tailwind source
  src/
    api.ts                   Fetch wrappers + SSE stream parser
    App.tsx                  Chat state and request orchestration
    types.ts                 API response and chat message types
    components/              Sidebar, messages, sources, composer
  dist/                      Built UI (generated by `npm run build`)
  vite.config.ts             Dev proxy + build output to dist/
  tsconfig.json              Strict TypeScript configuration
alembic/                     Database migrations
requirements.in              Direct dependencies you actually import
requirements.txt             Full pinned lock (direct + transitive libraries)
```

---

## API

| Method | Path                        | Purpose                              |
| ------ | --------------------------- | ------------------------------------ |
| POST   | `/api/v1/auth/register`     | Create an account                    |
| POST   | `/api/v1/auth/login`        | Issue a bearer token                 |
| GET    | `/api/v1/auth/me`           | Read the signed-in user              |
| POST   | `/api/v1/auth/logout`       | Revoke the current token             |
| POST   | `/api/v1/auth/session/login`  | Create a browser session           |
| GET    | `/api/v1/auth/session/me`     | Check the browser session           |
| POST   | `/api/v1/auth/session/logout` | Revoke the browser session          |
| POST   | `/api/v1/documents/upload`  | Upload and ingest a document         |
| POST   | `/api/v1/query`             | Full JSON answer + sources           |
| POST   | `/api/v1/query/stream`      | Streamed answer + sources (SSE)      |
| GET    | `/health`                   | Health check                         |

### Browser authentication

Open `/auth` to create an account or sign in. Signed-out visitors to the chat
at `/` are redirected there. The frontend checks the session when it loads
and returns to the sign-in page if an API request is rejected with a 401.

FastAPI Users stores session tokens in PostgreSQL. The browser receives its
token in an HttpOnly, SameSite=Lax cookie with a one-hour lifetime. Signing
out revokes the token and clears the cookie. Cookie login, logout, and RAG
POST requests send the `X-RAG-Session: 1` header to prevent cross-origin
form submissions from using the session.

Use HTTPS for deployments. Local development works on `http://localhost`
through the Vite proxy or FastAPI's built frontend. For development over plain
HTTP on another host, set `AUTH_COOKIE_SECURE=false` in `.env`.
If deploying the frontend and API separately, keep them on the same site and
add the frontend's origin to `CORS_ORIGINS`.

### Try authentication with curl

Run `alembic upgrade head` to create the `auth_users` and `auth_access_tokens`
tables. Registration accepts passwords from 12 to 128 characters. Login takes
form data and returns a bearer token valid for one hour. Upload and both query
routes require an active account. All signed-in users share the document
collection.

```bash
base=http://localhost:8000/api/v1
email=reader@example.com
password='local-demo-password-123'

curl --fail-with-body -sS "$base/auth/register" \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"$email\",\"password\":\"$password\"}"

token=$(curl --fail-with-body -sS "$base/auth/login" \
  --data-urlencode "username=$email" \
  --data-urlencode "password=$password" | python -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')

curl --fail-with-body -sS "$base/auth/me" -H "Authorization: Bearer $token"

# Upload
curl -X POST "$base/documents/upload" \
  -H "Authorization: Bearer $token" \
  -F "file=@notes.pdf"

# Ask (JSON)
curl -X POST "$base/query" \
  -H "Authorization: Bearer $token" \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the main conclusions?", "top_k": 5, "metadata_filters": {"source": "notes.pdf", "page": 2}}'

# Ask (streaming)
curl -N -X POST "$base/query/stream" \
  -H "Authorization: Bearer $token" \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the main conclusions?"}'
```

Both query endpoints accept optional `metadata_filters` for `source` (filename),
`file_type` (such as `pdf` or `xlsx`), `page`, `slide`, and `sheet`. All
provided fields must match exactly. In chat, set them under **Filter sources**.
Filters apply before the 20-candidate cutoff. After reranking, `top_k` controls
how many chunks reach Gemini, up to five. The default is five.

```bash
# Logout returns 204. A subsequent /auth/me request with this token returns 401.
curl -i -X POST "$base/auth/logout" -H "Authorization: Bearer $token"
curl -i "$base/auth/me" -H "Authorization: Bearer $token"
```

### SSE event protocol

`/api/v1/query/stream` sends:

```
event: sources
data: {"sources": [...], "used_context": true}

event: token
data: {"text": "The document says ..."}

event: done
data: {"model": "gemini-3.6-flash"}
```

If the LLM fails after the stream has started, an `error` event is sent
(the HTTP status cannot change at that point).

Why SSE instead of plain text? Sources arrive before the first token, so the
UI can show citations immediately, and new event types can be added later
without breaking clients.

---

## Local performance log

The backend writes one JSON Lines record per query, streamed query, or upload
to `logs/performance.jsonl`. Each record includes a UTC timestamp, request ID,
HTTP status, outcome, total server time, and a list of timed stages. The file
rotates at 5 MiB and keeps three backups. Set `PERFORMANCE_LOG_PATH` for a
different location or `PERFORMANCE_LOG_ENABLED=false` to disable it. If running
multiple backend processes, give each process a separate path for rotation.

```sh
# Format the latest request for inspection.
tail -n 1 logs/performance.jsonl | jq .

# Compare the slowest stages across recent successful streams.
tail -n 100 logs/performance.jsonl | jq -s '
  map(select(.operation == "query_stream" and .outcome == "ok"))
  | map(.stages[]) | group_by(.stage)
  | map({stage: .[0].stage, runs: length,
         mean_ms: (map(.duration_ms) | add / length),
         max_ms: (map(.duration_ms) | max)})
  | sort_by(.mean_ms) | reverse'
```

- **Retrieval and reranking** show embedding time, combined PostgreSQL
  cosine/BM25 time, candidate counts, cold model loading, inference time, and
  how many selected chunks were promoted from outside the original hybrid top
  results. Score ranges and rank changes describe reranker behavior. Measuring
  relevance requires labeled queries and expected results.
- **Generation** shows Gemini attempts, retry waits, fallback models, token
  counts when Gemini reports them, Tavily time and result counts, and
  `first_text_ms` when the server prepares the first SSE text event. Stream
  durations can include time spent sending to the client.
- **Uploads** show file size and type, parsing and chunking time, embeddings,
  and database writes. Parent stages include their child stages, so summing
  every stage would double-count work.

The performance file contains counts and timings. Prompts, document contents,
filenames, metadata filter values, search terms, answers, and secrets are omitted.

## Setup

Backend:

```bash
cd RAG-app

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # full pinned lock (recommended)
# requirements.in lists only the direct dependencies if you prefer a leaner install.

cp .env.example .env
# edit .env with your DATABASE_URL and GEMINI_API_KEY
# set TAVILY_API_KEY to enable model-directed public web search

alembic upgrade head
uvicorn main:app --reload
```

The first query with matching chunks downloads the MiniLM cross-encoder weights
(about 80 MB). Later queries score chunks locally on the backend CPU. Set
`FASTEMBED_CACHE_PATH` to a persistent directory if your deployment clears the
default temporary cache. With the project environment active, you can download
the weights ahead of time by running the following from the repository root.

```bash
python -c 'from app.services.reranking import get_reranker; get_reranker()'
```

Frontend (in a second terminal):

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173> for the UI, or
<http://localhost:8000/docs> for the interactive API docs.

`npm run build` type-checks the frontend with `tsc --noEmit` before bundling;
run `npm run typecheck` on its own for a type-check-only pass.

The Vite dev server proxies `/api` to <http://localhost:8000>, so development
requests are same-origin. The backend also enables CORS for the origins in
`CORS_ORIGINS` (defaults to the Vite dev server) for direct cross-origin use.

To serve the UI from FastAPI instead:

```bash
cd frontend
npm run build        # outputs to frontend/dist/
cd ..
uvicorn main:app --reload
```

Then open <http://localhost:8000>. In this setup frontend and API share an
origin, so CORS is not involved.

---

## The extension points (for advanced RAG)

### 1. Swap the retriever

`RagPipeline` accepts any object matching the `Retriever` protocol in
`app/services/rag.py`:

```python
def retrieve_chunks(
    *, question: str, db: Session, top_k: int, min_similarity: float,
    metadata_filters: dict[str, str | int] | None = None,
) -> list[RetrievedChunk]: ...
```

The default retriever combines pgvector cosine similarity and BM25 using
reciprocal rank fusion. `MIN_SIMILARITY` gates the cosine ranking. A chunk
can still qualify through BM25, and source `similarity` remains its cosine
score. The BM25 migration derives and indexes terms for existing chunks.

In the API, `get_pipeline()` in `app/api/dependencies.py` is a FastAPI dependency, so
you can switch retrievers in one place or override it in tests:

```python
# app/api/dependencies.py
def get_pipeline() -> RagPipeline:
    return RagPipeline(retriever=CustomRetriever())
```

```python
# tests
app.dependency_overrides[get_pipeline] = lambda: RagPipeline(
    retriever=FakeRetriever(), reranker=lambda question, chunks: chunks,
)
```

### 2. Add stages inside `RagPipeline.prepare()`

`prepare()` is the one place where the question becomes a `RagContext`.
Add advanced stages there, in order:

| Concept                     | Where it fits                              |
| --------------------------- | ------------------------------------------ |
| Query rewriting / expansion | before calling the retriever               |
| Multi-query retrieval       | call the retriever several times, merge    |
| Reranking (already enabled) | replace the `reranker` in `RagPipeline`    |
| MMR / deduplication         | post-process `chunks`                      |
| Context compression         | summarise/prune chunks before prompting    |
| Parent-document retrieval   | fetch parent text using chunk metadata     |
| Caching                     | wrap `prepare()` or the retriever          |
| Evaluation                  | consume `RagContext` / `RagAnswer` directly |

Because `RagContext` and `RagAnswer` are plain dataclasses, you can log them,
store them, or score them without invoking the LLM again.

### 3. Change prompts independently

All prompts live in `app/services/prompts.py`. Compare prompt versions without
touching retrieval or API code.

### 4. Add conversation memory

`app/services/generation.py` currently builds one user prompt. Add prior
turns to the prompt there; the retriever can optionally rewrite follow-up
questions into standalone questions first.

---

## Design decisions worth knowing

**Sync endpoints, not `async def`.** The Gemini SDK and SQLAlchemy calls are
blocking. FastAPI runs `def` endpoints in a worker thread, so the event loop
stays free. Using `async def` with blocking clients would stall every request.

**One shared Gemini client.** `app/llm/client.py` caches the client with
`lru_cache`. Creating a new client per request wastes connection setup.

**The Gemini SDK stays behind one boundary.** Only modules under `app/llm/`
import `google-genai` or know about Gemini's error codes, retries, timeouts
and model names. `app/services/` and `app/api/` call plain functions such as
`generate()`, `stream()`, `embed_documents()` and `embed_query()`. Swapping to
another provider means rewriting `app/llm/`; the RAG pipeline and HTTP layer
stay unchanged.

**The LLM call survives a dead model.** A Gemini model can be overloaded
(`503`), out of quota (`429`) or withdrawn (`404`) while the others still
work, and the SDK does **not** retry by default — one transient `503` used
to kill the whole request and the user got no answer at all. The pipeline
now:

1. retries the same model a couple of times (`LLM_MAX_ATTEMPTS`),
2. gives up on a model once `LLM_MODEL_BUDGET` seconds are spent on it,
3. moves on to the next model in `settings.llm_model_chain`
   (`LLM_MODEL` + `LLM_FALLBACK_MODELS`),
4. and only fails the request when no model in the chain can answer.

`LLM_REQUEST_TIMEOUT` bounds a single HTTP attempt, so a model that accepts
the connection but never answers cannot block the request forever.

**No context is not an error.** `retrieve_chunks()` returns `[]` for an empty
database. `RagPipeline` passes that to the LLM with a no-context system prompt.
Gemini can use Tavily for missing public facts or answer from general knowledge.
If Tavily fails or finds no usable results, Gemini answers what it can and
explains which current facts it could not verify. The API's `used_context` and
`sources` fields report uploaded-document context.

**Embedding dimension matters.** `gemini-embedding-2` returns 3072 floats, so
the column is `vector(3072)` (see the second Alembic migration). If you change
`EMBEDDING_MODEL`, check its output size and create a migration that resizes
the column.

**Chunk metadata survives the whole pipeline.** The parser tags text sections
with their origin (page, slide, sheet), and LangChain's recursive splitter
copies that metadata onto every chunk it creates. Before embedding, each chunk
also gets a global `chunk_index` and `total_chunks`. The metadata is stored in
a JSONB column next to the vector, returned with every source, and shown in the
prompt so citations can name a page/slide/sheet.

**No vector index yet.** pgvector's HNSW/IVFFlat indexes support at most 2000
dimensions for the `vector` type. With 3072 dimensions, Postgres does an exact
scan, which is fine for a learning project. For large collections, store
`halfvec(3072)` or reduce the embedding size, then add an index.

**CORS is configurable.** `CORS_ORIGINS` in `.env` is a comma-separated list
of browser origins allowed to call the API. The default covers the Vite dev
server. If the React app is served by FastAPI (the production build), requests
are same-origin and CORS does not apply.

**Secrets stay out of git.** `alembic/env.py` reads `DATABASE_URL` from
`app.core.config`, so `alembic.ini` contains no credentials. `.env` is ignored.

**Alembic ignores unrelated tables.** `include_object` in `alembic/env.py`
prevents `--autogenerate` from dropping tables that belong to other projects
in the same database.
