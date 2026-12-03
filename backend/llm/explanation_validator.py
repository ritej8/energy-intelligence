
"""
Validation of LLM-generated explanations against EnergyGuard evidence.

Responsibilities:
- Detect numbers absent from the evidence.
- Detect unqualified causal claims.
- Accept decimal commas and supported percentage conversions.
- Ignore numbers that are part of dates and timestamps when
  those numbers are present in the evidence.
- Validate reliability notes against an available track record.
"""

import re

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.llm.explanation_schema import Explanation


@dataclass(frozen=True)
class Issue:
    """A validation problem detected in an explanation."""

    code: str
    detail: str


# Extract integers, decimal numbers and percentages.
# Decimal commas and decimal dots are both supported.
_NUMBER_PATTERN = re.compile(
    r"(?<!\d)\d+(?:[.,]\d+)?\s*%?"
)


# Expressions that indicate a cause is being presented as certain.
_CAUSAL_PATTERNS = [
    # French: "est causée par", "est due à", etc.
    re.compile(
        r"\b(?:est|sont|a été|ont été)\s+"
        r"(?:directement\s+)?"
        r"(?:causée?s?|provoquée?s?|due?s?|dûe?s?|attribuée?s?)\s+"
        r"(?:par|à)\b",
        re.IGNORECASE
    ),

    # French: "provient de", "résulte de", "s'explique par".
    re.compile(
        r"\b(?:provient|proviennent|résulte|résultent|"
        r"découle|découlent)\s+de\b|"
        r"\b(?:s'explique|s'expliquent)\s+par\b",
        re.IGNORECASE
    ),

    # English: "was caused by", "is due to", etc.
    re.compile(
        r"\b(?:is|are|was|were)\s+"
        r"(?:directly\s+)?"
        r"(?:caused by|due to|attributed to|the result of)\b|"
        r"\bcaused by\b",
        re.IGNORECASE
    ),

    # Explicit certainty: "C'est clairement une panne".
    re.compile(
        r"\bc['’]est\s+clairement\s+(?:un|une|le|la|l['’])|"
        r"\b(?:is|was)\s+clearly\s+(?:a|an|the)\b",
        re.IGNORECASE
    ),
]


# Words that indicate uncertainty or a possibility.
# They prevent a possible cause from being flagged as confirmed.
_HEDGED_PATTERN = re.compile(
    r"\b(?:"
    r"pourrait|pourraient|pourrais|pourrions|"
    r"peut|peuvent|"
    r"possible|possiblement|éventuellement|"
    r"could|may|might|possibly|potentially|"
    r"compatible"
    r")\b|"
    r"\bcompatible\s+avec\b|"
    r"\bcompatible\s+with\b|"
    r"\bsusceptible\s+de\b",
    re.IGNORECASE
)


# Split text into sentences to avoid a hedge in one sentence
# hiding a confirmed causal claim in another sentence.
_SENTENCE_SEPARATOR = re.compile(r"(?<=[.!?])\s+|\n+")


def _extract_number_tokens(text: str) -> list[tuple[Decimal, bool, str]]:
    """
    Extract numerical tokens from text.

    Each result contains:
        (numeric_value, is_percentage, original_token)

    Examples:
        "251,5" -> (Decimal("251.5"), False, "251,5")
        "92,9 %" -> (Decimal("92.9"), True, "92,9 %")
    """

    results = []

    for match in _NUMBER_PATTERN.finditer(text):
        original = match.group(0).strip()

        is_percentage = original.endswith("%")

        numeric_text = original.rstrip("%").strip()
        numeric_text = numeric_text.replace(",", ".")

        try:
            number = Decimal(numeric_text)
        except InvalidOperation:
            continue

        results.append(
            (number, is_percentage, original)
        )

    return results


