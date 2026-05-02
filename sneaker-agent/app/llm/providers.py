"""
Provider factory — agents call `get_llm("groq")` or `get_llm("gemini")`.

This is the ONLY file agents import from when getting an LLM client.
Adding a new provider = add adapter + register here. Agent code never changes.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from app.config.settings import get_settings
from app.llm.base import LLMClient
from app.llm.gemini import GeminiClient
from app.llm.groq_client import GroqClient

ProviderName = Literal["gemini", "groq"]


@lru_cache(maxsize=4)
def get_llm(provider: ProviderName) -> LLMClient:
    """Get a singleton LLM client for the named provider."""
    settings = get_settings()

    if provider == "gemini":
        return GeminiClient(api_key=settings.google_api_key)
    if provider == "groq":
        return GroqClient(api_key=settings.groq_api_key)

    raise ValueError(f"Unknown provider: {provider}")


def provider_for_model(model: str) -> ProviderName:
    """Heuristic mapping from model name to provider.

    Useful when settings reference models by name and we want to auto-route.
    """
    if model.startswith("gemini-"):
        return "gemini"
    if model.startswith("llama-") or model.startswith("meta-llama/"):
        return "groq"
    if model.startswith("openai/gpt-oss") or model.startswith("qwen/"):
        return "groq"
    raise ValueError(f"No provider mapped for model: {model}")
