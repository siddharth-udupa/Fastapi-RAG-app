import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.performance import PerformanceMiddleware
from app.api.router import router
from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(
    title="RAG App",
    description="A small, readable RAG system built with FastAPI + pgvector + Gemini.",
    version="0.2.0",
)

# The React dev server runs on a different origin (http://localhost:5173), so
# the browser needs CORS permission for direct API calls. In development Vite
# also proxies /api to this server; in production FastAPI serves the built
# frontend itself, which makes every request same-origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
if settings.PERFORMANCE_LOG_ENABLED:
    app.add_middleware(PerformanceMiddleware, path=settings.PERFORMANCE_LOG_PATH)

# API routes first...
app.include_router(router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


# ...then the built React frontend (frontend/ -> frontend/dist/).
# Order matters: app.mount("/", ...) catches EVERY path, so mounting it
# before the API routes would hide them. Keep the catch-all mount last.
STATIC_DIR = Path(__file__).resolve().parent / "frontend" / "dist"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/auth", include_in_schema=False)
@app.get("/auth/", include_in_schema=False)
def auth_page() -> FileResponse:
    index = STATIC_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="Frontend build not found.")
    return FileResponse(index)


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
