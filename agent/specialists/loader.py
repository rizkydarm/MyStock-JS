"""Loader for Markdown specialist agent definitions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

SPECIALISTS_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class SpecialistSpec:
    """Structured representation of a specialist Markdown definition."""

    name: str
    label: str
    description: str
    allowed_tools: tuple[str, ...]
    skills: tuple[str, ...]
    step_budget: int
    tier: str
    body: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize specialist metadata and prompt body to a plain dictionary."""
        data = asdict(self)
        data["allowed_tools"] = list(self.allowed_tools)
        data["skills"] = list(self.skills)
        return data


def _parse_frontmatter(raw_text: str, source_path: Path) -> tuple[dict[str, Any], str]:
    """Split YAML frontmatter and Markdown body from a specialist file."""
    if not raw_text.startswith("---"):
        return {}, raw_text.strip()
    parts = raw_text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"Malformed YAML frontmatter in {source_path}")
    meta = yaml.safe_load(parts[1]) or {}
    if not isinstance(meta, dict):
        raise ValueError(f"Frontmatter must be a mapping in {source_path}")
    return meta, parts[2].strip()


def load_specialists(specialists_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load all specialist Markdown definitions keyed by specialist name."""
    root = Path(specialists_dir) if specialists_dir is not None else SPECIALISTS_DIR
    specialists: dict[str, dict[str, Any]] = {}
    for md_path in sorted(root.glob("*.md")):
        if md_path.name.upper() == "README.MD":
            continue
        meta, body = _parse_frontmatter(md_path.read_text(encoding="utf-8"), md_path)
        name = str(meta.get("name") or md_path.stem).strip()
        spec = SpecialistSpec(
            name=name,
            label=str(meta.get("label") or name.title()),
            description=str(meta.get("description") or "").strip(),
            allowed_tools=tuple(str(t) for t in (meta.get("allowed_tools") or [])),
            skills=tuple(str(s) for s in (meta.get("skills") or [])),
            step_budget=int(meta.get("step_budget") or 12),
            tier=str(meta.get("tier") or "deep"),
            body=body,
            path=str(md_path),
        )
        specialists[name] = spec.to_dict()
    return specialists
