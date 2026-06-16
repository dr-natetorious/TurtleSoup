"""Simple stages for testing and demos — no external dependencies."""
from turtle_server.decorators import cpu


@cpu(retry=1, timeout_s=10)
def add_numbers(a: int, b: int) -> int:
    return a + b


@cpu(retry=1, timeout_s=10)
def to_upper(text: str) -> str:
    return text.upper()


@cpu(retry=1, timeout_s=10)
def to_lower(text: str) -> str:
    return text.lower()


@cpu(retry=1, timeout_s=10)
def word_count(text: str) -> int:
    return len(text.split())


@cpu(retry=1, timeout_s=10)
def reverse_string(text: str) -> str:
    return text[::-1]
