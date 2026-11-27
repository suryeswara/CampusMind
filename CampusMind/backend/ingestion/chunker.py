from __future__ import annotations

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.ingestion.models import ExtractedDocument, ExtractedSection


def normalize_metadata(
    doc: ExtractedDocument,
    section: ExtractedSection,
    chunk_idx: int,
    start_char: int,
    end_char: int,
) -> dict:
    """Return normalized metadata with source evidence tracking fields."""
    return {
        "source": doc.source,
        "document_id": doc.document_id,
        "file_type": doc.file_type,
        "title": doc.title,
        "page": max(1, int(section.page)),
        "section_title": section.section_title,
        "block_type": section.block_type,
        "chunk_id": f"{doc.source}:{max(1, int(section.page))}:{chunk_idx}",
        "start_char": start_char,
        "end_char": end_char,
    }


def _split_table_markdown(table_md: str, chunk_size: int) -> list[tuple[str, int]]:
    """Split a large Markdown table by rows while repeating the 2-line header."""
    if len(table_md) <= chunk_size:
        return [(table_md, 0)]

    lines = table_md.splitlines()
    if len(lines) < 3:
        return [(table_md, 0)]

    header = "\n".join(lines[:2])
    chunks: list[tuple[str, int]] = []
    cur_lines = [header]
    cur_start = 0
    offset = len(header) + 1

    for row in lines[2:]:
        candidate = "\n".join(cur_lines + [row])
        if len(candidate) > chunk_size and len(cur_lines) > 1:
            chunks.append(("\n".join(cur_lines), cur_start))
            cur_lines = [header, row]
            cur_start = offset
        else:
            cur_lines.append(row)
        offset += len(row) + 1

    if len(cur_lines) > 1 or not chunks:
        chunks.append(("\n".join(cur_lines), cur_start))
    return chunks


def chunk_extracted_document(
    doc: ExtractedDocument, chunk_size: int, chunk_overlap: int
) -> list[Document]:
    """Split an ExtractedDocument into structure-aware LangChain Documents."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        add_start_index=True,
    )
    chunks: list[Document] = []
    idx = 0
    doc_offset = 0

    for section in doc.sections:
        text = section.text.strip()
        if not text:
            continue

        if section.block_type == "table":
            parts = _split_table_markdown(text, chunk_size)
            for part_text, rel_start in parts:
                start_char = doc_offset + rel_start
                end_char = start_char + len(part_text)
                meta = normalize_metadata(doc, section, idx, start_char, end_char)
                chunks.append(Document(page_content=part_text, metadata=meta))
                idx += 1
        else:
            base = Document(page_content=text, metadata={})
            for piece in splitter.split_documents([base]):
                content = piece.page_content.strip()
                if not content:
                    continue
                rel_start = int(piece.metadata.get("start_index", 0))
                start_char = doc_offset + rel_start
                end_char = start_char + len(content)
                meta = normalize_metadata(doc, section, idx, start_char, end_char)
                chunks.append(Document(page_content=content, metadata=meta))
                idx += 1

        doc_offset += len(text) + 2

    return chunks
