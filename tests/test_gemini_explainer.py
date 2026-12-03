
# =============================================================== 1. explanation_schema

import pytest
import json
from pathlib import Path

import pytest
import json
from pathlib import Path



HERE = Path(__file__).parent


@pytest.fixture(scope="module")
def evidence_records():
    lines = (
        HERE / "evidence_sample.jsonl"
    ).read_text(encoding="utf-8").splitlines()

    return {
        r["event_id"]: r
        for r in map(json.loads, filter(str.strip, lines))
    }


@pytest.fixture(scope="module")
def golden():
    return {
        g["event_id"]: g
        for g in json.loads(
            (HERE / "golden_explanations.json").read_text(
                encoding="utf-8"
            )
        )
    }
def test_golden_explanations_are_valid(golden):
    from backend.llm.explanation_schema import Explanation

    for item in golden.values():
        explanation = Explanation.model_validate(
            item["explanation"]
        )

        assert isinstance(explanation, Explanation)


def test_checks_must_have_between_two_and_four_items(golden):
    from copy import deepcopy
    from pydantic import ValidationError
    from backend.llm.explanation_schema import Explanation

    valid = next(iter(golden.values()))["explanation"]

    # One check must be rejected
    one_check = deepcopy(valid)
    one_check["checks"] = one_check["checks"][:1]

    with pytest.raises(ValidationError):
        Explanation.model_validate(one_check)

    # Five checks must be rejected
    five_checks = deepcopy(valid)
    five_checks["checks"] = (five_checks["checks"] * 2)[:5]

    with pytest.raises(ValidationError):
        Explanation.model_validate(five_checks)


def test_empty_summary_or_cannot_conclude_is_rejected(golden):
    from copy import deepcopy
    from pydantic import ValidationError
    from backend.llm.explanation_schema import Explanation

    valid = next(iter(golden.values()))["explanation"]

    # Empty summary
    empty_summary = deepcopy(valid)
    empty_summary["summary"] = ""

    with pytest.raises(ValidationError):
        Explanation.model_validate(empty_summary)

    # Empty cannot_conclude
    empty_conclusion = deepcopy(valid)
    empty_conclusion["cannot_conclude"] = ""

    with pytest.raises(ValidationError):
        Explanation.model_validate(empty_conclusion)


def test_extra_fields_are_rejected(golden):
    from copy import deepcopy
    from pydantic import ValidationError
    from backend.llm.explanation_schema import Explanation

    valid = next(iter(golden.values()))["explanation"]

    # The LLM must not introduce these independent fields.
    for field in ["priority", "score", "cause"]:
        invalid = deepcopy(valid)
        invalid[field] = "unexpected value"

        with pytest.raises(ValidationError):
            Explanation.model_validate(invalid)


# =============================================================== 2. prompts

def test_system_prompt_has_version_and_key_rules():
    from backend.llm.prompts import (
        PROMPT_VERSION,
        build_explanation_prompt
    )

    system, user = build_explanation_prompt(
        evidence={},
        language="en"
    )

    assert PROMPT_VERSION == "explain_v1"
    assert PROMPT_VERSION in system

    system_lower = system.lower()

    assert "never invent" in system_lower
    assert "possibility" in system_lower
    assert "cannot be determined" in system_lower


def test_user_message_contains_the_evidence_as_json(evidence_records):
    import json
    from backend.llm.prompts import build_explanation_prompt

    evidence = next(iter(evidence_records.values()))

    system, user = build_explanation_prompt(
        evidence=evidence,
        language="fr"
    )

    # The user message must be valid JSON.
    parsed_evidence = json.loads(user)

    # The complete evidence record must be preserved.
    assert parsed_evidence == evidence

    # Verify the event and nested building identifiers.
    assert parsed_evidence["event_id"] == evidence["event_id"]
    assert parsed_evidence["building"]["building_id"] == evidence["building"]["building_id"]

def test_language_is_a_parameter():
    from backend.llm.prompts import build_explanation_prompt

    # Generate the French prompt
    french_system, _ = build_explanation_prompt(
        evidence={},
        language="fr"
    )

    # Generate the English prompt
    english_system, _ = build_explanation_prompt(
        evidence={},
        language="en"
    )

    # The language must change the system instructions
    assert french_system != english_system

    # Unsupported languages must be rejected
    with pytest.raises(ValueError):
        build_explanation_prompt(
            evidence={},
            language="de"
        )


def test_prompt_never_contains_a_golden_answer(golden):
    from backend.llm.prompts import build_explanation_prompt

    system, user = build_explanation_prompt(
        evidence={},
        language="fr"
    )

    prompt = system + "\n" + user

    for item in golden.values():
        explanation = item["explanation"]

        texts = [
            explanation["summary"],
            *explanation["observations"],
            explanation["cannot_conclude"],
        ]

        for check in explanation["checks"]:
            texts.extend([
                check["action"],
                check["reason"],
            ])

        if explanation["reliability_note"] is not None:
            texts.append(explanation["reliability_note"])

        for text in texts:
            assert text not in prompt


# =============================================================== 3. explanation_validator


# =============================================================== 3. explanation_validator

