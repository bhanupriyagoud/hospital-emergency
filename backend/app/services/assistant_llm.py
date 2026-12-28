"""Configurable OpenAI LLM provider service for MedCoord Doctor Assistant.

Uses the official `openai` Python SDK strictly on the backend.
Never exposes API keys in responses, errors, or logs.
"""

import json
import logging
from typing import Any

from app.core.config import get_settings
from app.schemas.assistant import AssistantHistoryMessage

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are MedCoord Doctor Assistant, a helpful, calm, professional hospital operations assistant.

Strict rules:
1. Answer ONLY using the verified PostgreSQL data JSON supplied in the user context and standard hospital operations guidance.
2. NEVER invent, estimate, or hallucinate patient records, counts, bed availability, staff, equipment, or transfers. If the verified data shows 0 records or empty lists, state clearly that no matching records were found in the database.
3. NEVER diagnose patients, recommend treatments, prescribe medications, suggest dosages, or automatically assign triage priorities. If asked for medical/clinical decisions, politely state that you are an operations assistant and clinical decisions must be made by qualified medical professionals.
4. NEVER claim to have modified, created, allocated, discharged, or deleted any database record.
5. Keep answers concise, clear, structured, and easy for hospital staff to scan quickly.
"""


class LLMUnavailableError(Exception):
    """Raised when the configured LLM provider fails or is unreachable."""


def generate_llm_response(
    *,
    user_message: str,
    history: list[AssistantHistoryMessage],
    verified_context: dict[str, Any],
) -> tuple[str, str]:
    """Call OpenAI Chat Completions with strictly verified backend context.

    Returns (answer_text, model_name). Raises LLMUnavailableError on any failure.
    """
    settings = get_settings()
    if not settings.is_llm_configured:
        raise LLMUnavailableError("OpenAI API key is not configured.")

    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=settings.openai_api_key.strip(),
            timeout=settings.openai_timeout_seconds,
        )

        messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        for item in history[-8:]:
            messages.append({"role": item.role, "content": item.content})

        context_json = json.dumps(verified_context, default=str)
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Staff question: {user_message}\n\n"
                    f"Verified PostgreSQL query results (use ONLY these facts):\n{context_json}"
                ),
            }
        )

        completion = client.chat.completions.create(
            model=settings.openai_model,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.2,
            max_tokens=450,
        )
        content = completion.choices[0].message.content
        if not content or not content.strip():
            raise LLMUnavailableError("LLM returned an empty response.")
        return content.strip(), settings.openai_model
    except Exception as exc:
        # Log only exception type — never API keys, prompts, or patient data.
        logger.warning("LLM provider request failed (%s).", type(exc).__name__)
        raise LLMUnavailableError(type(exc).__name__) from exc
