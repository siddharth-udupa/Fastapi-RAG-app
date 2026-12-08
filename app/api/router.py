from fastapi import APIRouter, Depends

from app.api import auth, documents, query
from app.core.auth import current_active_user, protect_cookie_request

# main.py mounts this router at /api/v1.
router = APIRouter()
router.include_router(auth.router, prefix="/auth", tags=["Auth"])

protected = [Depends(protect_cookie_request), Depends(current_active_user)]

router.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documents"],
    dependencies=protected,
)
router.include_router(
    query.router,
    prefix="/query",
    tags=["Query"],
    dependencies=protected,
)
