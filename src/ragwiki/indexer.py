from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .models import KnowledgeAsset

_FRONT_MATTER = re.compile(r"\A---\s*\n(?P<body>.*?)\n---\s*\n", re.DOTALL)
_TITLE = re.compile(r"^#\s+(?P<title>.+)$", re.MULTILINE)


def _front_matter(text: str) -> tuple[str | None, tuple[str, ...]]:
    match = _FRONT_MATTER.match(text)
    if not match:
        return None, ()
    fields: dict[str, str] = {}
    for line in match.group("body").splitlines():
        key, separator, value = line.partition(":")
        if separator:
            fields[key.strip()] = value.strip()
    tags = fields.get("tags", "").strip("[]")
    return fields.get("title"), tuple(tag.strip() for tag in tags.split(",") if tag.strip())


def index_markdown(path: Path, root: Path) -> KnowledgeAsset:
    """Create a deterministic, metadata-only record for one Markdown file."""
    text = path.read_text(encoding="utf-8")
    declared_title, tags = _front_matter(text)
    heading = _TITLE.search(text)
    title = declared_title or (heading.group("title").strip() if heading else path.stem)
    source = path.relative_to(root).as_posix()
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    asset_id = hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]
    return KnowledgeAsset(asset_id, source, title, tags, content_hash)


def build_manifest(root: Path) -> list[dict[str, object]]:
    """Index only Markdown files under *root*, in a stable order."""
    assets = [index_markdown(path, root) for path in sorted(root.rglob("*.md"))]
    return [asset.as_dict() for asset in assets]
