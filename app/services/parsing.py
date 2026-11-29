"""
File parsers for the ingestion pipeline.

Every parser returns a `ParsedDocument`: plain text split into one or more
sections, each with a little metadata about where it came from (a page, a
slide, a sheet,...). Keeping one shape for all formats lets the chunker attach
the same metadata to every chunk, whatever the source file was.

Office formats are read directly from their OOXML zip contents with the
standard library, so no extra dependencies (python-docx, openpyxl, ...) are
needed.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from pypdf import PdfReader

# Extension -> normalised label stored in every chunk's metadata.
EXTENSION_TYPES: dict[str, str] = {
    ".pdf": "pdf",
    ".txt": "text",
    ".text": "text",
    ".log": "text",
    ".md": "markdown",
    ".markdown": "markdown",
    ".csv": "csv",
    ".tsv": "csv",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".xml": "xml",
    ".html": "html",
    ".htm": "html",
    ".docx": "docx",
    ".pptx": "pptx",
    ".xlsx": "xlsx",
}

SUPPORTED_EXTENSIONS = ", ".join(sorted(EXTENSION_TYPES))

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


@dataclass(frozen=True)
class ParsedSection:
    """A self-contained piece of text, e.g. one PDF page or one PPT slide."""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedDocument:
    """The normalised output of any parser."""

    file_type: str
    sections: list[ParsedSection]

    @property
    def text(self) -> str:
        """All sections joined, used to detect documents with no useful text."""
        return "\n\n".join(section.text for section in self.sections)


def detect_file_type(filename: str) -> str:
    """Return the normalised type for a filename, or raise ValueError."""
    extension = Path(filename).suffix.lower()
    try:
        return EXTENSION_TYPES[extension]
    except KeyError as exc:
        raise ValueError(
            f"Unsupported file type '{extension or 'none'}'. "
            f"Supported files: {SUPPORTED_EXTENSIONS}."
        ) from exc


def parse_document(filename: str, file_bytes: bytes) -> ParsedDocument:
    """Parse uploaded bytes into text + section metadata."""
    file_type = detect_file_type(filename)

    try:
        if file_type == "pdf":
            document = _parse_pdf(file_bytes)
        elif file_type == "html":
            document = _parse_html(file_bytes)
        elif file_type == "docx":
            document = _parse_docx(file_bytes)
        elif file_type == "pptx":
            document = _parse_pptx(file_bytes)
        elif file_type == "xlsx":
            document = _parse_xlsx(file_bytes)
        else:
            document = _parse_plain_text(file_bytes, file_type)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            f"Could not read this {file_type.upper()} file. "
            "It may be corrupted or use an unsupported format."
        ) from exc

    if not document.text.strip():
        raise ValueError(
            "No extractable text found in this file. "
            "It may be empty, scanned, or image-only."
        )
    return document


def _parse_pdf(file_bytes: bytes) -> ParsedDocument:
    """One section per page, so chunks can cite a page number."""
    reader = PdfReader(io.BytesIO(file_bytes))
    sections = [
        ParsedSection(
            text=page.extract_text() or "",
            metadata={"page": number},
        )
        for number, page in enumerate(reader.pages, start=1)
    ]
    return ParsedDocument(file_type="pdf", sections=sections)


def _decode_text(file_bytes: bytes) -> str:
    """Decode text files, tolerating UTF-8 BOMs and Windows encodings."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return file_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return file_bytes.decode("utf-8", errors="replace")


def _parse_plain_text(file_bytes: bytes, file_type: str) -> ParsedDocument:
    """Text, Markdown, CSV, JSON, YAML, XML, logs, etc."""
    section = ParsedSection(text=_decode_text(file_bytes))
    return ParsedDocument(file_type=file_type, sections=[section])


