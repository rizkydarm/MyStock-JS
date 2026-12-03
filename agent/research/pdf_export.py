"""Pure-Python Markdown and minimal valid %PDF-1.4 export utilities."""

from __future__ import annotations

from pathlib import Path
import re
import textwrap


def _sanitize_pdf_text(text: str) -> str:
    """Normalize text to printable ASCII and escape PDF string delimiters."""
    normalized = (
        text.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "*")
    )
    ascii_only = normalized.encode("ascii", errors="replace").decode("ascii")
    return ascii_only.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _markdown_to_plain_lines(markdown_text: str, width: int = 88) -> list[str]:
    """Convert Markdown text into wrapped plain-text lines suitable for PDF layout."""
    lines: list[str] = []
    for raw_line in markdown_text.splitlines():
        stripped = raw_line.rstrip()
        if not stripped:
            lines.append("")
            continue
        cleaned = re.sub(r"^#{1,6}\s+", "", stripped)
        cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
        cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
        if cleaned.startswith("---"):
            lines.append("-" * min(width, 64))
            continue
        wrapped = textwrap.wrap(
            cleaned,
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
        )
        lines.extend(wrapped or [""])
    return lines


def render_minimal_pdf_bytes(title: str, markdown_text: str) -> bytes:
    """Render Markdown content into a valid multi-page %PDF-1.4 byte stream with zero native deps."""
    body_lines = [title.strip(), "=" * min(len(title.strip()), 72), ""]
    body_lines.extend(_markdown_to_plain_lines(markdown_text))

    lines_per_page = 48
    pages_lines: list[list[str]] = [
        body_lines[i : i + lines_per_page]
        for i in range(0, max(len(body_lines), 1), lines_per_page)
    ]

    # Object layout:
    # 1: Catalog
    # 2: Pages
    # 3: Font (Helvetica)
    # 4..(3 + 2*N): alternating Page object and Content stream object
    num_pages = len(pages_lines)
    font_obj_num = 3
    page_obj_nums = [4 + 2 * idx for idx in range(num_pages)]

    objects: dict[int, bytes] = {}
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    kids_refs = " ".join(f"{num} 0 R" for num in page_obj_nums)
    objects[2] = f"<< /Type /Pages /Kids [ {kids_refs} ] /Count {num_pages} >>".encode("ascii")
    objects[font_obj_num] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"

    for idx, page_lines in enumerate(pages_lines):
        page_num = page_obj_nums[idx]
        content_num = page_num + 1

        stream_commands = ["BT", "/F1 10 Tf", "14 TL", "50 752 Td"]
        for line_idx, line in enumerate(page_lines):
            escaped = _sanitize_pdf_text(line)
            if line_idx == 0:
                stream_commands.append(f"({escaped}) Tj")
            else:
                stream_commands.append(f"T* ({escaped}) Tj")
        stream_commands.append("ET")
        stream_bytes = "\n".join(stream_commands).encode("ascii")

        objects[page_num] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_obj_num} 0 R >> >> "
            f"/Contents {content_num} 0 R >>"
        ).encode("ascii")
        objects[content_num] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )

    total_objects = 3 + 2 * num_pages
    chunks: list[bytes] = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
    offsets: dict[int, int] = {}
    current_offset = len(chunks[0])

    for obj_num in range(1, total_objects + 1):
        offsets[obj_num] = current_offset
        entry = f"{obj_num} 0 obj\n".encode("ascii") + objects[obj_num] + b"\nendobj\n"
        chunks.append(entry)
        current_offset += len(entry)

    xref_offset = current_offset
    xref_lines = [f"xref\n0 {total_objects + 1}\n", "0000000000 65535 f \n"]
    for obj_num in range(1, total_objects + 1):
        xref_lines.append(f"{offsets[obj_num]:010d} 00000 n \n")
    xref_bytes = "".join(xref_lines).encode("ascii")
    chunks.append(xref_bytes)

    trailer = (
        f"trailer\n<< /Size {total_objects + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")
    chunks.append(trailer)
    return b"".join(chunks)


def write_markdown_report(path: Path, markdown_text: str) -> Path:
    """Write a Markdown research report to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown_text, encoding="utf-8")
    return path


def write_pdf_report(path: Path, title: str, markdown_text: str) -> Path:
    """Write a valid %PDF-1.4 research report to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render_minimal_pdf_bytes(title=title, markdown_text=markdown_text))
    return path
