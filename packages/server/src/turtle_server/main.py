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
from .scheduler import ServiceSpec, init_scheduler

# ---------------------------------------------------------------------------
# GPU service registry — edit this to match your actual inference servers.
# vram_mib is the VRAM consumed while the service is loaded.
# up_cmd / down_cmd are argv lists (e.g. ["/apps/models/qwen", "up"]).
# slots controls max concurrent requests the server can handle in parallel.
# Total VRAM pool: 2x RTX 5060 Ti = 32,622 MiB.
# ---------------------------------------------------------------------------
_TOTAL_VRAM_MIB = 32_622

_GPU_SERVICES: list[ServiceSpec] = [
    # ServiceSpec(
    #     name="qwen",
    #     vram_mib=16_000,
    #     health_url="http://localhost:8080/health",
    #     up_cmd=["/apps/models/qwen", "up"],
    #     down_cmd=["/apps/models/qwen", "down"],
    #     slots=3,
    # ),
    # ServiceSpec(
    #     name="hy3d21",
    #     vram_mib=10_000,
    #     health_url="http://localhost:8082/health",
    #     up_cmd=["/apps/models/hy3d21", "up"],
    #     down_cmd=["/apps/models/hy3d21", "down"],
    #     slots=1,
    # ),
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    await init_db()
    plugins_dir = Path(__file__).parent.parent.parent / "plugins"
    load_plugins(plugins_dir)
    if _GPU_SERVICES:
        init_scheduler(_TOTAL_VRAM_MIB, _GPU_SERVICES)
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