def _collect_numbers(value: Any) -> set[Decimal]:
    """
    Recursively collect numbers from a dictionary, list or scalar.

    Strings are also inspected, so timestamps such as
    '2016-01-20T03:00:00' contribute their numerical components.
    """

    numbers = set()

    if value is None or isinstance(value, bool):
        return numbers

    if isinstance(value, Mapping):
        for nested_value in value.values():
            numbers.update(_collect_numbers(nested_value))

    elif isinstance(value, (list, tuple, set)):
        for nested_value in value:
            numbers.update(_collect_numbers(nested_value))

    elif isinstance(value, (int, float, Decimal)):
        try:
            numbers.add(Decimal(str(value)))
        except InvalidOperation:
            pass

    elif isinstance(value, str):
        for number, is_percentage, _ in _extract_number_tokens(value):
            numbers.add(number)

            # A percentage in evidence may also represent a ratio.
            if is_percentage and Decimal("0") <= number <= Decimal("100"):
                numbers.add(number / Decimal("100"))

    return numbers


def _number_is_supported(
    number: Decimal,
    is_percentage: bool,
    evidence_numbers: set[Decimal]
) -> bool:
    """
    Check whether a number is supported by the evidence.

    Decimal commas are already normalized by _extract_number_tokens.

    A percentage such as 92.9% may match an evidence ratio of 0.929.
    No rounding is performed.
    """

    # Exact numerical match.
    if number in evidence_numbers:
        return True

    # Allow a percentage to represent a ratio between 0 and 1.
    if is_percentage and Decimal("0") <= number <= Decimal("100"):
        ratio = number / Decimal("100")

        if ratio in evidence_numbers:
            return True

    return False


def _get_field(obj: Any, field: str, default=None):
    """Read a field from either a Pydantic model or a dictionary."""

    if isinstance(obj, Mapping):
        return obj.get(field, default)

    return getattr(obj, field, default)


def _explanation_texts(
    explanation: Explanation,
    include_reliability: bool = False
) -> list[tuple[str, str]]:
    """Return the textual fields that need validation."""

    texts = []

    summary = _get_field(explanation, "summary")
    if isinstance(summary, str):
        texts.append(("summary", summary))

    observations = _get_field(explanation, "observations", [])

    for index, observation in enumerate(observations):
        if isinstance(observation, str):
            texts.append((f"observations[{index}]", observation))

    cannot_conclude = _get_field(explanation, "cannot_conclude")

    if isinstance(cannot_conclude, str):
        texts.append(("cannot_conclude", cannot_conclude))

    checks = _get_field(explanation, "checks", [])

    for index, check in enumerate(checks):
        action = _get_field(check, "action")
        reason = _get_field(check, "reason")

        if isinstance(action, str):
            texts.append((f"checks[{index}].action", action))

        if isinstance(reason, str):
            texts.append((f"checks[{index}].reason", reason))

    if include_reliability:
        note = _get_field(explanation, "reliability_note")

        if isinstance(note, str):
            texts.append(("reliability_note", note))

    return texts


def _find_track_record(evidence: Any):
    """
    Find a key named 'track_record' anywhere in the evidence.

    The track record may be nested in the evidence structure.
    """

    if isinstance(evidence, Mapping):

        if "track_record" in evidence:
            return evidence["track_record"]

        for value in evidence.values():
            result = _find_track_record(value)

            if result is not None:
                return result

    elif isinstance(evidence, (list, tuple)):
        for value in evidence:
            result = _find_track_record(value)

            if result is not None:
                return result

    return None


def _has_causal_claim(text: str) -> bool:
    """
    Detect an unqualified causal claim.

    Hedged sentences containing expressions such as 'could',
    'pourrait' or 'compatible avec' are not flagged.
    """

    sentences = _SENTENCE_SEPARATOR.split(text)

    for sentence in sentences:

        has_causal_expression = any(
            pattern.search(sentence)
            for pattern in _CAUSAL_PATTERNS
        )

        if not has_causal_expression:
            continue

        is_hedged = bool(
            _HEDGED_PATTERN.search(sentence)
        )

        if not is_hedged:
            return True

    return False


