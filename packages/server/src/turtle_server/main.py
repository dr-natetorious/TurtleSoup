"""
TurtleSoup FastAPI server entry point.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .discovery import load_plugins
from .routers.pipelines import router as pipelines_router
from .routers.runs import router as runs_router
from .routers.stages import router as stages_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    await init_db()
    plugins_dir = Path(__file__).parent.parent.parent / "plugins"
    load_plugins(plugins_dir)
    yield


app = FastAPI(title="TurtleSoup", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stages_router)
app.include_router(pipelines_router)
app.include_router(runs_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
