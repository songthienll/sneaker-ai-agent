# Model Setup Guide

This project uses **2 free API providers**. Total setup time: ~5 minutes. No credit card needed.

## 1. Google AI Studio (for QC vision)

**What you get free:** 1,500 requests/day on `gemini-2.5-flash` (vision-capable, frontier-class quality).

1. Go to https://aistudio.google.com
2. Sign in with Google account
3. Click "Get API key" in the left sidebar → "Create API key"
4. Copy the key (starts with `AIza...`)
5. Paste into `.env` as `GOOGLE_API_KEY=AIza...`

## 2. Groq (for text agents)

**What you get free:** 1,000 requests/day, 6,000 tokens/min on Llama 3.3 70B and Llama 3.1 8B.

1. Go to https://console.groq.com
2. Sign up (Google login works)
3. Navigate to "API Keys" → "Create API Key"
4. Copy the key (starts with `gsk_...`)
5. Paste into `.env` as `GROQ_API_KEY=gsk_...`

## Verify setup

```bash
# Sanity check: ping each provider
python -c "
import asyncio
from app.llm.providers import get_llm

async def test():
    groq = get_llm('groq')
    r = await groq.complete_text('Say hello in one word', model='llama-3.1-8b-instant', max_tokens=10)
    print(f'Groq: {r.text} ({r.latency_ms}ms)')

    gemini = get_llm('gemini')
    r = await gemini.complete_text('Say hello in one word', model='gemini-2.5-flash', max_tokens=10)
    print(f'Gemini: {r.text} ({r.latency_ms}ms)')

asyncio.run(test())
"
```

Expected output:
```
Groq: Hello (210ms)
Gemini: Hello (450ms)
```

## Free tier limits — practical capacity

| Provider | Daily limit | Avg cost per agent call |
|---|---|---|
| Google AI Studio | 1,500 req/day | 1 req per QC analysis |
| Groq | 1,000 req/day | 1 req per Order/Router/Report |

**Daily capacity for the full system:**
- ~1,500 QC analyses/day (image)
- ~1,000 Order extractions/day
- ~1,000 Router classifications/day (only LLM-fallback ones)
- ~1,000 Report generations/day

For demo + interview purposes (likely <500 calls total), this is more than enough.

## Migration paths (production)

If you outgrow free tiers:

### Option A: Stay on same providers, paid tier
- Google AI Studio paid: ~$0.075 per 1M input tokens (Gemini 2.5 Flash)
- Groq paid: ~$0.59 per 1M tokens (Llama 3.3 70B)

### Option B: Swap to OpenRouter (unified billing)
Edit `app/llm/providers.py`, add an `OpenRouterClient`. Agent code untouched.

### Option C: Self-host with vLLM
For on-premise factory deployment:
- Qwen 3 235B for QC (vision, EU GDPR-compliant)
- Llama 3.3 70B for text agents
- vLLM serves OpenAI-compatible endpoint → minimal code changes

### Option D: Add Claude Haiku 4.5 for premium tier
If a customer wants the highest quality, add `AnthropicClient` and route a portion of traffic. The LLM abstraction layer makes this 1 file of new code.

## Talking point for interview

> "I designed the LLM layer as a provider-agnostic interface. The system runs free in development (Gemini + Groq), but production migration to vLLM or Anthropic requires changing only one file — `app/llm/providers.py`. Agent business logic never touches provider SDKs directly."

This is a **senior-level architecture decision** that recruiters look for in Junior AI Agent candidates.
