import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from .api.v1 import auth, documents, library, onlyoffice, pitfalls
from .core.config import CORS_ORIGINS
from .core.exceptions import register_exception_handlers
from .db import Base, SessionLocal, engine
from .middleware.request_log import RequestLogMiddleware
from .middleware.security_headers import SecurityHeadersMiddleware
from .seed import seed_if_empty

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


def _ensure_document_tag_ids():
    """兼容旧库：documents 表若缺 tag_ids 列则自动补上（create_all 不会修改已存在的表）。"""
    try:
        insp = inspect(engine)
        cols = {c["name"] for c in insp.get_columns("documents")}
        if "tag_ids" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE documents ADD COLUMN tag_ids TEXT"))
    except Exception:
        # 表尚不存在或驱动差异时忽略；全新库由 create_all 直接建好完整结构
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_document_tag_ids()
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(title="装修共享网站", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLogMiddleware)

register_exception_handlers(app)

for r in (auth.router, documents.router, onlyoffice.router, library.router, pitfalls.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/health")
def health():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "down", "database": "down", "version": "2.0.0"},
        )
    finally:
        db.close()
    return {"status": "ok", "database": "up", "version": "2.0.0"}
