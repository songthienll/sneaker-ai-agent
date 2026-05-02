"""
Gemini adapter — used for QC vision agent.

Uses the new google-genai SDK (the official 2026 client).
Free tier on Google AI Studio: 1,500 req/day on gemini-2.5-flash.

Notes:
- Gemini's function calling returns args as a dict directly — easier than OpenAI's JSON-string
- For images, we pass a Part with inline_data (base64)
- Vision quality is competitive with Claude Sonnet for general object/defect description
"""
from __future__ import annotations

import json
import time
from typing import Any

from google import genai
from google.genai import types
from loguru import logger

from app.llm.base import CompletionResult, ImagePart, LLMClient, ToolSpec


class GeminiClient(LLMClient):
    name = "gemini"

    def __init__(self, api_key: str):
        self._client = genai.Client(api_key=api_key)

    # ----- Internal helpers -----

    @staticmethod
    def _to_function_declaration(tool: ToolSpec) -> types.FunctionDeclaration:
        """Convert our ToolSpec to Gemini's FunctionDeclaration."""
        return types.FunctionDeclaration(
            name=tool.name,
            description=tool.description,
            parameters=tool.parameters,
        )

    def _extract_tool_args(self, response: Any) -> dict[str, Any] | None:
        """Walk Gemini response to find function_call args."""
        try:
            for candidate in response.candidates or []:
                content = getattr(candidate, "content", None)
                if not content:
                    continue
                for part in content.parts or []:
                    fc = getattr(part, "function_call", None)
                    if fc and fc.args:
                        # fc.args is already a dict-like proto Map; coerce to plain dict
                        return dict(fc.args)
        except Exception as e:
            logger.warning(f"Gemini tool extraction failed: {e}")
        return None

    @staticmethod
    def _extract_text(response: Any) -> str:
        try:
            return response.text or ""
        except Exception:
            return ""

    # ----- Public API -----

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
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
            system_instruction=system,
        )

        # google-genai exposes async via aio
        response = await self._client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        usage = getattr(response, "usage_metadata", None)

        return CompletionResult(
            text=self._extract_text(response),
            model=model,
            input_tokens=getattr(usage, "prompt_token_count", 0) if usage else 0,
            output_tokens=getattr(usage, "candidates_token_count", 0) if usage else 0,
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
        start = time.perf_counter()

        # Build content parts
        parts: list[Any] = []
        if image:
            parts.append(
                types.Part.from_bytes(
                    data=__import__("base64").b64decode(image.base64_data),
                    mime_type=image.media_type,
                )
            )
        parts.append(types.Part.from_text(text=prompt))

        # Force the function call by setting tool_config to ANY mode
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=0.1,  # low temp for structured output
            system_instruction=system,
            tools=[
                types.Tool(function_declarations=[self._to_function_declaration(tool)])
            ],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode=types.FunctionCallingConfigMode.ANY,
                    allowed_function_names=[tool.name],
                )
            ),
        )

        response = await self._client.aio.models.generate_content(
            model=model,
            contents=[types.Content(role="user", parts=parts)],
            config=config,
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        tool_args = self._extract_tool_args(response)

        if tool_args is None:
            logger.warning(f"Gemini did not return tool call. Raw text: {self._extract_text(response)[:200]}")

        usage = getattr(response, "usage_metadata", None)
        return CompletionResult(
            tool_args=tool_args,
            text=self._extract_text(response),
            model=model,
            input_tokens=getattr(usage, "prompt_token_count", 0) if usage else 0,
            output_tokens=getattr(usage, "candidates_token_count", 0) if usage else 0,
            latency_ms=elapsed_ms,
            raw_response=response,
        )
