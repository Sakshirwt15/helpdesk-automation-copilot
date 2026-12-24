from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import models  # noqa: F401  (register tables)
from .db import Base, engine
from .routes import router


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="HR/IT Helpdesk Automation Copilot",
    version="1.0.0",
    description="Process-automation API used by watsonx Assistant and watsonx Orchestrate.",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


# Demo web UI (employee chat, agent assist, dashboard). Mounted last so /api and /health win.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