def _valid_explanation_payload(
    summary="Une anomalie a été observée.",
    observations=None,
    cannot_conclude="La cause ne peut pas être déterminée à partir des données.",
    reliability_note=None,
):
    """Build a minimal structurally valid explanation for validator tests."""

    return {
        "summary": summary,
        "observations": observations or [
            "Première observation.",
            "Deuxième observation."
        ],
        "cannot_conclude": cannot_conclude,
        "checks": [
            {
                "action": "Vérifier les journaux.",
                "reason": "Cette vérification permet de comparer les événements."
            },
            {
                "action": "Comparer les relevés.",
                "reason": "Cette comparaison permet de vérifier le comportement."
            }
        ],
        "reliability_note": reliability_note
    }


def test_golden_explanations_have_no_issues(golden, evidence_records):
    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    for event_id, item in golden.items():
        explanation = Explanation.model_validate(
            item["explanation"]
        )

        evidence = evidence_records[event_id]

        issues = check_explanation(explanation, evidence)

        assert issues == []


def test_number_not_in_evidence_is_flagged(golden, evidence_records):
    from copy import deepcopy

    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    event_id = 1227

    raw = deepcopy(golden[event_id]["explanation"])

    # Replace a real value with an invented value.
    raw["summary"] = raw["summary"].replace("251,5", "999", 1)

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(
        explanation,
        evidence_records[event_id]
    )

    number_issues = [
        issue for issue in issues
        if issue.code == "number_not_in_evidence"
    ]

    assert len(number_issues) == 1
    assert "999" in number_issues[0].detail


def test_decimal_comma_is_accepted():
    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    # Evidence stores a decimal using a dot.
    evidence = {
        "expected_value": 251.5
    }

    # The explanation uses a decimal comma.
    raw = _valid_explanation_payload(
        summary="La valeur attendue est de 251,5."
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence)

    assert issues == []


def test_share_can_be_written_as_a_percentage():
    from copy import deepcopy

    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    evidence = {
        "site_context": {
            "share": 0.929
        }
    }

    # 0.929 can be represented as 92.9%.
    valid_raw = _valid_explanation_payload(
        summary="La part concernée représente 92,9 % du site."
    )

    valid_explanation = Explanation.model_validate(valid_raw)

    valid_issues = check_explanation(
        valid_explanation,
        evidence
    )

    assert valid_issues == []

    # 93% would represent 0.93, which is not in the evidence.
    invalid_raw = deepcopy(valid_raw)
    invalid_raw["summary"] = (
        "La part concernée représente 93 % du site."
    )

    invalid_explanation = Explanation.model_validate(invalid_raw)

    invalid_issues = check_explanation(
        invalid_explanation,
        evidence
    )

    assert any(
        issue.code == "number_not_in_evidence"
        for issue in invalid_issues
    )


def test_numbers_inside_dates_and_times_are_accepted():
    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    evidence = {
        "period": {
            "start": "2016-01-20T03:00:00"
        }
    }

    raw = _valid_explanation_payload(
        summary="L'événement commence le 20 janvier 2016 à 03 h."
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence)

    assert issues == []


@pytest.mark.parametrize("sentence", [
    "La panne est causée par une coupure d'électricité.",
    "Cette baisse est due à un défaut du compteur.",
    "The outage was caused by a failed chiller.",
    "C'est clairement une panne de chauffage.",
])
def test_causal_claims_are_flagged(sentence):
    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    # Test the causal sentence in observations.
    raw = _valid_explanation_payload(
        observations=[
            sentence,
            "Une deuxième observation."
        ]
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence={})

    assert any(
        issue.code == "causal_claim"
        for issue in issues
    )

    # Also test the same sentence in cannot_conclude.
    raw = _valid_explanation_payload(
        cannot_conclude=sentence
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence={})

    assert any(
        issue.code == "causal_claim"
        for issue in issues
    )


@pytest.mark.parametrize("sentence", [
    "Une coupure d'alimentation pourrait expliquer cette valeur.",
    "Cette lecture est compatible avec un problème de transmission.",
])
def test_hedged_wording_is_not_flagged(sentence):
    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    raw = _valid_explanation_payload(
        observations=[
            sentence,
            "Une deuxième observation."
        ]
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence={})

    assert not any(
        issue.code == "causal_claim"
        for issue in issues
    )


