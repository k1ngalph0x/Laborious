from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TypeVar

import ollama
from pydantic import BaseModel, ValidationError
from app.config import settings

T = TypeVar("T", bound = BaseModel)

client = ollama.Client(host = settings.ollama_host, timeout = 120)

@dataclass
class LLMCallMeta:
    provider: str
    model: str
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    attempts: int = 0


def _call_ollama(
        prompt: str,
        schema: type[BaseModel],
        meta: LLMCallMeta
) -> str:

    start = time.perf_counter()
    response = client.chat(
        model = settings.llm_model,
        messages = [{
            "role": "user",
            "content": prompt
        }],
        format = schema.model_json_schema(),
        options = {"temperature": 0},
    )

    meta.latency_ms += (time.perf_counter() - start) * 1000
    meta.prompt_tokens += response.prompt_eval_count or 0
    meta.completion_tokens += response.eval_count or 0
    meta.attempts +=1

    return response.message.content or ""



def generate_structured(
        prompt: str, 
        schema: type[T]
        ) -> tuple[T, LLMCallMeta]:
    
    if settings.llm_provider != "ollama":
        raise NotImplementedError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")

    meta = LLMCallMeta(provider = settings.llm_provider, model = settings.llm_model)
    current_prompt = prompt
    last_error: ValidationError | None = None

    for _ in range(2):
        raw_text = _call_ollama(current_prompt, schema, meta)
        try:
            return schema.model_validate_json(raw_text), meta
        except ValidationError as exc:
            last_error = exc
            current_prompt = (
                f"{prompt}\n\n"
                "Your previous response failed JSON schema validation.\n"
                f"Validation error:\n{exc}\n"
                "Return ONLY valid JSON matching the required schema."
            )

    raise ValueError(
        f"Structured output failed validation for {schema.__name__} after retry: {last_error}"
    ) from last_error
    