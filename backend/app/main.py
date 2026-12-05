from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.routes import api_router

app = FastAPI(title=settings.app_name, version="0.1.0", description="PAYROLL-DZ HR & Payroll API")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(api_router, prefix=settings.api_v1_prefix)

@app.get("/", tags=["system"])
def root():
    return {"name": settings.app_name, "status": "running", "version": "0.1.0"}
