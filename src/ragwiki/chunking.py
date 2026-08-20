from __future__ import annotations

from dataclasses import dataclass
import re


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(frozen=True)
class ChunkDraft:
    heading_path: str
    content: str


def normalize_text(content: str) -> str:
    return content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _split_limit(text: str, size: int, overlap: int) -> list[str]:
    if len(text) <= size:
        return [text]
    if overlap >= size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind("\n", start + max(1, size // 2), end)
            if boundary > start:
                end = boundary
        parts.append(text[start:end].strip())
        if end == len(text):
            break
        start = max(end - overlap, start + 1)
    return [part for part in parts if part]


def chunk_text(content: str, media_type: str, size: int = 1200, overlap: int = 150) -> list[ChunkDraft]:
    text = normalize_text(content).strip()
    if not text:
        return []
    headings: list[str] = []
    groups: list[tuple[str, list[str]]] = []
    current: list[str] = []

    if media_type == "text/markdown":
        for line in text.splitlines(keepends=True):
            match = _HEADING.match(line.strip())
            if match:
                if current:
                    groups.append((" > ".join(headings), current))
                    current = []
                level, heading = len(match.group(1)), match.group(2).strip()
                headings = headings[: level - 1] + [heading]
            current.append(line)
    else:
        groups.append(("", [text]))
    if current:
        groups.append((" > ".join(headings), current))

    drafts: list[ChunkDraft] = []
    for heading_path, lines in groups:
        section = "".join(lines).strip()
        paragraphs = re.split(r"\n\s*\n", section)
        buffer = ""
        for paragraph in paragraphs:
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            candidate = paragraph if not buffer else f"{buffer}\n\n{paragraph}"
            if len(candidate) <= size:
                buffer = candidate
                continue
            if buffer:
                drafts.extend(ChunkDraft(heading_path, part) for part in _split_limit(buffer, size, overlap))
                buffer = ""
            drafts.extend(ChunkDraft(heading_path, part) for part in _split_limit(paragraph, size, overlap))
        if buffer:
            drafts.extend(ChunkDraft(heading_path, part) for part in _split_limit(buffer, size, overlap))
    return drafts
