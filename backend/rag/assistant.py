"""The assistant facade (milestones 4.6 and 4.7): the one object the API will call.

    explain_event(evidence)  explanation of one event, with the sources that support each check
    ask(question)            general question answered from the corpus, or an honest refusal
    handle(question)         routes the question: data questions are COMPUTED, general ones go to ask()

What this module guarantees, whatever the language model writes:
- facts about events, incidents and counts come from the data, never from the model;
- the score and the priority are copied from the evidence record;
- the sources shown (title, link, page) come from the passages that were really retrieved;
- when no passage is relevant enough, the model is not called and the answer is a refusal;
- problems found in an answer are reported (`issues`), never hidden.

What it does NOT guarantee: that the retrieved passages are the right ones. The similarity search is
imperfect (see `retrieval_hit_at_3` in config/rag.json), so every answer built from passages carries a warning.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from backend.llm.LLMadapter import LLMAdapter
from backend.llm.evidence_schema import Evidence
from backend.llm.explainer import ExplanationError, ExplanationService
from backend.llm.explanation_validator import Issue
from backend.rag.grounded import (ASK_PROMPT_VERSION, GROUNDED_PROMPT_VERSION, GroundedCheck, GroundedExplanation,
                                  RagAnswer, build_ask_prompt, build_grounded_prompt, check_grounded_explanation,
                                  check_rag_answer, is_hard, parse_json_object)
from backend.rag.retrieval_query import build_retrieval_query
from backend.rag.retrieval_service import RetrievalResult, RetrievalService, SourceRef
from backend.rag.router import Intent, route
from backend.rag.structured import StructuredQueryError, StructuredQueryService
from pydantic import ValidationError

MESSAGES = {
    "fr": {
        "insufficient": "La base de connaissances ne contient pas assez d'information pour répondre à cette question.",
        "no_passages_note": "Aucun passage de la base de connaissances n'est assez pertinent : les vérifications ci-dessous viennent des seules preuves de l'événement et ne sont pas sourcées.",
        "retrieval_warning": "Les sources viennent d'une recherche par similarité dont la fiabilité est limitée (hit@3 mesuré : {pct} % sur le jeu d'évaluation) : vérifiez-les dans les documents avant de vous y fier.",
        "retrieval_warning_unmeasured": "Les sources viennent d'une recherche par similarité dont la fiabilité n'est pas établie : vérifiez-les dans les documents avant de vous y fier.",
        "hard_issues": "Cette réponse contient des éléments non vérifiés (voir issues) : ne l'utilisez pas sans relecture.",
        "unsupported": "Cette question de données ne peut pas être calculée : {reason}",
        "no_data": "Les données nécessaires pour répondre à cette question ne sont pas disponibles.",
    },
    "en": {
        "insufficient": "The knowledge base does not contain enough information to answer this question.",
        "no_passages_note": "No passage of the knowledge base is relevant enough: the checks below come only from the event evidence and are not sourced.",
        "retrieval_warning": "Sources come from a similarity search of limited reliability (measured hit@3: {pct}% on the evaluation set): check them in the documents before relying on them.",
        "retrieval_warning_unmeasured": "Sources come from a similarity search whose reliability is not established: check them in the documents before relying on them.",
        "hard_issues": "This answer contains unverified elements (see issues): do not use it without review.",
        "unsupported": "This data question cannot be computed: {reason}",
        "no_data": "The data needed to answer this question is not available.",
    },
}


@dataclass(frozen=True)
class AssistantConfig:
    retrieval_hit_at_3: float | None = None        # measured on the evaluation set; shown in every sourced answer

    @classmethod
    def from_json(cls, path) -> "AssistantConfig":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(retrieval_hit_at_3=data.get("retrieval_hit_at_3"))


@dataclass
class GroundedResult:
    explanation: GroundedExplanation
    sources: list[SourceRef]                       # only the passages the explanation really cites
    issues: list[Issue]
    facts: dict                                    # copied from the evidence record
    warnings: list[str]
    prompt_version: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_seconds: float | None = None
    best_score: float | None = None
    retrieved_ids: list[str] = field(default_factory=list)
    used_fallback: bool = False                    # True when no passage was relevant and the evidence-only explanation was used

    @property
    def has_hard_issues(self) -> bool:
        return any(is_hard(i) for i in self.issues)


@dataclass
class AssistantAnswer:
    kind: str                                      # "knowledge", "structured", "event", "incident" or "unsupported"
    text: str
    sources: list[SourceRef] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    insufficient_information: bool = False
    table: list[dict] | None = None
    facts: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def has_hard_issues(self) -> bool:
        return any(is_hard(i) for i in self.issues)


class AssistantService:
    def __init__(self, retrieval: RetrievalService, adapter: LLMAdapter, structured: StructuredQueryService | None = None,
                 config: AssistantConfig | None = None):
        self._retrieval = retrieval
        self._adapter = adapter
        self._structured = structured
        self._config = config or AssistantConfig()

    # -------------------------------------------------------------- helpers

    @staticmethod
    def _language(language: str) -> str:
        if language not in MESSAGES:
            raise ValueError(f"Unsupported language: {language}. Supported languages: fr, en.")
        return language

    def _warnings(self, language: str, issues: list[Issue], sourced: bool) -> list[str]:
        warnings = []
        if sourced:
            hit = self._config.retrieval_hit_at_3
            warnings.append(MESSAGES[language]["retrieval_warning"].format(pct=round(hit * 100)) if hit is not None
                            else MESSAGES[language]["retrieval_warning_unmeasured"])
        if any(is_hard(i) for i in issues):
            warnings.append(MESSAGES[language]["hard_issues"])
        return warnings

    @staticmethod
    def _cited_sources(result: RetrievalResult, cited_ids) -> list[SourceRef]:
        wanted = set(cited_ids)
        return [ref for ref in result.references if ref.passage_id in wanted]

    # -------------------------------------------------------------- 4.6: explain an event

    def explain_event(self, evidence: dict, language: str = "fr") -> GroundedResult:
        """Explain one event. Sources are used only if a passage is relevant enough; otherwise the explanation
        is built from the evidence alone and says so."""
        language = self._language(language)
        try:
            Evidence.model_validate(evidence)
        except ValidationError:
            raise ExplanationError("The evidence record is invalid.") from None            # before any LLM call

        facts = {"event_id": evidence["event_id"], "priority_level": evidence["priority"]["level"],
                 "priority_points": evidence["priority"]["points"], "max_score": evidence["detection"]["max_score"],
                 "category_label": evidence["category"]["label"]}
        retrieval = self._retrieval.retrieve(build_retrieval_query(evidence))

        if retrieval.insufficient:
            base = ExplanationService(self._adapter).explain(evidence, language)
            e = base.explanation
            explanation = GroundedExplanation(
                summary=e.summary, observations=e.observations, cannot_conclude=e.cannot_conclude,
                checks=[GroundedCheck(action=c.action, reason=c.reason, source_ids=[]) for c in e.checks],
                reliability_note=e.reliability_note, sources_note=MESSAGES[language]["no_passages_note"])
            return GroundedResult(explanation=explanation, sources=[], issues=list(base.issues), facts=facts,
                                  warnings=self._warnings(language, base.issues, sourced=False),
                                  prompt_version=base.prompt_version, model=base.model, input_tokens=base.input_tokens,
                                  output_tokens=base.output_tokens, total_tokens=base.total_tokens,
                                  latency_seconds=base.latency_seconds, best_score=retrieval.best_score, used_fallback=True)

        system, user = build_grounded_prompt(evidence, retrieval.passages, language)
        response = self._adapter.generate(system=system, user=user)              # LLMError propagates
        parsed = parse_json_object(response.text)
        try:
            explanation = GroundedExplanation.model_validate(parsed)
        except ValidationError:
            raise ExplanationError("The LLM response does not respect the grounded explanation schema.") from None

        issues = check_grounded_explanation(explanation, evidence, retrieval.passages)
        cited = [sid for check in explanation.checks for sid in check.source_ids]
        return GroundedResult(explanation=explanation, sources=self._cited_sources(retrieval, cited), issues=issues,
                              facts=facts, warnings=self._warnings(language, issues, sourced=True),
                              prompt_version=GROUNDED_PROMPT_VERSION, model=response.model,
                              input_tokens=response.input_tokens, output_tokens=response.output_tokens,
                              total_tokens=response.total_tokens, latency_seconds=response.latency_seconds,
                              best_score=retrieval.best_score, retrieved_ids=[p.id for p in retrieval.passages])

    # -------------------------------------------------------------- 4.6: a general question

    def ask(self, question: str, language: str = "fr", evidence: dict | None = None) -> AssistantAnswer:
        """Answer a general question from the corpus. With no relevant passage the model is NOT called."""
        language = self._language(language)
        retrieval = self._retrieval.retrieve(question)                            # an empty question raises ValueError
        metadata = {"best_score": retrieval.best_score, "rejected_below_threshold": retrieval.rejected_below_threshold,
                    "retrieved_ids": [p.id for p in retrieval.passages], "route": "knowledge"}

        if retrieval.insufficient:
            metadata["reason"] = retrieval.reason
            return AssistantAnswer(kind="knowledge", text=MESSAGES[language]["insufficient"], insufficient_information=True,
                                   metadata=metadata)

        system, user = build_ask_prompt(question, retrieval.passages, language, evidence)
        response = self._adapter.generate(system=system, user=user)
        try:
            answer = RagAnswer.model_validate(parse_json_object(response.text))
        except ValidationError:
            raise ExplanationError("The LLM response does not respect the answer schema.") from None

        issues = check_rag_answer(answer, retrieval.passages, evidence)
        metadata.update(prompt_version=ASK_PROMPT_VERSION, model=response.model, input_tokens=response.input_tokens,
                        output_tokens=response.output_tokens, total_tokens=response.total_tokens,
                        latency_seconds=response.latency_seconds)
        sources = [] if answer.insufficient_information else self._cited_sources(retrieval, answer.source_ids)
        return AssistantAnswer(kind="knowledge", text=answer.answer, sources=sources, issues=issues,
                               insufficient_information=answer.insufficient_information,
                               warnings=self._warnings(language, issues, sourced=bool(sources)), metadata=metadata)

    # -------------------------------------------------------------- 4.7: route a free question

    def handle(self, question: str, language: str = "fr") -> AssistantAnswer:
        """Send the question where it belongs. Data questions are computed; the model is not involved."""
        language = self._language(language)
        routed = route(question)
        if routed.intent is Intent.KNOWLEDGE:
            return self.ask(question, language)

        metadata = {"route": routed.intent.value, "params": routed.params}
        if self._structured is None:
            return AssistantAnswer(kind="unsupported", text=MESSAGES[language]["no_data"], insufficient_information=True,
                                   metadata=metadata)
        try:
            computed = self._structured.answer(routed.params, language)
        except StructuredQueryError as exc:
            return AssistantAnswer(kind="unsupported", text=MESSAGES[language]["unsupported"].format(reason=exc),
                                   insufficient_information=True, metadata=metadata)
        metadata["description"] = computed.description
        kind = routed.intent.value if routed.intent in (Intent.EVENT, Intent.INCIDENT) else "structured"
        return AssistantAnswer(kind=kind, text=computed.text, table=computed.table or None, facts=computed.facts,
                               insufficient_information=not computed.found, metadata=metadata)