class _HTMLTextExtractor(HTMLParser):
    """Collect visible text while skipping script/style blocks."""

    _SKIP_TAGS = {"script", "style", "noscript"}
    _BLOCK_TAGS = {
        "br", "div", "p", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
        "section", "article", "header", "footer", "blockquote", "pre",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1
        elif tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data.strip():
            self.parts.append(data)


def _parse_html(file_bytes: bytes) -> ParsedDocument:
    extractor = _HTMLTextExtractor()
    extractor.feed(_decode_text(file_bytes))
    lines = [" ".join(line.split()) for line in "".join(extractor.parts).splitlines()]
    text = "\n".join(line for line in lines if line)
    return ParsedDocument(file_type="html", sections=[ParsedSection(text=text)])


def _parse_docx(file_bytes: bytes) -> ParsedDocument:
    """Read paragraph text from a Word .docx zip."""
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))

    paragraphs = []
    for paragraph in root.iter(f"{_W_NS}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{_W_NS}t"))
        if text.strip():
            paragraphs.append(text)

    return ParsedDocument(
        file_type="docx",
        sections=[ParsedSection(text="\n\n".join(paragraphs))],
    )


def _slide_number(name: str) -> int:
    match = re.search(r"(\d+)\.xml$", name)
    return int(match.group(1)) if match else 0


def _parse_pptx(file_bytes: bytes) -> ParsedDocument:
    """One section per slide, so chunks can cite a slide number."""
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
        slide_paths = sorted(
            (
                name for name in archive.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
            ),
            key=_slide_number,
        )
        sections = []
        for number, path in enumerate(slide_paths, start=1):
            root = ET.fromstring(archive.read(path))
            lines = [
                (node.text or "").strip()
                for node in root.iter(f"{_A_NS}t")
                if (node.text or "").strip()
            ]
            sections.append(
                ParsedSection(
                    text="\n".join(lines),
                    metadata={"slide": number},
                )
            )

    return ParsedDocument(file_type="pptx", sections=sections)


def _sheet_number(name: str) -> int:
    match = re.search(r"(\d+)\.xml$", name)
    return int(match.group(1)) if match else 0


def _parse_xlsx(file_bytes: bytes) -> ParsedDocument:
    """One section per worksheet, with shared strings resolved."""
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
        names = archive.namelist()

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.iter(f"{_S_NS}si"):
                shared_strings.append(
                    "".join(node.text or "" for node in item.iter(f"{_S_NS}t"))
                )

        # Map worksheet paths to their human-readable sheet names.
        targets: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            root = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            for rel in root.iter(f"{_PKG_REL_NS}Relationship"):
                target = rel.get("Target", "").lstrip("/")
                if target and not target.startswith("xl/"):
                    target = f"xl/{target}"
                targets[rel.get("Id", "")] = target

        sheet_names: dict[str, str] = {}
        if "xl/workbook.xml" in names:
            root = ET.fromstring(archive.read("xl/workbook.xml"))
            for sheet in root.iter(f"{_S_NS}sheet"):
                path = targets.get(sheet.get(f"{_R_NS}id", ""), "")
                sheet_names[path] = sheet.get("name", "")

        sections = []
        sheet_paths = sorted(
            (
                name for name in names
                if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)
            ),
            key=_sheet_number,
        )
        for path in sheet_paths:
            root = ET.fromstring(archive.read(path))
            rows = []
            for row in root.iter(f"{_S_NS}row"):
                values = []
                for cell in row.iter(f"{_S_NS}c"):
                    value_element = cell.find(f"{_S_NS}v")
                    inline_element = cell.find(f"{_S_NS}is")
                    if value_element is not None:
                        value = value_element.text or ""
                        if cell.get("t") == "s":  # index into sharedStrings
                            index = int(value)
                            value = (
                                shared_strings[index]
                                if index < len(shared_strings)
                                else ""
                            )
                    elif inline_element is not None:
                        value = "".join(
                            node.text or "" for node in inline_element.iter(f"{_S_NS}t")
                        )
                    else:
                        value = ""
                    if value.strip():
                        values.append(value.strip())
                if values:
                    rows.append(" | ".join(values))
            sections.append(
                ParsedSection(
                    text="\n".join(rows),
                    metadata={"sheet": sheet_names.get(path, "Sheet")},
                )
            )

    return ParsedDocument(file_type="xlsx", sections=sections)
