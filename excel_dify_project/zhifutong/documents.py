"""Small document helpers used by the demo service."""

import html
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List

def extract_docx_text(file_path: str) -> str:
    """
    使用 Python 标准库读取 docx 正文文本。
    只解析 word/document.xml，足够支撑简报模板学习和咨询资料检索。
    """

    try:
        with zipfile.ZipFile(file_path) as zf:
            xml_bytes = zf.read("word/document.xml")
    except Exception:
        return ""

    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return ""

    paragraphs = []

    for para in root.iter(ns + "p"):
        parts = []
        for text_node in para.iter(ns + "t"):
            if text_node.text:
                parts.append(text_node.text)

        line = "".join(parts).strip()
        if line:
            paragraphs.append(line)

    return "\n".join(paragraphs)


def extract_pdf_text(file_path: str) -> str:
    """Extract PDF text when an optional PDF parser is available."""

    try:
        from pypdf import PdfReader  # type: ignore
    except Exception:
        return ""

    try:
        reader = PdfReader(file_path)
    except Exception:
        return ""

    pages = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            pages.append(text.strip())
    return "\n".join(pages)


def extract_plain_text(file_path: str) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gb18030"):
        try:
            return Path(file_path).read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
        except Exception:
            return ""
    return ""


def extract_document_text(file_path: str) -> str:
    suffix = Path(file_path).suffix.lower()
    if suffix == ".docx":
        return extract_docx_text(file_path)
    if suffix == ".pdf":
        return extract_pdf_text(file_path)
    if suffix in {".txt", ".md", ".markdown"}:
        return extract_plain_text(file_path)
    return ""


def split_text_chunks(text: str, max_chars: int = 520) -> List[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    chunks = []
    current = []
    current_len = 0

    for line in lines:
        if current and current_len + len(line) > max_chars:
            chunks.append("\n".join(current))
            current = []
            current_len = 0

        current.append(line)
        current_len += len(line)

    if current:
        chunks.append("\n".join(current))

    return chunks



def make_simple_docx(text: str, file_path: str):
    paragraphs = [line for line in text.splitlines()]

    body_parts = []
    for line in paragraphs:
        escaped = html.escape(line)
        if not escaped:
            body_parts.append("<w:p/>")
        else:
            body_parts.append(
                "<w:p><w:r><w:t xml:space=\"preserve\">"
                + escaped
                + "</w:t></w:r></w:p>"
            )

    document_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
        "<w:body>"
        + "".join(body_parts)
        + "<w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/></w:sectPr>"
        "</w:body></w:document>"
    )

    content_types = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
        "<Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>"
        "</Types>"
    )

    rels = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>"
        "</Relationships>"
    )

    with zipfile.ZipFile(file_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
