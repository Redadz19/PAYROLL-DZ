from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.core.config import settings
from app.api.routes import api_router
from app.db.session import Base, engine
# Import models so SQLAlchemy registers every table before create_all.
from app.db import models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Convenient first-run setup for local development. Production deployments
    # should create/update schema through Alembic migrations instead.
    if settings.app_env in {"development", "desktop"}:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="PAYROLL-DZ HR & Payroll API",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["system"])
def root():
    frontend_index = Path(__file__).resolve().parent / "static" / "index.html"
    if frontend_index.is_file():
        return FileResponse(frontend_index)
    return {"name": settings.app_name, "status": "running", "version": "0.2.0"}


frontend_dir = Path(__file__).resolve().parent / "static"
if frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
