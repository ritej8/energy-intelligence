"""Detect passages that are front matter or legal text, not content (cover, disclaimer, contacts, contents)."""

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\(\d{3}\)|\b\d{3})[\s.-]\d{3}[\s.-]\d{4}\b|\bph:\s*\(?\d{3}")
DOTTED_LEADER = re.compile(r"(?:\.\s?){4,}\s*\d+|\.{4,}\s*[0-9ivxlc]+", re.IGNORECASE)

LEGAL_MARKERS = (
    "neither the united states government",
    "printed in the united states of america",
    "available to doe and doe contractors",
    "national technical information service",
    "does not constitute or imply its endorsement",
    "makes any warranty, express or implied",
)
FRONT_MATTER_STARTS = ("disclaimer", "acknowledgment", "acknowledgement", "contacts", "table of contents",
                       "list of figures", "list of tables", "list of acronyms", "foreword", "preface",
                       "authors", "about the authors", "contributors")
LEADING_NUMBERING = re.compile(r"^(?:(?:[ivxlc]{1,6}|\d{1,4})\b[\s.|-]*)+")


def boilerplate_reason(text: str) -> str | None:
    """Why this passage looks like boilerplate, or None when it looks like content.

    The rules are deliberately conservative: a passage is dropped only when it clearly is a legal notice,
    a list of contacts, a table of contents or a cover page.
    """
    lowered = " ".join(text.lower().split())
    if len(lowered) < 80 and "department of energy" in lowered:
        return "page header"
    if any(marker in lowered for marker in LEGAL_MARKERS):
        return "legal notice"
    if len(EMAIL.findall(text)) + len(PHONE.findall(text)) >= 3:
        return "contacts"
    if len(DOTTED_LEADER.findall(text)) >= 4:
        return "table of contents"
    if len(lowered) < 1500 and "under contract" in lowered and any(
            marker in lowered for marker in ("prepared for", "supported by", "sponsored by")):
        return "cover page"
    start = LEADING_NUMBERING.sub("", lowered)[:40]
    if start.startswith(FRONT_MATTER_STARTS):
        return "front matter"
    return None
