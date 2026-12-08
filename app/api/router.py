from fastapi import APIRouter, Depends

from app.api import auth, documents, query
from app.core.auth import current_active_user

# main.py mounts this router at /api/v1.
router = APIRouter()
router.include_router(auth.router, prefix="/auth", tags=["Auth"])

router.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documents"],
    dependencies=[Depends(current_active_user)],
)
router.include_router(
    query.router,
    prefix="/query",
    tags=["Query"],
    dependencies=[Depends(current_active_user)],
)
