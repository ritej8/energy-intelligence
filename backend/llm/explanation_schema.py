"""
Pydantic schemas for evidence-based LLM explanations.

The schema guarantees:
- strict fields (extra="forbid");
- non-empty text fields;
- between 2 and 8 observations;
- between 2 and 4 verification checks.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


# Reusable type for non-empty text
NonEmptyText = Annotated[str, Field(min_length=1)]


class StrictModel(BaseModel):
    """
    Base model that rejects unexpected fields
    and removes surrounding whitespace from strings.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )


class Check(StrictModel):
    """
    An operational verification proposed to the user.

    action: what the operator should investigate.
    reason: why this verification is relevant.
    """

    action: NonEmptyText
    reason: NonEmptyText


class Explanation(StrictModel):
    """
    Structured explanation generated from an evidence record.
    """

    summary: NonEmptyText

    observations: list[NonEmptyText] = Field(
        min_length=2,
        max_length=8
    )

    cannot_conclude: NonEmptyText

    checks: list[Check] = Field(
        min_length=2,
        max_length=4
    )

    reliability_note: NonEmptyText | None = None