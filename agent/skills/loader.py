"""Loader for Markdown research skill playbooks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

SKILLS_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class SkillSpec:
    """Structured representation of a research skill playbook."""

    name: str
    label: str
    group: str
    description: str
    allowed_tools: tuple[str, ...]
    specialist: str
    required_outputs: tuple[str, ...]
    body: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize skill metadata and playbook body to a plain dictionary."""
        data = asdict(self)
        data["allowed_tools"] = list(self.allowed_tools)
        data["required_outputs"] = list(self.required_outputs)
        return data


def _parse_frontmatter(raw_text: str, source_path: Path) -> tuple[dict[str, Any], str]:
    """Split YAML frontmatter and Markdown body from a skill file."""
    if not raw_text.startswith("---"):
        return {}, raw_text.strip()
    parts = raw_text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"Malformed YAML frontmatter in {source_path}")
    meta = yaml.safe_load(parts[1]) or {}
    if not isinstance(meta, dict):
        raise ValueError(f"Frontmatter must be a mapping in {source_path}")
    return meta, parts[2].strip()


def load_skills(skills_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load all research skill Markdown playbooks keyed by skill name."""
    root = Path(skills_dir) if skills_dir is not None else SKILLS_DIR
    skills: dict[str, dict[str, Any]] = {}
    for md_path in sorted(root.glob("*.md")):
        if md_path.name.upper() == "README.MD":
            continue
        meta, body = _parse_frontmatter(md_path.read_text(encoding="utf-8"), md_path)
        name = str(meta.get("name") or md_path.stem).strip()
        spec = SkillSpec(
            name=name,
            label=str(meta.get("label") or name.replace("_", " ").title()),
            group=str(meta.get("group") or "General"),
            description=str(meta.get("description") or "").strip(),
            allowed_tools=tuple(str(t) for t in (meta.get("allowed_tools") or [])),
            specialist=str(meta.get("specialist") or "equity"),
            required_outputs=tuple(str(o) for o in (meta.get("required_outputs") or [])),
            body=body,
            path=str(md_path),
        )
        skills[name] = spec.to_dict()
    return skills