def check_explanation(
    explanation: Explanation,
    evidence: dict
) -> list[Issue]:
    """
    Validate an explanation against its evidence record.

    Returns:
        A list of Issue objects.
        An empty list means no problem was detected.

    Issue codes:
        number_not_in_evidence
        causal_claim
        reliability_not_in_evidence
        reliability_number_not_in_track_record
    """

    issues: list[Issue] = []

    # ---------------------------------------------------------
    # 1. Check numbers against the complete evidence record.
    # ---------------------------------------------------------

    evidence_numbers = _collect_numbers(evidence)

    unsupported_numbers = []

    # Reliability notes are checked separately against track_record.
    for field, text in _explanation_texts(
        explanation,
        include_reliability=False
    ):

        for number, is_percentage, original in _extract_number_tokens(text):

            if not _number_is_supported(
                number,
                is_percentage,
                evidence_numbers
            ):
                unsupported_numbers.append(
                    f"{original!r} in {field}"
                )

    # Aggregate unsupported numbers into one Issue.
    if unsupported_numbers:
        unique_numbers = list(dict.fromkeys(unsupported_numbers))

        issues.append(
            Issue(
                code="number_not_in_evidence",
                detail=(
                    "The following numbers were not found in the evidence: "
                    + ", ".join(unique_numbers)
                )
            )
        )

    # ---------------------------------------------------------
    # 2. Detect confirmed causal claims.
    # ---------------------------------------------------------

    for field, text in _explanation_texts(
        explanation,
        include_reliability=True
    ):

        if _has_causal_claim(text):
            issues.append(
                Issue(
                    code="causal_claim",
                    detail=(
                        f"An unqualified causal claim was detected "
                        f"in {field}: {text}"
                    )
                )
            )

    # ---------------------------------------------------------
    # 3. Validate the reliability note.
    # ---------------------------------------------------------

    reliability_note = _get_field(
        explanation,
        "reliability_note"
    )

    if reliability_note is not None:

        track_record = _find_track_record(evidence)

        # A reliability statement is not allowed without a history.
        if track_record is None:

            issues.append(
                Issue(
                    code="reliability_not_in_evidence",
                    detail=(
                        "A reliability note was provided, but the "
                        "evidence contains no track_record."
                    )
                )
            )

        else:
            track_record_numbers = _collect_numbers(track_record)

            unsupported_reliability_numbers = []

            for number, is_percentage, original in _extract_number_tokens(
                reliability_note
            ):

                if not _number_is_supported(
                    number,
                    is_percentage,
                    track_record_numbers
                ):
                    unsupported_reliability_numbers.append(original)

            if unsupported_reliability_numbers:

                unique_values = list(
                    dict.fromkeys(unsupported_reliability_numbers)
                )

                issues.append(
                    Issue(
                        code="reliability_number_not_in_track_record",
                        detail=(
                            "The following reliability values are not "
                            "supported by the track_record: "
                            + ", ".join(unique_values)
                        )
                    )
                )

    return issues
# =============================================================== 4. explainer


def test_service_returns_explanation_and_metadata(
    golden,
    evidence_records
):
    from backend.llm.explainer import ExplanationService

    event_id = 1227
    evidence = evidence_records[event_id]

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            _golden_json(golden, event_id)
        )
    )

    service = ExplanationService(adapter=fake)

    result = service.explain(evidence, language="fr")

    assert result.explanation.summary == golden[event_id]["explanation"]["summary"]

    assert result.prompt_version == "explain_v1"
    assert result.model == "fake-gemini-model"

    assert result.input_tokens == 120
    assert result.output_tokens == 80
    assert result.total_tokens == 200

    assert result.latency_seconds == 0.45
    assert isinstance(result.issues, list)
    assert isinstance(result.facts, dict)


def test_service_sends_system_and_user_separately(
    golden,
    evidence_records
):
    import json

    from backend.llm.explainer import ExplanationService

    event_id = 1227
    evidence = evidence_records[event_id]

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            _golden_json(golden, event_id)
        )
    )

    service = ExplanationService(fake)

    service.explain(evidence, language="fr")

    assert len(fake.calls) == 1

    call = fake.calls[0]

    # The system message contains the prompt rules.
    assert "explain_v1" in call["system"]

    # The user message contains the evidence as JSON.
    parsed_user = json.loads(call["user"])

    assert parsed_user == evidence
    assert parsed_user["event_id"] == event_id


