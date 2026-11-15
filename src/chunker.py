"""Article-level chunker for the BDDK corpus.

The rules are explained in docs/chunking_rules.md.

Input:  data/raw/*.pdf
Output: data/processed/chunks.jsonl (one chunk per line)

Run from the repo root:
    .venv\\Scripts\\python.exe src\\chunker.py
"""

import json
import re
from pathlib import Path

import pymupdf

RAW_DIR = Path("data/raw")
SOURCES_PATH = Path("data/sources.md")
OUT_PATH = Path("data/processed/chunks.jsonl")

# Chunks longer than this (in words, header not included) are split. See rule 3.
MAX_WORDS = 250

# Documents with MADDE structure: file name -> (document type, title)
LAW_DOCUMENTS = {
    "kanun_banka_kredi.pdf": ("kanun", "Banka Kartları ve Kredi Kartları Kanunu"),
    "yonetmelik_banka_kredi_kartlari.pdf": ("yonetmelik", "Banka Kartları ve Kredi Kartları Hakkında Yönetmelik"),
    "yonetmelik_kredi_islemleri.pdf": ("yonetmelik", "Bankaların Kredi İşlemlerine İlişkin Yönetmelik"),
}

# --- Patterns -----------------------------------------------------------------

# "MADDE 22 –", "MADDE 26/A –", "MADDE 1-", "GEÇİCİ MADDE 2 –"
ARTICLE_RE = re.compile(r"^\s*(GEÇİCİ MADDE|EK MADDE|MADDE)\s+(\d+(?:/[A-ZÇĞİÖŞÜ])?)\s*[–-]")

# "DÖRDÜNCÜ BÖLÜM" on its own line
SECTION_RE = re.compile(r"^\s*[A-ZÇĞİÖŞÜ]+ BÖLÜM\s*$")

# Start of the end matter: endnotes, amendment tables, annexes. Everything after it is dropped (rule 5).
END_MATTER_RE = re.compile(r"^\s*(_{5,}|5464 SAYILI KANUNA EK|Ekleri için tıklayınız)", re.MULTILINE)

# A footnote at the bottom of a page: "1 12/11/2019 tarihli ve 7192 sayılı Kanunun ..."
FOOTNOTE_START_RE = re.compile(r"^\s*(\d{1,2}) \d{1,2}/\d{1,2}/\d{4} tarihli")

# Amendment tags and endnote references in an article heading:
# "(Değişik başlık:RG-28/3/2020-31082)", "(5)". They stay in the article text, not in the header.
HEADING_TAG_RE = re.compile(r"\((?:Değişik|Ek|Mülga)[^)]*\)|\(\d+\)")

# Lines that start a list item; such a line is never an article heading
LIST_ITEM_RE = re.compile(r"^(\(\d+\)|[a-zçğıöşü]\)|\d+[-.)]|[-•])")

# Board Decision header values
DECISION_NO_RE = re.compile(r"Karar Sayısı\s*:\s*(\d+)")
DECISION_DATE_RE = re.compile(r"Karar Tarihi\s*:\s*(\d{2})\.(\d{2})\.(\d{4})")

# Board Decision boilerplate (rule 5): everything up to "... incelenmesi sonucunda;" ...
DECISION_INTRO_RE = re.compile(r"^.*?sonucunda\s*;", re.DOTALL)
# ... and the closing item "- Bu Kararın Kuruluş Birliklerine duyurulmasına ... karar verilmiştir."
DECISION_CLOSING_RE = re.compile(
    r"^[ \t]*(?:[-–]|\d+[-)]|[A-ZÇ][-)])?\s*Bu [Kk]ararın,?\s+Kuruluş Birliklerine.*",
    re.DOTALL | re.MULTILINE,
)

# Where long text may be split, from the largest unit to the smallest
LAW_SPLIT_PATTERNS = [
    r"^\(\d+\)",           # paragraph (fıkra): (1), (2)
    r"^[a-zçğıöşü]\)",     # item (bent): a), b)
]
DECISION_SPLIT_PATTERNS = [
    r"^[A-ZÇ]-",           # A-, B-
    r"^\d+-",              # 1-, 2-
    r"^\d+\)",             # 1), 2)
    r"^[a-zçğıöşü]\)",     # a), b)
    r"^[-•]",              # dash or bullet items
]

# Private use characters: in this corpus they are always broken bullet glyphs
PRIVATE_USE_RE = re.compile("[-]")


# --- Small helpers --------------------------------------------------------------

def word_count(text):
    return len(text.split())


def clean_lines(text):
    """Strip each line, drop empty lines and fix broken bullet glyphs."""
    text = PRIVATE_USE_RE.sub("•", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def load_decision_titles():
    """Read the official Board Decision titles from the table in data/sources.md.

    Returns {file name: official title}. Columns: | File | No. | Date | Topic | Official title | ID |
    """
    titles = {}
    for line in SOURCES_PATH.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) > 5 and cells[1].startswith("`kurul_"):
            titles[cells[1].strip("`")] = cells[5]
    return titles


