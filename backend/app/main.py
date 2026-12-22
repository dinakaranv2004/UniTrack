import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import engine, Base
from .routers import auth, external, media

if os.getenv("RUN_CREATE_ALL", "true").lower() == "true":
    Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.app_name)
origins = [o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https://uni-track.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = Path(__file__).resolve().parent.parent / "static"
if static_dir.is_dir():
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.include_router(auth.router)
app.include_router(media.router)
app.include_router(external.router)


@app.get("/api/health")
def api_health():
    return {"status": "ok", "env": settings.app_env}


@app.get("/health")
def health():
    return {"status": "ok", "env": settings.app_env}


@app.get("/")
def home():
    index_file = static_dir / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "API running. Open /docs for Swagger UI."}