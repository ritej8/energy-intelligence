
"""
Explanation service for EnergyGuard.

Orchestrates prompt construction, LLM generation,
JSON parsing, schema validation and evidence validation.
"""

import json

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from backend.llm.LLMadapter import LLMAdapter, LLMResponse
from backend.llm.explanation_schema import Explanation
from backend.llm.explanation_validator import Issue, check_explanation
from backend.llm.prompts import (
    PROMPT_VERSION,
    build_explanation_prompt,
)


class ExplanationError(Exception):
    """Raised when the LLM output cannot be parsed or validated."""


@dataclass
class ExplanationResult:
    explanation: Explanation
    prompt_version: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    latency_seconds: float | None
    issues: list[Issue]
    facts: dict[str, Any]


def _parse_json_response(text: str) -> dict:
    """Parse raw JSON or JSON surrounded by a Markdown code fence."""

    if not isinstance(text, str):
        raise ExplanationError("The LLM response must be text.")

    content = text.strip()

    if content.startswith("```"):
        lines = content.splitlines()

        if len(lines) < 3 or lines[-1].strip() != "```":
            raise ExplanationError("Invalid JSON code fence.")

        if lines[0].strip().lower() not in ("```", "```json"):
            raise ExplanationError("Unsupported code fence.")

        content = "\n".join(lines[1:-1]).strip()

    try:
        parsed = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        raise ExplanationError("The LLM response is not valid JSON.") from None

    if not isinstance(parsed, dict):
        raise ExplanationError("The LLM response must be a JSON object.")

    return parsed


def _find_value_by_keys(data: Any, candidate_keys: set[str]):
    """Find a value recursively using candidate dictionary keys."""

    if isinstance(data, Mapping):
        for key, value in data.items():
            normalized = str(key).lower().replace("-", "_")
            if normalized in candidate_keys:
                return value

        for value in data.values():
            result = _find_value_by_keys(value, candidate_keys)
            if result is not None:
                return result

    elif isinstance(data, (list, tuple)):
        for item in data:
            result = _find_value_by_keys(item, candidate_keys)
            if result is not None:
                return result

    return None


def _extract_evidence_facts(evidence: dict) -> dict[str, Any]:
    """
    Extract trusted priority and score from the evidence.
    Never use LLM-generated values for these fields.
    """

    priority = evidence.get("priority")

    if isinstance(priority, Mapping):
        priority_level = (
            priority.get("priority_level")
            or priority.get("level")
            or priority.get("label")
        )
    elif isinstance(priority, str):
        priority_level = priority
    else:
        priority_level = None

    if priority_level is None:
        priority_level = _find_value_by_keys(
            evidence, {"priority_level"}
        )

    detection = evidence.get("detection", {})

    max_score = _find_value_by_keys(
        detection,
        {"max_score", "score_max", "maximum_score", "max_anomaly_score"}
    )

    if max_score is None:
        max_score = _find_value_by_keys(
            evidence,
            {"max_score", "score_max", "maximum_score", "max_anomaly_score"}
        )

    return {
        "priority_level": priority_level,
        "max_score": max_score
    }


class ExplanationService:
    """Provider-independent service for evidence-based explanations."""

    def __init__(self, adapter: LLMAdapter):
        self.adapter = adapter

    def explain(
        self,
        evidence: dict,
        language: str = "fr"
    ) -> ExplanationResult:

        # 1. Construct separate system and user messages.
        system, user = build_explanation_prompt(
            evidence=evidence,
            language=language
        )

        # 2. Exactly one LLM call.
        # LLMError deliberately propagates to the caller.
        response: LLMResponse = self.adapter.generate(
            system=system,
            user=user
        )

        # 3. Parse the LLM's JSON.
        parsed = _parse_json_response(response.text)

        # 4. Validate its structure.
        try:
            explanation = Explanation.model_validate(parsed)
        except ValidationError:
            raise ExplanationError(
                "The LLM response does not respect the explanation schema."
            ) from None

        # 5. Verify claims against the original evidence.
        # A detected issue does not discard the explanation.
        issues = check_explanation(
            explanation=explanation,
            evidence=evidence
        )

        # 6. Obtain trusted metadata directly from the evidence.
        facts = _extract_evidence_facts(evidence)

        # 7. Return the complete result.
        return ExplanationResult(
            explanation=explanation,
            prompt_version=PROMPT_VERSION,
            model=response.model,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            total_tokens=response.total_tokens,
            latency_seconds=response.latency_seconds,
            issues=issues,
            facts=facts
        )