def read_pages(path):
    with pymupdf.open(path) as doc:
        return [page.get_text() for page in doc]


def join_open_parentheses(text):
    """Join a line that opens a parenthesis but does not close it with the next line.

    Example: "... (Değişik başlık:" + "28868)(5)" becomes one line, so a wrapped
    article heading is not mistaken for the end of the previous article.
    """
    lines = text.split("\n")
    joined = []
    for line in lines:
        if joined and joined[-1].count("(") > joined[-1].count(")"):
            joined[-1] = joined[-1].rstrip() + " " + line.strip()
        else:
            joined.append(line)
    return "\n".join(joined)


# --- Footnotes (rule 5) ---------------------------------------------------------

def remove_footnotes(pages):
    """Cut footnote blocks from the bottom of each page.

    Returns the remaining text and a dict {footnote number: footnote text}.
    """
    footnotes = {}
    kept_pages = []
    for page in pages:
        lines = page.split("\n")
        start = next((i for i, line in enumerate(lines) if FOOTNOTE_START_RE.match(line)), None)
        if start is not None:
            current_number = None
            for line in lines[start:]:
                match = FOOTNOTE_START_RE.match(line)
                if match:
                    current_number = match.group(1)
                    footnotes[current_number] = line.strip()[len(current_number):].strip()
                elif line.strip():
                    footnotes[current_number] += " " + line.strip()
            lines = lines[:start]
        kept_pages.append("\n".join(lines))
    return "\n".join(kept_pages), footnotes


def mark_footnote_references(text, footnotes):
    """Turn a footnote number stuck to a word ("sağlamaktır.1") into a marker "[^1]"."""
    for number in footnotes:
        text = re.sub(rf"(?<=[A-Za-zÇĞİÖŞÜçğıöşüâîû.,;:)”’]){number}(?=\s|$)", f"[^{number}]", text, flags=re.MULTILINE)
    return text


def pop_footnote_markers(text, footnotes):
    """Remove the markers from the text and return the footnotes they point to."""
    numbers = re.findall(r"\[\^(\d+)\]", text)
    text = re.sub(r"\[\^\d+\]", "", text)
    return text, [footnotes[n] for n in numbers]


# --- Splitting (rules 1-3) ------------------------------------------------------

def split_at(text, pattern):
    """Split text at every line that matches the pattern."""
    lines = text.split("\n")
    segments = [[]]
    for line in lines:
        if re.match(pattern, line) and segments[-1]:
            segments.append([])
        segments[-1].append(line)
    return ["\n".join(segment) for segment in segments]


def pack(pieces):
    """Join consecutive pieces as long as the result stays within MAX_WORDS."""
    parts = []
    current = ""
    for piece in pieces:
        if current and word_count(current) + word_count(piece) > MAX_WORDS:
            parts.append(current)
            current = piece
        else:
            current = current + "\n" + piece if current else piece
    if current:
        parts.append(current)
    return parts


def split_text(text, patterns):
    """Split text into parts of at most MAX_WORDS words.

    Tries the patterns in order (largest unit first). A part that is still too
    long is split with the next pattern. If no pattern is left, it is split by lines.
    """
    if word_count(text) <= MAX_WORDS:
        return [text]
    for i, pattern in enumerate(patterns):
        segments = split_at(text, pattern)
        if len(segments) > 1:
            pieces = []
            for segment in segments:
                pieces.extend(split_text(segment, patterns[i + 1:]))
            return pack(pieces)
    return pack(text.split("\n"))


# --- Laws and regulations -------------------------------------------------------

def is_heading_line(line):
    """An article heading line: not empty, no sentence-ending punctuation, not a list item."""
    line = re.sub(r"\[\^\d+\]$", "", line.strip())
    return bool(line) and not line.endswith((".", ":", ";", ",")) and not LIST_ITEM_RE.match(line)


def is_title_case(line):
    """Section titles capitalize every word: "Kredi Komitesi" (an article heading does not)."""
    words = [word for word in line.split() if len(word) >= 4]
    return bool(words) and all(word[0].isupper() for word in words)


