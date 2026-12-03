"""Explanation service that can also use RAG passages.

Without passages it behaves exactly like ExplanationService (prompt explain_v1). With passages it uses
prompt explain_v2_rag, then reads which passages the explanation cites ([A], [B]...).
Same pipeline as ExplanationService: one LLM call, JSON parsing, schema validation, evidence validation.
"""

import re
from dataclasses import dataclass

from pydantic import ValidationError

from backend.llm.LLMadapter import LLMAdapter
from backend.llm.explainer import (
    ExplanationError, ExplanationResult, ExplanationService, _extract_evidence_facts, _parse_json_response,
)
from backend.llm.explanation_schema import Explanation
from backend.llm.explanation_validator import Issue, check_explanation
from backend.llm.prompts_rag import PROMPT_VERSION_RAG, ReferencePassage, build_rag_prompt

_CITATION = re.compile(r"\[([A-Z])\]")       # any capital letter: a letter that was not provided is reported


@dataclass
class RagExplanationResult:
    result: ExplanationResult
    cited_labels: list[str]          # labels of the provided passages that the text cites, in order of appearance


def _texts(explanation: Explanation) -> list[str]:
    texts = [explanation.summary, *explanation.observations, explanation.cannot_conclude]
    for check in explanation.checks:
        texts += [check.action, check.reason]
    if explanation.reliability_note:
        texts.append(explanation.reliability_note)
    return texts


def read_citations(explanation: Explanation, passages: list[ReferencePassage]) -> tuple[list[str], list[Issue]]:
    """Labels cited by the explanation, and an issue for each label that was not provided."""
    provided = {p.label for p in passages}
    cited: list[str] = []
    unknown: list[str] = []
    for text in _texts(explanation):
        for label in _CITATION.findall(text):
            target = cited if label in provided else unknown
            if label not in target:
                target.append(label)
    issues = []
    if unknown:
        issues.append(Issue(code="unknown_source_reference",
                            detail="The explanation cites passage(s) that were not provided: "
                                   + ", ".join(f"[{label}]" for label in unknown)))
    return cited, issues


class RagExplanationService:
    def __init__(self, adapter: LLMAdapter):
        self.adapter = adapter

    def explain(self, evidence: dict, passages: list[ReferencePassage] | None = None,
                language: str = "fr") -> RagExplanationResult:
        if not passages:
            return RagExplanationResult(ExplanationService(self.adapter).explain(evidence, language), [])

        system, user = build_rag_prompt(evidence, passages, language)
        response = self.adapter.generate(system=system, user=user)       # LLMError propagates to the caller
        parsed = _parse_json_response(response.text)
        try:
            explanation = Explanation.model_validate(parsed)
        except ValidationError:
            raise ExplanationError("The LLM response does not respect the explanation schema.") from None

        issues = check_explanation(explanation=explanation, evidence=evidence)
        cited, citation_issues = read_citations(explanation, passages)
        result = ExplanationResult(
            explanation=explanation, prompt_version=PROMPT_VERSION_RAG, model=response.model,
            input_tokens=response.input_tokens, output_tokens=response.output_tokens,
            total_tokens=response.total_tokens, latency_seconds=response.latency_seconds,
            issues=[*issues, *citation_issues], facts=_extract_evidence_facts(evidence))
        return RagExplanationResult(result, cited)
