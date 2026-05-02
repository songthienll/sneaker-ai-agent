"""
Provider-agnostic LLM interface.

Why this layer exists:
─────────────────────
Each LLM provider (Gemini, Groq, OpenAI, Anthropic) has its own SDK and
slightly different APIs for the same conceptual operation. Without this
abstraction, agent code becomes coupled to specific SDKs — making provider
swaps painful.

This layer defines two operations every provider must support:

1. `complete_with_tool()` — call LLM with a tool/function schema, return
   the structured arguments. Used by router, order, qc agents for reliable
   JSON output.

2. `complete_text()` — plain text completion. Used by report agent for
   Markdown generation.

Interview talking point:
"I built a thin adapter layer so each agent only knows about an abstract
LLMClient. To migrate from Groq to vLLM-hosted Llama, I change one file."
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolSpec:
    """Provider-agnostic tool/function schema."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema for the tool input


@dataclass
class CompletionResult:
    """Result of an LLM call — what every provider returns."""

    text: str | None = None  # for text completion
    tool_args: dict[str, Any] | None = None  # for tool use
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    raw_response: Any = None  # provider-specific, kept for debugging
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ImagePart:
    """Image input for vision-capable models."""

    base64_data: str
    media_type: str  # e.g., "image/jpeg"


class LLMClient(ABC):
    """Abstract base for all LLM providers used in this project."""

    name: str = "abstract"

    @abstractmethod
    async def complete_text(
        self,
        prompt: str,
        *,
        model: str,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> CompletionResult:
        """Plain text completion."""

    @abstractmethod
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
        """Force the model to call a specific tool — returns parsed tool_args.

        If `image` is provided, requires the model to be vision-capable.
        """
