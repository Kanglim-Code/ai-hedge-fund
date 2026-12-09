from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.backend.auth import AuthenticationMiddleware, router as auth_router
from app.backend.database.connection import engine
from app.backend.database.models import Base
from app.backend.portfolio_updates import agent_router, router as update_router
from app.backend.snapshot_portfolio import router as portfolio_router

app = FastAPI(
    title="AI Finance Snapshot",
    version="1.0.0",
    docs_url="/docs",
    redoc_url=None,
)
app.add_middleware(AuthenticationMiddleware)
Base.metadata.create_all(bind=engine)
app.include_router(portfolio_router)
app.include_router(update_router)
app.include_router(agent_router)
app.include_router(auth_router)

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    icon = FRONTEND_DIST / "favicon.ico"
    if not icon.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(icon)


@app.get("/{full_path:path}", include_in_schema=False)
def frontend(full_path: str):
    if full_path and full_path.split("/", 1)[0] in {
        "agent", "auth", "docs", "openapi.json", "portfolio", "redoc",
    }:
        raise HTTPException(status_code=404, detail="Not found")
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=503, detail="Frontend is not built")
    return FileResponse(index)
