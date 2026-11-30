"""Pure-Python deterministic PDF 1.4 multi-page document writer."""

from textwrap import wrap


def _escape_pdf_text(text: str) -> str:
    ascii_safe = text.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_lines_to_pdf(lines: list[str], *, lines_per_page: int = 50) -> bytes:
    """Render wrapped plain-text lines into a valid multi-page PDF 1.4 byte stream."""
    wrapped: list[str] = []
    for raw_line in lines:
        if not raw_line:
            wrapped.append("")
            continue
        chunks = wrap(raw_line, width=92, break_long_words=True, replace_whitespace=False)
        wrapped.extend(chunks or [""])

    if not wrapped:
        wrapped = ["Business World Engine Report"]

    pages_lines: list[list[str]] = [
        wrapped[i : i + lines_per_page] for i in range(0, len(wrapped), lines_per_page)
    ]

    # Object numbering:
    # 1 = Catalog, 2 = Pages, 3 = Font Helvetica, 4 = Font Helvetica-Bold
    # Per page i (0..N-1): Page obj = 5 + 2*i, Content obj = 6 + 2*i
    objects: dict[int, bytes] = {}
    page_ids: list[int] = []

    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objects[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"

    for idx, page_lines in enumerate(pages_lines):
        page_obj_id = 5 + 2 * idx
        content_obj_id = 6 + 2 * idx
        page_ids.append(page_obj_id)

        stream_cmds = ["BT", "/F1 9.5 Tf", "45 755 Td", "13 TL"]
        for line_idx, text_line in enumerate(page_lines):
            escaped = _escape_pdf_text(text_line)
            if idx == 0 and line_idx == 0:
                stream_cmds.append(f"/F2 12 Tf ({escaped}) Tj /F1 9.5 Tf")
            elif text_line.startswith("## "):
                stream_cmds.append(f"/F2 10.5 Tf ({escaped}) Tj /F1 9.5 Tf")
            else:
                stream_cmds.append(f"({escaped}) Tj")
            stream_cmds.append("T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", "replace")

        objects[content_obj_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        objects[page_obj_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_obj_id} 0 R >>"
        ).encode("ascii")

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode(
        "ascii"
    )
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"

    max_id = max(objects.keys())
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}

    for obj_id in range(1, max_id + 1):
        offsets[obj_id] = len(output)
        output.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        output.extend(objects[obj_id])
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {max_id + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, max_id + 1):
        output.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))

    output.extend(
        (
            f"trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)