def test_json_inside_a_code_fence_is_parsed(
    golden,
    evidence_records
):
    from backend.llm.explainer import ExplanationService

    event_id = 1227

    json_text = _golden_json(golden, event_id)

    fenced_response = (
        "```json\n"
        + json_text
        + "\n```"
    )

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(fenced_response)
    )

    service = ExplanationService(fake)

    result = service.explain(
        evidence_records[event_id],
        language="fr"
    )

    assert result.explanation.summary == golden[event_id]["explanation"]["summary"]


def test_invalid_json_raises_explanation_error(evidence_records):
    from backend.llm.explainer import (
        ExplanationError,
        ExplanationService
    )

    event_id = 1227

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            "I think the cause is an equipment failure."
        )
    )

    service = ExplanationService(fake)

    with pytest.raises(ExplanationError):
        service.explain(
            evidence_records[event_id],
            language="fr"
        )


def test_schema_violation_raises_explanation_error(
    golden,
    evidence_records
):
    from copy import deepcopy
    import json

    from backend.llm.explainer import (
        ExplanationError,
        ExplanationService
    )

    event_id = 1227

    invalid = deepcopy(golden[event_id]["explanation"])

    # The schema requires between 2 and 4 checks.
    invalid["checks"] = []

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            json.dumps(invalid, ensure_ascii=False)
        )
    )

    service = ExplanationService(fake)

    with pytest.raises(ExplanationError):
        service.explain(
            evidence_records[event_id],
            language="fr"
        )


def test_issues_are_reported_not_hidden(
    golden,
    evidence_records
):
    from copy import deepcopy
    import json

    from backend.llm.explainer import ExplanationService

    event_id = 1227

    invalid_content = deepcopy(
        golden[event_id]["explanation"]
    )

    # Introduce an unsupported number.
    invalid_content["summary"] = (
        invalid_content["summary"].replace(
            "251,5",
            "999",
            1
        )
    )

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            json.dumps(invalid_content, ensure_ascii=False)
        )
    )

    service = ExplanationService(fake)

    result = service.explain(
        evidence_records[event_id],
        language="fr"
    )

    # The structurally valid explanation is still returned.
    assert result.explanation is not None

    # The validator's problem is exposed.
    assert len(result.issues) > 0

    assert any(
        issue.code == "number_not_in_evidence"
        for issue in result.issues
    )


def test_llm_error_is_not_swallowed(evidence_records):
    from backend.llm.LLMadapter import LLMError
    from backend.llm.explainer import ExplanationService

    event_id = 1227

    fake = FakeLLMAdapter(
        error=LLMError("Gemini API request failed.")
    )

    service = ExplanationService(fake)

    with pytest.raises(LLMError):
        service.explain(
            evidence_records[event_id],
            language="fr"
        )


def test_score_and_priority_come_from_the_evidence(
    golden,
    evidence_records
):
    from copy import deepcopy

    from backend.llm.explainer import ExplanationService

    event_id = 1227

    evidence = deepcopy(evidence_records[event_id])

    # Add explicit test values without relying on the LLM.
    if not isinstance(evidence.get("priority"), dict):
        evidence["priority"] = {}

    if not isinstance(evidence.get("detection"), dict):
        evidence["detection"] = {}

    evidence["priority"]["priority_level"] = "TEST_PRIORITY"
    evidence["detection"]["max_score"] = 0.12345

    # The LLM response contains only the explanation schema.
    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            _golden_json(golden, event_id)
        )
    )

    service = ExplanationService(fake)

    result = service.explain(evidence, language="fr")

    assert result.facts["priority_level"] == "TEST_PRIORITY"
    assert result.facts["max_score"] == 0.12345


def test_one_llm_call_per_explanation(
    golden,
    evidence_records
):
    from backend.llm.explainer import ExplanationService

    event_id = 1227

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            _golden_json(golden, event_id)
        )
    )

    service = ExplanationService(fake)

    service.explain(
        evidence_records[event_id],
        language="fr"
    )

    assert len(fake.calls) == 1