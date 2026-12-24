"""
TurtleSoup FastAPI server entry point.
"""
from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Request, Response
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

# This server runs shell commands and edits files, so only pages served from this
# machine (or listed in TURTLE_ALLOWED_ORIGINS, comma separated) may call it.
_EXTRA_ORIGINS = [o.strip() for o in os.environ.get("TURTLE_ALLOWED_ORIGINS", "").split(",") if o.strip()]
_ORIGIN_REGEX = "|".join(
    [r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"] + [re.escape(o) for o in _EXTRA_ORIGINS]
)


@app.middleware("http")
async def reject_foreign_origins(request: Request, call_next):  # type: ignore[no-untyped-def]
    # CORS alone does not stop "simple" cross-site POSTs from being executed
    origin = request.headers.get("origin")
    if origin is not None and not re.fullmatch(_ORIGIN_REGEX, origin):
        return Response("Origin not allowed", status_code=403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=_ORIGIN_REGEX,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stages_router)
app.include_router(pipelines_router)
app.include_router(runs_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
