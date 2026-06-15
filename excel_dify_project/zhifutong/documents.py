"""Small document helpers used by the demo service."""

import html
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List

_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_paragraph_text(para, ns: str = _WORD_NS) -> str:
    """提取单个 <w:p> 段落的纯文本（拼接其中所有 <w:t>）。"""

    return "".join(node.text or "" for node in para.iter(ns + "t")).strip()


def _docx_table_text(tbl, ns: str = _WORD_NS) -> str:
    """把 <w:tbl> 表格转成纯文本：单元格内文本用空格连接，列用「 | 」分隔，行换行。

    这样表格内容可以和正文一样进入分块与检索，不再被丢弃。
    """

    rows: List[str] = []
    for row in tbl.findall(ns + "tr"):
        cells: List[str] = []
        for cell in row.findall(ns + "tc"):
            # 单元格内可能有多段，逐段取文本后用空格拼成一格。
            cell_text = " ".join(
                text for text in (_docx_paragraph_text(p, ns) for p in cell.iter(ns + "p")) if text
            ).strip()
            cells.append(cell_text)
        # 丢弃整行皆空的表格行。
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def extract_docx_text(file_path: str) -> str:
    """
    使用 Python 标准库读取 docx 正文文本（含表格）。
    只解析 word/document.xml，足够支撑简报模板学习和咨询资料检索。
    按文档顺序遍历 body 直接子节点，段落与表格各取一次，避免表格内段落被重复计入。
    """

    try:
        with zipfile.ZipFile(file_path) as zf:
            xml_bytes = zf.read("word/document.xml")
    except Exception:
        return ""

    ns = _WORD_NS

    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return ""

    body = root.find(ns + "body")
    if body is None:
        body = root

    blocks: List[str] = []
    for child in body:
        if child.tag == ns + "p":
            line = _docx_paragraph_text(child, ns)
            if line:
                blocks.append(line)
        elif child.tag == ns + "tbl":
            table_text = _docx_table_text(child, ns)
            if table_text:
                blocks.append(table_text)

    return "\n".join(blocks)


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
