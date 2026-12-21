import uuid

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import auth, calculations, content, editorial, rates, saved
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import install_error_handlers

app = FastAPI(
    title="Crown Connect API",
    version="0.1.0",
    description="One API for the Crown Connect jewellery community app (spec sections 5-7).",
    root_path=get_settings().root_path,
)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
                   allow_methods=["*"], allow_headers=["*"])
install_error_handlers(app)


@app.middleware("http")
async def correlation_id(request: Request, call_next):
    cid = request.headers.get("X-Correlation-Id") or uuid.uuid4().hex
    request.state.correlation_id = cid
    response = await call_next(request)
    response.headers["X-Correlation-Id"] = cid
    return response


@app.get("/health", tags=["ops"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "version": app.version}


v1 = APIRouter(prefix="/v1")
for r in (auth.router, rates.router, calculations.router, content.router, saved.router,
          editorial.router):
    v1.include_router(r)
app.include_router(v1)
