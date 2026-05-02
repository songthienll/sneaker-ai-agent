"""
Groq adapter — used for Router, Order, Report agents.

Groq runs Llama models on custom LPU hardware → ~315 tps inference,
making it the fastest free option for text generation in 2026.

Free tier: 1,000 req/day, 6,000 tokens/min.

Notes:
- Groq SDK is OpenAI-compatible (`tools=[...]`, `tool_choice=...`)
- Llama 3.3 70B has strong tool use / function calling
- Llama 3.1 8B is the cheap+fast option for routing/classification
- Multilingual: handles Vietnamese well enough for order extraction
"""
from __future__ import annotations

import json
import time
from typing import Any

from groq import AsyncGroq
from loguru import logger

from app.llm.base import CompletionResult, ImagePart, LLMClient, ToolSpec


class GroqClient(LLMClient):
    name = "groq"

    def __init__(self, api_key: str):
        self._client = AsyncGroq(api_key=api_key)

    @staticmethod
    def _to_openai_tool(tool: ToolSpec) -> dict[str, Any]:
        """Convert our ToolSpec to OpenAI/Groq tool format."""
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }

    async def complete_text(
        self,
        prompt: str,
        *,
        model: str,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> CompletionResult:
        start = time.perf_counter()
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self._client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
            temperature=temperature,
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)

        text = response.choices[0].message.content or ""
        usage = response.usage

        return CompletionResult(
            text=text,
            model=model,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            latency_ms=elapsed_ms,
            raw_response=response,
        )

    async def complete_with_tool(
        self,
        prompt: str,
        tool: ToolSpec,
        *,
        model: str,
        system: str | None = None,
        image: ImagePart | None = None,
        max_tokens: int = 1024,
    ) -> CompletionResult:
        if image is not None:
            raise NotImplementedError(
                "Groq's Llama 3.3 70B is text-only. Use GeminiClient for vision tasks. "
                "Note: Groq does have Llama 4 Scout/Maverick which support vision — "
                "swap model to 'meta-llama/llama-4-scout-17b-16e-instruct' if needed."
            )

        start = time.perf_counter()
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self._client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
            temperature=0.1,
            tools=[self._to_openai_tool(tool)],  # type: ignore[arg-type]
            tool_choice={"type": "function", "function": {"name": tool.name}},
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)

        # Extract tool call
        msg = response.choices[0].message
        tool_args: dict[str, Any] | None = None
        if msg.tool_calls:
            try:
                tool_args = json.loads(msg.tool_calls[0].function.arguments)
            except (json.JSONDecodeError, IndexError) as e:
                logger.warning(f"Groq tool args parse failed: {e}")

        if tool_args is None:
            logger.warning(
                f"Groq did not return tool call. Content: {(msg.content or '')[:200]}"
            )

        usage = response.usage
        return CompletionResult(
            tool_args=tool_args,
            text=msg.content,
            model=model,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            latency_ms=elapsed_ms,
            raw_response=response,
        )