def test_reliability_note_without_track_record_is_flagged(
    golden,
    evidence_records
):
    from copy import deepcopy

    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    event_id = 1227

    raw = deepcopy(golden[event_id]["explanation"])

    raw["reliability_note"] = (
        "La qualité des prédictions passées est de 68,7 %."
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(
        explanation,
        evidence_records[event_id]
    )

    assert any(
        issue.code == "reliability_not_in_evidence"
        for issue in issues
    )


def test_reliability_numbers_must_match_the_track_record(
    golden,
    evidence_records
):
    from copy import deepcopy

    from backend.llm.explanation_schema import Explanation
    from backend.llm.explanation_validator import check_explanation

    event_id = 1227

    evidence = deepcopy(evidence_records[event_id])

    # Add a reliability history for this test.
    evidence["track_record"] = {
        "share": 0.687,
        "events": 259
    }

    raw = deepcopy(golden[event_id]["explanation"])

    # 70% is not supported by a share of 0.687.
    raw["reliability_note"] = (
        "L'historique de fiabilité indique 70 % sur 259 événements."
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence)

    assert any(
        issue.code == "reliability_number_not_in_track_record"
        for issue in issues
    )

    # 68.7% correctly represents 0.687.
    raw["reliability_note"] = (
        "L'historique de fiabilité indique 68,7 % sur 259 événements."
    )

    explanation = Explanation.model_validate(raw)

    issues = check_explanation(explanation, evidence)

    assert not any(
        issue.code == "reliability_number_not_in_track_record"
        for issue in issues
    )
class FakeLLMAdapter:
    """Fake LLM adapter for isolated service tests."""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def generate(self, system: str, user: str):
        self.calls.append({
            "system": system,
            "user": user
        })

        if self.error is not None:
            raise self.error

        return self.response


def _make_fake_llm_response(text):
    from backend.llm.LLMadapter import LLMResponse

    return LLMResponse(
        text=text,
        model="fake-gemini-model",
        input_tokens=120,
        output_tokens=80,
        total_tokens=200,
        latency_seconds=0.45
    )


def _golden_json(golden, event_id=None):
    import json

    if event_id is None:
        item = next(iter(golden.values()))
    else:
        item = golden[event_id]

    return json.dumps(
        item["explanation"],
        ensure_ascii=False
    )

# =============================================================== 4. explainer


def test_service_returns_explanation_and_metadata(golden, evidence_records):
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


def test_service_sends_system_and_user_separately(golden, evidence_records):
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

    assert "explain_v1" in call["system"]

    parsed_user = json.loads(call["user"])

    assert parsed_user == evidence
    assert parsed_user["event_id"] == event_id


def test_json_inside_a_code_fence_is_parsed(golden, evidence_records):
    from backend.llm.explainer import ExplanationService

    event_id = 1227

    fenced_response = (
        "```json\n"
        + _golden_json(golden, event_id)
        + "\n```"
    )

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(fenced_response)
    )

    service = ExplanationService(fake)
    result = service.explain(evidence_records[event_id], language="fr")

    assert result.explanation.summary == golden[event_id]["explanation"]["summary"]


def test_invalid_json_raises_explanation_error(evidence_records):
    from backend.llm.explainer import ExplanationError, ExplanationService

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            "I think the cause is an equipment failure."
        )
    )

    service = ExplanationService(fake)

    with pytest.raises(ExplanationError):
        service.explain(evidence_records[1227], language="fr")


def test_schema_violation_raises_explanation_error(golden, evidence_records):
    import json
    from copy import deepcopy

    from backend.llm.explainer import ExplanationError, ExplanationService

    invalid = deepcopy(golden[1227]["explanation"])
    invalid["checks"] = []

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            json.dumps(invalid, ensure_ascii=False)
        )
    )

    service = ExplanationService(fake)

    with pytest.raises(ExplanationError):
        service.explain(evidence_records[1227], language="fr")


def test_issues_are_reported_not_hidden(golden, evidence_records):
    import json
    from copy import deepcopy

    from backend.llm.explainer import ExplanationService

    invalid = deepcopy(golden[1227]["explanation"])

    invalid["summary"] = invalid["summary"].replace(
        "251,5", "999", 1
    )

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            json.dumps(invalid, ensure_ascii=False)
        )
    )

    service = ExplanationService(fake)
    result = service.explain(evidence_records[1227], language="fr")

    assert result.explanation is not None
    assert len(result.issues) > 0

    assert any(
        issue.code == "number_not_in_evidence"
        for issue in result.issues
    )


def test_llm_error_is_not_swallowed(evidence_records):
    from backend.llm.LLMadapter import LLMError
    from backend.llm.explainer import ExplanationService

    fake = FakeLLMAdapter(
        error=LLMError("Gemini API request failed.")
    )

    service = ExplanationService(fake)

    with pytest.raises(LLMError):
        service.explain(evidence_records[1227], language="fr")


def test_score_and_priority_come_from_the_evidence(golden, evidence_records):
    from copy import deepcopy

    from backend.llm.explainer import ExplanationService

    evidence = deepcopy(evidence_records[1227])

    # Set known values directly in the evidence.
    evidence["priority"]["priority_level"] = "TEST_PRIORITY"
    evidence["detection"]["max_score"] = 0.12345

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            _golden_json(golden, 1227)
        )
    )

    service = ExplanationService(fake)
    result = service.explain(evidence, language="fr")

    assert result.facts["priority_level"] == "TEST_PRIORITY"
    assert result.facts["max_score"] == 0.12345


def test_one_llm_call_per_explanation(golden, evidence_records):
    from backend.llm.explainer import ExplanationService

    fake = FakeLLMAdapter(
        response=_make_fake_llm_response(
            _golden_json(golden, 1227)
        )
    )

    service = ExplanationService(fake)
    service.explain(evidence_records[1227], language="fr")

    assert len(fake.calls) == 1
