"""Read the visible paragraphs of a Word job description without extracting the archive."""
import io
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx_text(data: bytes) -> str:
    try:
        with ZipFile(io.BytesIO(data)) as doc:
            part = doc.getinfo("word/document.xml")
            if part.file_size > 2_000_000 or part.flag_bits & 1:
                raise ValueError("Invalid document size or encryption")
            with doc.open(part) as stream:
                content = stream.read(2_000_001)
        if len(content) > 2_000_000 or b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
            raise ValueError("Unsupported document XML")
        tree = ET.fromstring(content)
        return "\n".join("".join(node.text or "" for node in para.iter(NS + "t")) for para in tree.iter(NS + "p"))
    except (BadZipFile, KeyError, ET.ParseError, OSError, RuntimeError) as exc:
        raise ValueError("Invalid DOCX") from exc
