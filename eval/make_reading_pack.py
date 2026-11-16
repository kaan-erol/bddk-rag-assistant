"""Build a reading pack for annotating the test set.

Groups the test questions by topic and puts the text to read under each group,
so a topic is read once and all its questions are answered while it is fresh.
The grouping is only a reading guide: it narrows where to look, it does not say
which article is the answer. Output: eval/reading_pack.md (generated, not committed).
"""

import csv
import json
from pathlib import Path

CHUNKS_PATH = Path("data/processed/chunks.jsonl")
TESTSET_PATH = Path("eval/testset.csv")
OUT_PATH = Path("eval/reading_pack.md")

LAW = "kanun_banka_kredi.pdf"
CARD_REG = "yonetmelik_banka_kredi_kartlari.pdf"
CREDIT_REG = "yonetmelik_kredi_islemleri.pdf"


def article_number(article_no):
    """'26/A' -> 26, 'GEÇİCİ 2' -> None."""
    head = article_no.split("/")[0]
    return int(head) if head.isdigit() else None


def in_range(first, last):
    """Articles first..last, their lettered variants (26/A) and all transitional articles."""
    def check(chunk):
        number = article_number(chunk["article_no"])
        return number is None or first <= number <= last
    return check


# (title, question ids, list of (source file, article filter or None for the whole document))
GROUPS = [
    (
        "1. Kurul kararları (taksit, asgari ödeme, tüketici/taşıt/konut kredisi, KMH, yapılandırma)",
        ["A15", "B04", "B07", "B08", "B10", "B11", "C06", "C07", "C08", "C09", "C10", "C11", "C12", "C15",
         "D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09", "D10", "D11", "D12", "D13", "D14"],
        [("kurul", None)],
    ),
    (
        "2. Kart sözleşmesi ve kullanımı (kanun + kart yönetmeliği)",
        ["A01", "A02", "A03", "A04", "A05", "A06", "A07", "A08", "A09", "A10", "A13",
         "B01", "B02", "B03", "B05", "B06", "B09", "B12", "B13", "B14", "B15",
         "C01", "C02", "C03", "C04", "C05", "C13", "C14", "D15"],
        [(LAW, in_range(8, 26)), (LAW, lambda c: c["article_no"] == "43"), (CARD_REG, in_range(17, 23))],
    ),
    (
        "3. Bankaların Kredi İşlemlerine İlişkin Yönetmelik",
        ["A11", "A12", "A14"],
        [(CREDIT_REG, None)],
    ),
    (
        "4. Cevapsız sorular (E): okuma yok, eval/search_corpus.py ile ara",
        ["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E09", "E10"],
        [],
    ),
]


def select_chunks(chunks, source, article_filter):
    if source == "kurul":
        # Oldest first, so a chain of decisions (old value -> new value) reads in order
        decisions = [c for c in chunks if c["doc_type"] == "kurul_karari"]
        return sorted(decisions, key=lambda c: (c["decision_date"], c["decision_no"], c["part"]))
    selected = [c for c in chunks if c["source_file"] == source]
    if article_filter:
        selected = [c for c in selected if article_filter(c)]
    return selected


def main():
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    with open(TESTSET_PATH, encoding="utf-8", newline="") as f:
        questions = {row["id"]: row["question"] for row in csv.DictReader(f)}

    # Every question must be in exactly one group
    grouped = [qid for _, ids, _ in GROUPS for qid in ids]
    assert sorted(grouped) == sorted(questions), "Each test question must be in exactly one group"

    lines = ["# Reading pack for the test set", "",
             "Read one group, then answer its questions in eval/testset.csv.", ""]
    for title, ids, sources in GROUPS:
        lines += [f"## {title}", "", "### Sorular", ""]
        lines += [f"- **{qid}** {questions[qid]}" for qid in ids]
        lines += ["", "### Okunacak metin", ""]
        for source, article_filter in sources:
            for chunk in select_chunks(chunks, source, article_filter):
                header, body = chunk["text"].split("\n", 1)
                lines += [f"**{header}**  ", f"`{chunk['chunk_id']}`", "", body, ""]
        lines.append("")

    OUT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    for title, ids, sources in GROUPS:
        words = sum(len(c["text"].split()) for s, f in sources for c in select_chunks(chunks, s, f))
        print(f"  {title[:45]:<45} {len(ids):>2} questions, ~{words} words to read")


if __name__ == "__main__":
    main()
