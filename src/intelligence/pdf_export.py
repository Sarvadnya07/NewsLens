"""Lightweight, zero-dependency PDF 1.4 generator for NewsLens Investigation Dossiers."""

from __future__ import annotations

import textwrap
from typing import Any, Dict, List


def _pdf_escape(text: str) -> str:
    """Escapes ASCII text for PDF literal strings."""
    ascii_safe = text.encode("ascii", errors="replace").decode("ascii")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf_document(lines: List[tuple[str, bool]]) -> bytes:
    """Builds a valid multi-page PDF 1.4 byte stream from (text, is_heading) lines."""
    page_width = 612
    page_height = 792
    margin_x = 48
    start_y = 744
    min_y = 54
    line_height = 14
    max_pages = 30

    pages: List[List[tuple[int, int, str, bool]]] = [[]]
    y = start_y

    for text, is_heading in lines:
        wrap_width = 76 if is_heading else 88
        wrapped = textwrap.wrap(text, width=wrap_width) if text else [""]
        for chunk in wrapped:
            if y < min_y:
                if len(pages) >= max_pages:
                    pages[-1].append((margin_x, min_y, "... [Truncated for size safety]", False))
                    break
                pages.append([])
                y = start_y
            pages[-1].append((margin_x, y, chunk, is_heading))
            y -= line_height + (2 if is_heading else 0)
        if is_heading:
            y -= 2

    # Objects:
    # 1: Catalog
    # 2: Pages
    # 3: Font Regular (Helvetica)
    # 4: Font Bold (Helvetica-Bold)
    # 5..: Alternating Page and Content objects
    objects: List[bytes] = []
    page_obj_nums: List[int] = []

    next_obj = 5
    page_pairs: List[tuple[int, int, bytes]] = []
    for idx, page_items in enumerate(pages):
        page_num = next_obj
        content_num = next_obj + 1
        next_obj += 2
        page_obj_nums.append(page_num)

        stream_cmds = ["BT"]
        for x, py, chunk, is_heading in page_items:
            font = "/F2 11 Tf" if is_heading else "/F1 9.5 Tf"
            stream_cmds.append(f"{font} 1 0 0 1 {x} {py} Tm ({_pdf_escape(chunk)}) Tj")
        stream_cmds.append(
            f"/F1 8 Tf 1 0 0 1 {margin_x} 28 Tm (NewsLens India Investigation Dossier - Page {idx + 1} of {len(pages)}) Tj"
        )
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("ascii", errors="replace")
        page_pairs.append((page_num, content_num, stream_bytes))

    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_nums)} >>\nendobj\n".encode(
            "ascii"
        )
    )
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n"
    )

    for page_num, content_num, stream_bytes in page_pairs:
        objects.append(
            (
                f"{page_num} 0 obj\n"
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_num} 0 R >>\n"
                "endobj\n"
            ).encode("ascii")
        )
        objects.append(
            f"{content_num} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    buf = bytearray(header)
    offsets: List[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_offset = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)


def render_dossier_pdf(dossier: Dict[str, Any]) -> bytes:
    """Renders an 8-section NewsLens Investigation Dossier into PDF bytes."""
    exec_ov = dossier.get("executive_overview", {})
    story = dossier.get("story_context", {})
    timeline = dossier.get("chronological_timeline", [])
    pub_analysis = dossier.get("publisher_analysis", {})
    evidence = dossier.get("evidence_and_fact_checks", {})
    provenance = dossier.get("source_provenance", {})
    topic_ctx = dossier.get("topic_context", {})
    meth = dossier.get("methodology_and_limitations", {})

    lines: List[tuple[str, bool]] = [
        ("NEWSLENS INDIA - INVESTIGATION DOSSIER REPORT", True),
        (f"Investigation ID: {exec_ov.get('investigation_id', 'N/A')}", False),
        (
            f"Source Type: {exec_ov.get('source_type', 'N/A')} | Source ID: {exec_ov.get('source_id', 'N/A')}",
            False,
        ),
        (f"Generated At: {exec_ov.get('generated_at', 'N/A')}", False),
        ("", False),
        ("A. EXECUTIVE OVERVIEW", True),
        (f"Title: {exec_ov.get('title', 'Untitled Investigation')}", False),
        (f"Overview: {exec_ov.get('concise_overview', '')}", False),
        ("", False),
        ("B. STORY CONTEXT", True),
        (
            f"Cluster ID: {story.get('cluster_id', 'N/A')} | Canonical Title: {story.get('canonical_title', '')}",
            False,
        ),
        (
            f"Articles: {story.get('total_articles', 0)} | Distinct Publishers: {story.get('distinct_publishers', 0)} "
            f"| Est. Origins: {story.get('identifiable_origin_count', 0)}",
            False,
        ),
        (
            f"Observed Window: {story.get('first_observed_at') or 'Unknown'} to {story.get('latest_observed_at') or 'Unknown'}",
            False,
        ),
        ("", False),
        ("C. CHRONOLOGICAL TIMELINE", True),
    ]

    for evt in timeline[:20]:
        lines.append(
            (
                f"- [{evt.get('timestamp') or 'Undated'} ({evt.get('timestamp_source', 'unknown')})] "
                f"{evt.get('event_type', '')}: {evt.get('publisher', 'Unknown')} - {evt.get('title', '')[:90]}",
                False,
            )
        )
    if not timeline:
        lines.append(("No timeline events recorded.", False))

    lines.extend([("", False), ("D. PUBLISHER & SYNDICATION ANALYSIS", True)])
    for pub_row in pub_analysis.get("article_count_by_publisher", [])[:15]:
        lines.append(
            (f"- {pub_row.get('publisher')}: {pub_row.get('article_count')} article(s)", False)
        )
    lines.append((f"Caution: {pub_analysis.get('independence_note', '')}", False))

    lines.extend([("", False), ("E. EVIDENCE & HISTORICAL FACT-CHECKS", True)])
    lines.append((f"Fact-Check State: {evidence.get('fact_check_state', 'NO MATCH')}", False))
    for fc in evidence.get("matches", [])[:10]:
        lines.append(
            (
                f"- [{fc.get('verdict', 'Unknown')}] {fc.get('claim', '')[:100]} "
                f"(Publisher: {fc.get('publisher', 'Unknown')}, Score: {fc.get('relevance_score', 0)}, URL: {fc.get('url', '')})",
                False,
            )
        )
    if not evidence.get("matches"):
        lines.append(("No historical fact-check matches found.", False))

    lines.extend([("", False), ("F. SOURCE PROVENANCE & REFERENCES", True)])
    for ref in provenance.get("article_references", [])[:20]:
        lines.append(
            (
                f"- {ref.get('title', '')[:85]} | {ref.get('publisher', 'Unknown')} | "
                f"{ref.get('relationship_type', '')} (sim={ref.get('similarity', 0)}) | {ref.get('url', '')}",
                False,
            )
        )

    lines.extend([("", False), ("G. TOPIC CONTEXT", True)])
    lines.append(
        (f"Keywords: {', '.join(topic_ctx.get('associated_keywords', [])[:12]) or 'None'}", False)
    )
    for rel_t in topic_ctx.get("related_topics", [])[:8]:
        lines.append(
            (f"- Topic: {rel_t.get('name')} ({rel_t.get('total_articles', 0)} articles)", False)
        )

    lines.extend([("", False), ("H. METHODOLOGY & LIMITATIONS", True)])
    for lim in meth.get("limitations", []):
        lines.append((f"- {lim}", False))

    return _build_pdf_document(lines)
