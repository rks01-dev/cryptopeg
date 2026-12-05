from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pathlib import Path

from app.api.routes import router
from app.core.config import settings

ROOT = Path(__file__).parent
app = FastAPI(title="CryptoPeg API", description="Reference currency conversion API. Rates are indicative, not executable trading prices.", version="1.0.0")
if settings.origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
app.include_router(router)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def homepage():
    return (ROOT / "templates" / "index.html").read_text()


@app.get("/api/v1/health")
async def health():
    return {"status":"ok", "service":"cryptopeg"}
