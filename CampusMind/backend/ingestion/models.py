from dataclasses import dataclass, field


@dataclass
class ExtractedSection:
    """A contiguous extracted unit (prose, heading, table, or OCR text)."""

    text: str
    page: int = 1
    section_title: str = ""
    block_type: str = "text"  # "text" | "table" | "ocr"


@dataclass
class ExtractedDocument:
    """Normalized representation of any parsed source document."""

    document_id: str
    source: str
    file_type: str
    title: str = ""
    sections: list[ExtractedSection] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
