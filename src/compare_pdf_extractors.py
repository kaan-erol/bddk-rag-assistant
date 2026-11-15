"""Compare text extraction from pymupdf and pdfplumber on sample PDFs.

For each sample file and each library this script:
- writes the extracted text to data/extract_compare/<library>/<file>.txt
- prints simple checks (time, Turkish characters, MADDE headings, bad characters)
- prints numbers that one library found and the other did not

This is a one-off script used to choose the PDF library. pymupdf was chosen,
so pdfplumber is not in requirements.txt. To run it again:
    pip install pdfplumber
    .venv\\Scripts\\python.exe src\\compare_pdf_extractors.py
(run from the repo root)
"""

import re
import time
from pathlib import Path

import pdfplumber
import pymupdf

RAW_DIR = Path("data/raw")
OUT_DIR = Path("data/extract_compare")

# Picked because each one showed a possible extraction problem
SAMPLE_FILES = [
    "kurul_05.01.2023_10479.pdf",           # bullets came out as a broken character
    "kurul_29.01.2026_11364.pdf",           # housing loan table
    "kurul_29.01.2026_11367.pdf",           # many numbers: 400.000, %50, dates
    "yonetmelik_banka_kredi_kartlari.pdf",  # small dense font, amendment tags
    "yonetmelik_kredi_islemleri.pdf",       # main regulation, MADDE structure
    "kanun_banka_kredi.pdf",                # footnotes at the bottom of pages
]

TURKISH_CHARS = "çğıöşüÇĞİÖŞÜ"

# A line that starts with "MADDE <number>"
MADDE_RE = re.compile(r"^\s*MADDE\s+\d+", re.MULTILINE)

# Anything that looks like a number: 125.000 / %50 / 01.01.2027 / 12/A / 3
NUMBER_RE = re.compile(r"%?\d[\d.,/]*\d|%?\d")

# Private use area characters and the replacement character: signs of a broken glyph
BAD_CHAR_RE = re.compile("[-�]")


def extract_pymupdf(path):
    with pymupdf.open(path) as doc:
        return "\n".join(page.get_text() for page in doc)


def extract_pdfplumber(path):
    with pdfplumber.open(path) as pdf:
        # extract_text() returns None for a page without text
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


EXTRACTORS = {
    "pymupdf": extract_pymupdf,
    "pdfplumber": extract_pdfplumber,
}


def main():
    for file_name in SAMPLE_FILES:
        path = RAW_DIR / file_name
        print(f"\n=== {file_name} ===")
        print(f"{'library':<12}{'seconds':>9}{'chars':>8}{'turkish':>9}{'madde':>7}{'bad':>5}")

        numbers_by_library = {}
        for library, extract in EXTRACTORS.items():
            start = time.perf_counter()
            text = extract(path)
            seconds = time.perf_counter() - start

            out_path = OUT_DIR / library / (path.stem + ".txt")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text, encoding="utf-8")

            turkish = sum(text.count(c) for c in TURKISH_CHARS)
            madde = len(MADDE_RE.findall(text))
            bad = len(BAD_CHAR_RE.findall(text))
            print(f"{library:<12}{seconds:>9.3f}{len(text):>8}{turkish:>9}{madde:>7}{bad:>5}")

            numbers_by_library[library] = set(NUMBER_RE.findall(text))

        only_pymupdf = numbers_by_library["pymupdf"] - numbers_by_library["pdfplumber"]
        only_pdfplumber = numbers_by_library["pdfplumber"] - numbers_by_library["pymupdf"]
        print(f"numbers only in pymupdf:    {sorted(only_pymupdf)[:15]}")
        print(f"numbers only in pdfplumber: {sorted(only_pdfplumber)[:15]}")


if __name__ == "__main__":
    main()
