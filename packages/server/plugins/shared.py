"""
Shared reusable stages usable across multiple pipelines.
"""
from __future__ import annotations

import sys
from pathlib import Path

_src = Path(__file__).parent.parent / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from turtle_server.decorators import approve, cpu


@cpu(retry=1, timeout_s=60)
def shell(command: str) -> str:
    """Run any shell command and return stdout."""
    import subprocess

    result = subprocess.run(
        command,
        shell=True,
        capture_output=True,
        text=True,
        timeout=55,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Shell command failed (exit {result.returncode}): {result.stderr}")
    return result.stdout


@approve(reviewers=None, timeout_s=86400)
def human_gate(context: str) -> str:
    """Pause pipeline for human approval."""
    # Approval flow handled by executor
    return context  # type: ignore[return-value]


@cpu(retry=1, timeout_s=30)
def quality_gate(score: float) -> float:
    """Assert a quality score meets the threshold."""
    threshold = 0.8
    if score < threshold:
        raise ValueError(f"Quality gate failed: score {score:.2f} < threshold {threshold:.2f}")
    return score
