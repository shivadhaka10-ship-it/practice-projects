"""Load the Meridian docs and split them into retrievable chunks.

Each chunk is one paragraph, tagged with the document it came from. The
document title is kept with every chunk and used when matching, so a short
paragraph still carries its topic (e.g. the word "pricing").
"""

import os

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DOCS_DIR = os.path.join(_HERE, "..", "data", "docs")


def load_documents(docs_dir=None):
    docs_dir = docs_dir or DEFAULT_DOCS_DIR
    documents = []
    for name in sorted(os.listdir(docs_dir)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(docs_dir, name)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        doc_id = name[:-3]
        first_line = text.strip().splitlines()[0] if text.strip() else doc_id
        title = first_line.lstrip("#").strip()
        documents.append({"doc_id": doc_id, "title": title, "text": text})
    return documents


def _split_paragraphs(text):
    blocks, current = [], []
    for line in text.splitlines():
        if line.strip():
            current.append(line.strip())
        elif current:
            blocks.append(" ".join(current))
            current = []
    if current:
        blocks.append(" ".join(current))
    # Drop the markdown H1 title line; it is kept separately on each chunk.
    paragraphs = [b for b in blocks if not b.startswith("# ")]
    # Keep a list with the sentence that introduces it: if a paragraph ends
    # with a colon, fold the following paragraph into it. This stops a terse
    # value line ("- Business: 3,000 requests/min") from being split away from
    # the question-shaped lead-in that the retriever matches on.
    merged = []
    for para in paragraphs:
        if merged and merged[-1].rstrip().endswith(":"):
            merged[-1] = f"{merged[-1]} {para}"
        else:
            merged.append(para)
    return merged


def load_chunks(docs_dir=None):
    chunks = []
    for doc in load_documents(docs_dir):
        for i, para in enumerate(_split_paragraphs(doc["text"])):
            chunks.append({
                "doc_id": doc["doc_id"],
                "title": doc["title"],
                "chunk_id": f"{doc['doc_id']}#{i}",
                "text": para,
                # what the retriever actually matches against:
                "search_text": f"{doc['title']}. {para}",
            })
    return chunks
