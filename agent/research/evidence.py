"""Evidence store and numbered citation contracts for research outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

OPINION_TAG = "[opinion/estimate]"


@dataclass(frozen=True)
class Citation:
    """Single numbered citation linking a reported number to its deterministic source."""

    id: int
    tool: str
    provider: str
    query: str
    as_of_date: str
    value_summary: str

    def to_dict(self) -> dict[str, Any]:
        """Convert citation to a JSON-serializable dictionary."""
        return asdict(self)

    def format_markdown(self) -> str:
        """Render a numbered Markdown reference line."""
        return (
            f"[{self.id}] `{self.tool}` ({self.provider}, query=`{self.query}`, "
            f"as_of=`{self.as_of_date}`): {self.value_summary}"
        )


class EvidenceStore:
    """Collects and deduplicates numbered citations for a single research session/report."""

    def __init__(self) -> None:
        self._citations: list[Citation] = []
        self._index_by_key: dict[tuple[str, str, str, str], Citation] = {}

    def add(
        self,
        *,
        tool: str,
        provider: str,
        query: str,
        as_of_date: str,
        value_summary: str,
    ) -> Citation:
        """Register evidence and return a Citation with a deterministic sequential id."""
        key = (tool.strip(), provider.strip(), query.strip(), str(as_of_date).strip())
        if key in self._index_by_key and self._index_by_key[key].value_summary == value_summary.strip():
            return self._index_by_key[key]

        citation = Citation(
            id=len(self._citations) + 1,
            tool=key[0],
            provider=key[1],
            query=key[2],
            as_of_date=key[3],
            value_summary=value_summary.strip(),
        )
        self._citations.append(citation)
        self._index_by_key[key] = citation
        return citation

    def list_citations(self) -> list[Citation]:
        """Return citations in sequential order."""
        return list(self._citations)

    def to_list(self) -> list[dict[str, Any]]:
        """Serialize all citations as dictionaries."""
        return [c.to_dict() for c in self._citations]

    def format_sources_markdown(self) -> str:
        """Render the complete numbered Sources section in Markdown."""
        if not self._citations:
            return "_No verified tool citations recorded._"
        return "\n".join(c.format_markdown() for c in self._citations)


def format_unsourced_claim(claim: str) -> str:
    """Ensure any unsourced claim carries the mandatory [opinion/estimate] marker."""
    text = str(claim or "").strip()
    if not text:
        return ""
    if OPINION_TAG in text.lower():
        return text
    return f"{OPINION_TAG} {text}"
