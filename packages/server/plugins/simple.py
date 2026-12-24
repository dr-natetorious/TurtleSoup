"""
Simple stages for testing and demos — no external dependencies.
All text stages accept and return str so they chain naturally.
Arithmetic stages use str so they compose with text stages too.
"""
from turtle_server.decorators import cpu


# ── Text transforms ────────────────────────────────────────────────────────────

@cpu(retry=1, timeout_s=10)
def echo(text: str = "hello world") -> str:
    """Source stage: returns its input unchanged (or default)."""
    return text


@cpu(retry=1, timeout_s=10)
def to_upper(text: str) -> str:
    return text.upper()


@cpu(retry=1, timeout_s=10)
def to_lower(text: str) -> str:
    return text.lower()


@cpu(retry=1, timeout_s=10)
def reverse_string(text: str) -> str:
    return text[::-1]


@cpu(retry=1, timeout_s=10)
def trim(text: str) -> str:
    return text.strip()


@cpu(retry=1, timeout_s=10)
def add_exclamation(text: str) -> str:
    return text + "!"


@cpu(retry=1, timeout_s=10)
def word_count(text: str) -> str:
    """Returns word count as a string so it can pipe into text stages."""
    return str(len(text.split()))


@cpu(retry=1, timeout_s=10)
def char_count(text: str) -> str:
    return str(len(text))


@cpu(retry=1, timeout_s=10)
def title_case(text: str) -> str:
    return text.title()


@cpu(retry=1, timeout_s=10)
def snake_to_space(text: str) -> str:
    """Convert snake_case to space separated words."""
    return text.replace("_", " ")


# ── Arithmetic (all str → str for composability) ──────────────────────────────

@cpu(retry=1, timeout_s=10)
def add(n: str, addend: str = "1") -> str:
    """Add two numbers. Second arg defaults to 1 (increment)."""
    return str(int(n) + int(addend))


@cpu(retry=1, timeout_s=10)
def subtract(n: str, subtrahend: str = "1") -> str:
    return str(int(n) - int(subtrahend))


@cpu(retry=1, timeout_s=10)
def multiply(n: str, factor: str = "2") -> str:
    return str(int(n) * int(factor))


@cpu(retry=1, timeout_s=10)
def double(n: str) -> str:
    return str(int(n) * 2)


@cpu(retry=1, timeout_s=10)
def negate(n: str) -> str:
    return str(-int(n))


# ── Fan-in helpers ─────────────────────────────────────────────────────────────

@cpu(retry=1, timeout_s=10)
def join_with_pipe(inputs: list) -> str:
    """Join a list of values with ' | '. Used as the fan-in target after pipeline.merge()."""
    if isinstance(inputs, list):
        return " | ".join(str(x) for x in inputs)
    return str(inputs)
