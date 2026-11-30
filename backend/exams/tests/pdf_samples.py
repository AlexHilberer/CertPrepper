"""Tiny valid PDFs for tests: text pages and a blank page (which poppler reads as a scan without a text layer)."""


def make_pdf(pages):
    """`pages` are strings of text ('' for a blank page)."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        lines = [text[start : start + 60] for start in range(0, len(text), 60)]
        shown = " T* ".join(f"({line.replace('(', '[').replace(')', ']')}) Tj" for line in lines)
        content = f"BT /F1 12 Tf 14 TL 40 780 Td {shown} ET" if text else ""
        number = len(objects) + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {number + 1} 0 R /Resources << /Font << /F1 3 0 R >> >> >>"
        )
        objects.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
        kids.append(f"{number} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n{body}\nendobj\n".encode()
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return out


def item(kind="question", number=None, stem="", completeness="complete", **fields):
    base = {
        "kind": kind,
        "number": number,
        "title": "",
        "case_study": "",
        "boilerplate": "",
        "stem": stem,
        "options": [],
        "answer_site": "",
        "answer_community": "",
        "community_share": None,
        "explanation": "",
        "topic": "",
        "question_type": "multiple_choice",
        "completeness": completeness,
        "figures": [],
        "confidence": 0.9,
        "issues": [],
    }
    return {**base, **fields}
