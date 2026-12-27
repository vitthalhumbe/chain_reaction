"""Groq LLM configuration, bounded retry, and validated structured-output helper.

All model credentials stay strictly server-side in environment variables / .env.
Never log or emit raw API keys, headers, or unredacted provider errors.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any, TypeVar

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

T = TypeVar("T", bound=BaseModel)

_PROMPTS_DIR = Path(__file__).parent / "prompts"


class LLMConfigError(RuntimeError):
    """Raised when Groq configuration is missing or invalid."""


class LLMInvocationError(RuntimeError):
    """Raised when a Groq call fails after bounded retries (sanitized message)."""


def _load_env() -> None:
    load_dotenv(override=False)


def get_agent_config() -> dict[str, Any]:
    _load_env()
    return {
        "api_key": os.environ.get("GROQ_API_KEY", "").strip(),
        "model": os.environ.get("GROQ_MODEL", "").strip(),
        "reasoning_effort": os.environ.get("GROQ_REASONING_EFFORT", "").strip(),
        "timeout_seconds": max(5, min(120, int(os.environ.get("GROQ_TIMEOUT_SECONDS", "45")))),
        "max_retries": max(0, min(5, int(os.environ.get("GROQ_MAX_RETRIES", "3")))),
        "max_iterations": max(1, min(3, int(os.environ.get("AGENT_MAX_ITERATIONS", "3")))),
        "max_candidates_per_iter": max(1, min(5, int(os.environ.get("AGENT_MAX_CANDIDATES_PER_ITER", "5")))),
    }


def load_prompt(name: str) -> str:
    return (_PROMPTS_DIR / f"{name}.txt").read_text(encoding="utf-8").strip()


def build_llm(config: dict[str, Any] | None = None):
    """Create a configured ChatGroq client. Raises LLMConfigError if unconfigured."""
    cfg = config or get_agent_config()
    api_key = cfg.get("api_key", "")
    model = cfg.get("model", "")
    if not api_key or api_key.startswith("replace_with"):
        raise LLMConfigError("GROQ_API_KEY is not configured on the server.")
    if not model or model.startswith("replace_with"):
        raise LLMConfigError("GROQ_MODEL is not configured on the server.")

    from langchain_groq import ChatGroq

    kwargs: dict[str, Any] = {
        "model": model,
        "api_key": api_key,
        "temperature": 0.1,
        "max_retries": 0,  # retries are handled explicitly below with bounded backoff
        "timeout": float(cfg["timeout_seconds"]),
    }
    effort = str(cfg.get("reasoning_effort", "")).strip().lower()
    if effort in ("low", "medium", "high"):
        kwargs["reasoning_effort"] = effort
    elif model.startswith("openai/gpt-oss"):
        # Keep free-tier TPM usage compact and latency low for reasoning models.
        kwargs["reasoning_effort"] = "low"

    return ChatGroq(**kwargs)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, asyncio.CancelledError):
        return False
    name = type(exc).__name__.lower()
    if "ratelimit" in name or "timeout" in name or "connection" in name or "internalserver" in name:
        return True
    status = getattr(exc, "status_code", None)
    if status in (429, 500, 502, 503, 504):
        return True
    text = str(exc).lower()
    return any(tok in text for tok in ("rate limit", "429", "too many requests", "timed out", "temporarily unavailable"))


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


async def invoke_structured(
    llm: Any,
    schema: type[T],
    system_prompt: str,
    user_payload: dict[str, Any] | str,
    *,
    max_retries: int = 2,
    timeout_seconds: float = 30.0,
) -> T:
    """Invoke an LLM for a Pydantic-validated structured output with bounded retries.

    Tries native `with_structured_output(schema)` first; if the model returns a
    malformed payload or does not support structured mode reliably, performs a
    single bounded JSON-mode correction attempt. Never swallows CancelledError.
    """
    user_text = (
        user_payload
        if isinstance(user_payload, str)
        else json.dumps(user_payload, separators=(",", ":"), ensure_ascii=False)
    )
    schema_hint = json.dumps(schema.model_json_schema(), separators=(",", ":"))
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_text),
    ]

    async def _call_once() -> T:
        if hasattr(llm, "with_structured_output"):
            try:
                structured = llm.with_structured_output(schema)
                async with asyncio.timeout(timeout_seconds):
                    raw = await structured.ainvoke(messages)
                if isinstance(raw, schema):
                    return raw
                return schema.model_validate(raw)
            except (asyncio.CancelledError,):
                raise
            except (ValidationError, ValueError, TypeError, json.JSONDecodeError):
                # Fall through to single bounded JSON correction prompt.
                pass
            except Exception as exc:
                if _is_retryable(exc):
                    raise
                # Non-retryable tool/json-schema mismatch on some Groq models -> try JSON prompt once.
                status = getattr(exc, "status_code", None)
                if status in (401, 403, 404):
                    raise LLMInvocationError(f"Groq API error (HTTP {status}). Check server configuration.") from None

        # Bounded JSON correction attempt
        repair_messages = [
            SystemMessage(
                content=(
                    f"{system_prompt}\n\n"
                    f"Respond with ONLY a single valid JSON object matching this JSON Schema:\n{schema_hint}"
                )
            ),
            HumanMessage(content=user_text),
        ]
        async with asyncio.timeout(timeout_seconds):
            response = await llm.ainvoke(repair_messages)
        content = response.content if hasattr(response, "content") else str(response)
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part) for part in content
            )
        parsed = _extract_json(str(content))
        return schema.model_validate(parsed)

    try:
        async for attempt in AsyncRetrying(
            reraise=True,
            stop=stop_after_attempt(max_retries + 1),
            wait=wait_exponential(multiplier=2.0, min=2.0, max=15.0),
            retry=retry_if_exception(_is_retryable),
        ):
            with attempt:
                return await _call_once()
    except asyncio.CancelledError:
        raise
    except LLMInvocationError:
        raise
    except ValidationError as exc:
        raise LLMInvocationError(f"Model output failed {schema.__name__} validation ({len(exc.errors())} issue(s)).") from None
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        if status == 429 or _is_retryable(exc):
            raise LLMInvocationError("Groq rate limit or timeout reached after retries.") from None
        raise LLMInvocationError(f"Groq invocation failed ({type(exc).__name__}).") from None
