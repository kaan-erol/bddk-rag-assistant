"""Add validity fields to every chunk.

Reads the structural chunks from the chunker and the hand-checked exception
table, applies the defaults from docs/validity_rules.md and writes a new file.
The chunker output itself is not changed.
"""

import csv
import json
from pathlib import Path

CHUNKS_PATH = Path("data/processed/chunks.jsonl")
VALIDITY_PATH = Path("data/validity.csv")
OUT_PATH = Path("data/processed/chunks_with_validity.jsonl")

# Rule 5: the corpus is frozen at this date. ISO strings compare correctly as text.
AS_OF = "2026-11-15"

STATUSES = {"in_force", "partially_superseded", "superseded", "expired"}

# Rule 4: in-force date of each law/regulation, from its "Yürürlük" article.
# Board Decisions use their decision date instead.
DOCUMENT_EFFECTIVE_DATES = {
    "kanun_banka_kredi.pdf": "2006-03-01",  # MADDE 49: in force on publication, RG 1/3/2006
    "yonetmelik_banka_kredi_kartlari.pdf": "2007-03-01",  # MADDE 29(1)(b): valid from 1/3/2007
    "yonetmelik_kredi_islemleri.pdf": "2024-01-01",  # MADDE 19(1)(b)
}


def normalize(text):
    """Collapse all whitespace so a quote matches across PDF line breaks."""
    return " ".join(text.split())


def default_fields(chunk):
    """Validity fields for a chunk that has no row in validity.csv."""
    if chunk["doc_type"] == "kurul_karari":
        effective_date = chunk["decision_date"]
    else:
        effective_date = DOCUMENT_EFFECTIVE_DATES[chunk["source_file"]]
    return {
        "effective_date": effective_date,
        "status": "in_force",
        "superseded_by": [],
        "valid_until": "",
        "validity_notes": "",
    }


def load_exceptions(chunk_ids):
    """Read validity.csv; stop on errors that would produce wrong data."""
    rows = {}
    with open(VALIDITY_PATH, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            chunk_id = row["chunk_id"]
            if chunk_id not in chunk_ids:
                raise ValueError(f"Unknown chunk_id in validity.csv: {chunk_id}")
            if chunk_id in rows:
                raise ValueError(f"Duplicate row in validity.csv: {chunk_id}")
            if row["status"] and row["status"] not in STATUSES:
                raise ValueError(f"Unknown status for {chunk_id}: {row['status']}")
            for target in row["superseded_by"].split(";"):
                if target and target not in chunk_ids:
                    raise ValueError(f"Unknown superseded_by id for {chunk_id}: {target}")
            rows[chunk_id] = row
    return rows


def apply_row(fields, row):
    """Overwrite the defaults with the non-empty values of a csv row."""
    if row["effective_date"]:
        fields["effective_date"] = row["effective_date"]
    if row["status"]:
        fields["status"] = row["status"]
    if row["superseded_by"]:
        fields["superseded_by"] = row["superseded_by"].split(";")
    fields["valid_until"] = row["valid_until"]
    fields["validity_notes"] = row["validity_notes"]
    return fields


def check_row(chunk_id, fields, row, all_texts):
    """Return warnings for a row that is consistent enough to use but looks wrong."""
    warnings = []
    # Evidence may come from this chunk, the replacing chunk or another article (e.g. a Yürürlük article).
    if normalize(row["evidence"]) not in all_texts:
        warnings.append(f"{chunk_id}: evidence not found in the corpus")
    is_past = fields["valid_until"] != "" and fields["valid_until"] < AS_OF
    if is_past and fields["status"] != "expired":
        warnings.append(f"{chunk_id}: valid_until is before {AS_OF} but status is {fields['status']}")
    if fields["status"] == "expired" and not is_past:
        warnings.append(f"{chunk_id}: status is expired but valid_until is not before {AS_OF}")
    if fields["status"] in ("superseded", "partially_superseded") and not fields["superseded_by"]:
        warnings.append(f"{chunk_id}: status is {fields['status']} but superseded_by is empty")
    return warnings


def main():
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    chunk_ids = {c["chunk_id"] for c in chunks}
    # One long string of all chunk texts, used only for the evidence check.
    all_texts = "\n".join(normalize(c["text"]) for c in chunks)

    exceptions = load_exceptions(chunk_ids)

    warnings = []
    counts = {}
    with open(OUT_PATH, "w", encoding="utf-8") as out:
        for chunk in chunks:
            fields = default_fields(chunk)
            row = exceptions.get(chunk["chunk_id"])
            if row:
                fields = apply_row(fields, row)
                warnings += check_row(chunk["chunk_id"], fields, row, all_texts)
            counts[fields["status"]] = counts.get(fields["status"], 0) + 1
            out.write(json.dumps({**chunk, **fields}, ensure_ascii=False) + "\n")

    print(f"Wrote {len(chunks)} chunks to {OUT_PATH} ({len(exceptions)} from validity.csv)")
    for status in sorted(counts):
        print(f"  {status}: {counts[status]}")
    for warning in warnings:
        print(f"WARNING {warning}")


if __name__ == "__main__":
    main()
