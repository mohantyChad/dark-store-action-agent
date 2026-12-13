from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.api.routes import router as api_router
from app.config import settings
from app.db.seed import reset_and_seed

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    reset_and_seed()
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
app.include_router(api_router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/health")
def healthcheck():
    return {"status": "healthy", "store_id": settings.store_id, "gemini_live": bool(settings.gemini_api_key)}


@app.get("/")
def serve_demo_ui():
    return FileResponse(str(STATIC_DIR / "index.html"))
