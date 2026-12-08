"""The Groq chat call, wrapped as a `Complete` function so tests can swap in a fake.

Default model: openai/gpt-oss-120b, which supports strict JSON-schema output on Groq (the plan
can't come back malformed). Other models fall back to JSON-object mode, with the plan still
checked by pydantic and `to_request`. Set GROQ_MODEL to change it.
"""
from __future__ import annotations

import json

from insightflow.ai.planner import Complete, Completion

DEFAULT_MODEL = "openai/gpt-oss-120b"
STRICT_SCHEMA_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
TIMEOUT_S = 20


def groq_complete(api_key: str, model: str = DEFAULT_MODEL, max_retries: int = 1) -> Complete:
    from groq import Groq

    client = Groq(api_key=api_key, timeout=TIMEOUT_S, max_retries=max_retries)

    def complete(system: str, user: str, schema: dict | None) -> Completion:
        kw: dict = {}
        if schema is not None:
            if model in STRICT_SCHEMA_MODELS:
                kw["response_format"] = {"type": "json_schema",
                                         "json_schema": {"name": "metric_request", "strict": True, "schema": schema}}
            else:
                kw["response_format"] = {"type": "json_object"}
                system += "\n\nReply with one JSON object matching this schema:\n" + json.dumps(schema)
        if model.startswith("openai/gpt-oss"):
            kw["reasoning_effort"] = "low"
        r = client.chat.completions.create(
            model=model, temperature=0, max_completion_tokens=2048,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kw)
        return Completion(r.choices[0].message.content or "", r.usage.total_tokens if r.usage else None)

    return complete