def parse_articles(text):
    """Split the text of a law or regulation into articles.

    The heading of an article is the block of heading lines just above its MADDE line.
    Section headings are removed from the text and kept as the "section" of the next articles.
    """
    lines = text.split("\n")
    articles = []
    current = None
    body = []          # before the first article this holds the title page, which is dropped
    section = ""
    i = 0
    while i < len(lines):
        line = lines[i]

        if SECTION_RE.match(line):
            # Section title: first non-empty line, plus following title-case lines,
            # but never the line right above a MADDE line (that one is the article heading)
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            title = [lines[i].strip()]
            i += 1
            while (i + 1 < len(lines) and is_title_case(lines[i])
                   and not ARTICLE_RE.match(lines[i + 1])):
                title.append(lines[i].strip())
                i += 1
            section = " ".join(title)
            continue

        match = ARTICLE_RE.match(line)
        if match:
            heading = []
            while len(body) > (1 if current else 0) and is_heading_line(body[-1]):
                heading.insert(0, body.pop().strip())
            if current:
                current["text"] = "\n".join(body)
                articles.append(current)
            kind, number = match.groups()
            current = {
                "label": f"{kind} {number}",
                "article_no": number if kind == "MADDE" else f"{kind.split()[0]} {number}",
                "heading": " ".join(heading),
                "section": section,
            }
            body = [line]
        else:
            body.append(line)
        i += 1

    if current:
        current["text"] = "\n".join(body)
        articles.append(current)
    return articles


def chunk_law(path):
    doc_type, title = LAW_DOCUMENTS[path.name]
    text, footnotes = remove_footnotes(read_pages(path))
    text = END_MATTER_RE.split(text, maxsplit=1)[0]
    text = join_open_parentheses(text)
    text = mark_footnote_references(text, footnotes)

    chunks = []
    for article in parse_articles(text):
        # Footnotes belong to the whole article (heading included), so every part gets them
        heading, heading_footnotes = pop_footnote_markers(article["heading"], footnotes)
        heading = " ".join(HEADING_TAG_RE.sub("", heading).split())
        body, body_footnotes = pop_footnote_markers(article["text"], footnotes)
        article_footnotes = heading_footnotes + body_footnotes
        parts = split_text(clean_lines(body), LAW_SPLIT_PATTERNS)
        for part_no, part in enumerate(parts, start=1):
            header = f"{title} – {article['label']}"
            if heading:
                header += f" – {heading}"
            if len(parts) > 1:
                header += f" ({part_no}/{len(parts)})"
            chunks.append({
                "chunk_id": f"{path.stem}:{article['article_no']}:{part_no}",
                "source_file": path.name,
                "doc_type": doc_type,
                "doc_title": title,
                "article_no": article["article_no"],
                "article_heading": heading,
                "section": article["section"],
                "decision_no": None,
                "decision_date": None,
                "part": part_no,
                "part_count": len(parts),
                "footnotes": article_footnotes,
                "word_count": word_count(part),
                "text": header + "\n" + part,
            })
    return chunks


# --- Board Decisions ------------------------------------------------------------

def chunk_decision(path, official_title):
    text, footnotes = remove_footnotes(read_pages(path))
    text = mark_footnote_references(text, footnotes)

    decision_no = DECISION_NO_RE.search(text).group(1)
    day, month, year = DECISION_DATE_RE.search(text).groups()
    decision_date = f"{year}-{month}-{day}"

    body = DECISION_INTRO_RE.sub("", text, count=1)
    body = DECISION_CLOSING_RE.sub("", body, count=1)
    body, decision_footnotes = pop_footnote_markers(body, footnotes)

    parts = split_text(clean_lines(body), DECISION_SPLIT_PATTERNS)
    chunks = []
    for part_no, part in enumerate(parts, start=1):
        header = f"{official_title} – Karar Sayısı: {decision_no} – Karar Tarihi: {day}.{month}.{year}"
        if len(parts) > 1:
            header += f" ({part_no}/{len(parts)})"
        chunks.append({
            "chunk_id": f"{path.stem}:{part_no}",
            "source_file": path.name,
            "doc_type": "kurul_karari",
            "doc_title": official_title,
            "article_no": None,
            "article_heading": None,
            "section": None,
            "decision_no": decision_no,
            "decision_date": decision_date,
            "part": part_no,
            "part_count": len(parts),
            "footnotes": decision_footnotes,
            "word_count": word_count(part),
            "text": header + "\n" + part,
        })
    return chunks


# --- Main -----------------------------------------------------------------------

def main():
    decision_titles = load_decision_titles()
    all_chunks = []
    for path in sorted(RAW_DIR.glob("*.pdf")):
        if path.name in LAW_DOCUMENTS:
            chunks = chunk_law(path)
        else:
            # A KeyError here means the file is missing from the table in data/sources.md
            chunks = chunk_decision(path, decision_titles[path.name])
        split_units = len({c["chunk_id"].rsplit(":", 1)[0] for c in chunks if c["part_count"] > 1})
        print(f"{path.name:<40} chunks={len(chunks):>3}  split={split_units:>2}  "
              f"max_words={max(c['word_count'] for c in chunks)}")
        all_chunks.extend(chunks)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    print(f"\n{len(all_chunks)} chunks written to {OUT_PATH}")


if __name__ == "__main__":
    main()
