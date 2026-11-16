"""Check that numbers survive PDF extraction and chunking.

Report only; nothing is changed. Two checks:
1. Number inventory per document: every number in the chunks must also appear in
   the raw PDF text. Numbers that appear only in the raw text are listed, because
   they should all come from parts the chunker removes on purpose (page numbers,
   boilerplate, end matter, footnote markers).
2. Suspicious patterns in the chunk text that usually mean a number was broken.
"""

import json
import re
from collections import Counter
from pathlib import Path

import pymupdf

RAW_DIR = Path("data/raw")
CHUNKS_PATH = Path("data/processed/chunks.jsonl")

# A number with optional thousands, decimal or date separators: 250.000, 1,04, 1/1/2014, 31255
NUMBER_RE = re.compile(r"\d+(?:[.,/]\d+)*")

SUSPICIOUS_PATTERNS = {
    # "250.\n000" or "250. 000": a thousands separator followed by a break
    "split thousands": re.compile(r"\b\d{1,3}\.\s+\d{3}\b"),
    # "1/1/\n2014" or "1/ 1/2014": a date with a break inside
    "split date": re.compile(r"\b\d{1,2}/\s+\d{1,2}/\d{4}\b|\b\d{1,2}/\d{1,2}/\s+\d{4}\b"),
    # "sağlamaktır1": a digit stuck to the end of a word (a footnote marker that was not removed)
    "digit after letter": re.compile(r"[a-zçğıöşü]\d"),
    # "%\n10": a leading percent sign (Turkish style "% 18") separated from its number by a line break.
    # "70%" at the end of a table cell is fine, so a % right after a digit is not matched.
    "split percent": re.compile(r"(?<!\d)%\n\s*\d"),
}


def raw_text(path):
    with pymupdf.open(path) as doc:
        return "".join(page.get_text() for page in doc)


def chunk_side_text(chunks):
    """Body text of all chunks of one document, plus each footnote once.

    The header (first line) is left out because the chunker writes it, not the PDF.
    Footnotes are attached to every part of an article, so they are deduplicated.
    """
    bodies = [c["text"].split("\n", 1)[1] for c in chunks]
    footnotes = dict.fromkeys(f for c in chunks for f in c["footnotes"])
    return "\n".join(bodies + list(footnotes))


def context(text, start, end, width=30):
    return text[max(0, start - width):end + width].replace("\n", "⏎")


def main():
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    by_source = {}
    for chunk in chunks:
        by_source.setdefault(chunk["source_file"], []).append(chunk)

    errors = 0
    print("=== 1. Number inventory (chunks vs raw PDF) ===")
    for source, source_chunks in sorted(by_source.items()):
        raw_numbers = Counter(NUMBER_RE.findall(raw_text(RAW_DIR / source)))
        chunk_numbers = Counter(NUMBER_RE.findall(chunk_side_text(source_chunks)))
        extra = chunk_numbers - raw_numbers  # in chunks, not in the PDF: should never happen
        missing = raw_numbers - chunk_numbers  # removed on purpose, listed for review
        errors += sum(extra.values())
        print(f"{source}: raw {sum(raw_numbers.values())}, chunks {sum(chunk_numbers.values())}, "
              f"only in raw {sum(missing.values())}, only in chunks {sum(extra.values())}")
        if extra:
            print(f"  ERROR only in chunks: {dict(extra)}")
        if missing:
            print(f"  only in raw: {' '.join(sorted(missing.elements()))}")

    print("\n=== 2. Suspicious patterns in chunk text ===")
    for chunk in chunks:
        text = chunk["text"]
        for name, pattern in SUSPICIOUS_PATTERNS.items():
            for match in pattern.finditer(text):
                errors += 1
                print(f"{chunk['chunk_id']}: {name}: ...{context(text, match.start(), match.end())}...")

    print(f"\nTotal problems: {errors}")


if __name__ == "__main__":
    main()
