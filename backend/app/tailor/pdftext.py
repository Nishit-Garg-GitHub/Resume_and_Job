"""PDF -> clean text lines. pdfplumber first (keeps word spacing in LaTeX resumes), pypdf as fallback."""
from __future__ import annotations

import io
import re
from urllib.parse import urlsplit

_LIGS = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", " ": " ", " ": " ", " ": " ", "​": ""}
_BULLETS = "•●▪◦‣∙⁃○■□➢➤►✓"


def clean(text: str) -> str:
    for a, b in _LIGS.items():
        text = text.replace(a, b)
    text = re.sub(rf"^[ \t]*[{_BULLETS}][ \t]*", "• ", text, flags=re.M)
    text = re.sub(r"(?m)^[ \t]*(?:[-*–]|\(cid:\d+\))[ \t]+", "• ", text)
    text = re.sub(r"\(cid:\d+\)", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(l.strip() for l in text.splitlines()).strip()


def pdf_text(data: bytes) -> str:
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = [p.extract_text(x_tolerance=1.5, y_tolerance=3) or "" for p in pdf.pages]
        text = "\n".join(pages)
        if len(text.strip()) > 50:
            return clean(text)
    except Exception:
        pass
    from pypdf import PdfReader

    return clean("\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages))


def pdf_links(data: bytes) -> list[dict]:
    """Clickable links in a PDF: [{"anchor": text under the link, "uri": target, "line": the whole text line it sits on}].
    The anchor can differ from the target ("GitHub" -> github.com/x/repo, "linkedin.com/in/a" -> .../in/a-123/)."""
    try:
        import pdfplumber

        out = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                links = [h for h in (page.hyperlinks or []) if h.get("uri")]
                if not links:
                    continue
                words = page.extract_words(x_tolerance=1.5, y_tolerance=3)
                for h in links:
                    uri = h["uri"].strip()
                    try:
                        if urlsplit(uri).scheme.lower() not in {"http", "https", "mailto"} or any(ord(c) < 32 for c in uri):
                            continue
                    except ValueError:
                        continue
                    inside = [w for w in words if h["x0"] - 1 <= (w["x0"] + w["x1"]) / 2 <= h["x1"] + 1
                              and h["top"] - 2 <= (w["top"] + w["bottom"]) / 2 <= h["bottom"] + 2]
                    if not inside:
                        out.append({"anchor": "", "uri": uri, "line": ""})
                        continue
                    mid = (inside[0]["top"] + inside[0]["bottom"]) / 2
                    line = sorted((w for w in words if abs((w["top"] + w["bottom"]) / 2 - mid) < 3), key=lambda w: w["x0"])
                    out.append({"anchor": clean(" ".join(w["text"] for w in inside)), "uri": uri,
                                "line": clean(" ".join(w["text"] for w in line))})
        return out
    except Exception:
        return []


def read_any(path_or_bytes, filename: str = "") -> str:
    """PDF bytes/path or plain text file -> text."""
    if isinstance(path_or_bytes, (bytes, bytearray)):
        data = bytes(path_or_bytes)
    else:
        filename = filename or str(path_or_bytes)
        with open(path_or_bytes, "rb") as f:
            data = f.read()
    if data[:4] == b"%PDF" or filename.lower().endswith(".pdf"):
        return pdf_text(data)
    return clean(data.decode("utf-8", "replace"))
