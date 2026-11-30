"""Thin wrapper around the Claude API (Anthropic Python SDK)."""

from __future__ import annotations

from functools import lru_cache
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from .config import settings

T = TypeVar("T", bound=BaseModel)

# Server-side fallback: if a request is declined by a safety classifier, the API
# re-runs it on a suitable fallback model inside the same call.
_BETAS = ["server-side-fallback-2026-07-01"]


@lru_cache(maxsize=1)
def client() -> anthropic.Anthropic:
    # Reads ANTHROPIC_API_KEY (or an `ant auth login` profile) from the environment.
    return anthropic.Anthropic(max_retries=4)


class ClaudeRefused(RuntimeError):
    pass


def structured(prompt: str, schema: type[T], *, system: str, effort: str = "high", max_tokens: int = 32000) -> T:
    """Ask Claude for output that is guaranteed to validate against `schema`."""
    with client().beta.messages.stream(
        model=settings.model,
        max_tokens=max_tokens,
        betas=_BETAS,
        fallbacks="default",
        system=system,
        output_config={"effort": effort},
        output_format=schema,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        response = stream.get_final_message()
    if response.stop_reason == "refusal":
        raise ClaudeRefused(f"Claude declined this request: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Response was cut off (max_tokens). Try a shorter episode length.")
    parsed = response.parsed_output
    if parsed is None:
        raise RuntimeError("Claude returned no parsable output")
    return parsed


def research(prompt: str, *, system: str, max_searches: int = 10) -> str:
    """Let Claude search the web, then return its written findings as plain text."""
    messages: list = [{"role": "user", "content": prompt}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": max_searches}]
    for _ in range(6):  # resume long server-tool turns (pause_turn)
        with client().beta.messages.stream(
            model=settings.model,
            max_tokens=32000,
            betas=_BETAS,
            fallbacks="default",
            system=system,
            output_config={"effort": "high"},
            tools=tools,
            messages=messages,
        ) as stream:
            response = stream.get_final_message()
        if response.stop_reason == "refusal":
            raise ClaudeRefused(f"Claude declined this request: {response.stop_details}")
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})
    return "\n".join(b.text for b in response.content if b.type == "text").strip()
