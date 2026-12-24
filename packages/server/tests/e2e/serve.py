"""Serve the real app for browser tests, plus one stage that fails with TypeError.

Usage: python serve.py PORT   (run from a scratch directory: turtle.db is created in cwd)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import uvicorn  # noqa: E402

from turtle_server import discovery, main  # noqa: E402
from turtle_server.decorators import cpu  # noqa: E402

_load = main.load_plugins


@cpu()
def needs_int(value: int = 0) -> str:
    return "total=" + str(value + 1)


def load_with_test_stage(plugins_dir):
    _load(plugins_dir)
    discovery.registry["needs_int"] = needs_int._stage_meta
    discovery.callables["needs_int"] = needs_int


main.load_plugins = load_with_test_stage
uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
