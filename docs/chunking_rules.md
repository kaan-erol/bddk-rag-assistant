# Chunking rules

These rules were decided before writing `src/chunker.py`. Each rule lists the reason, so the choices can be explained later.

## Corpus facts that shaped the rules

Measured on the 25 documents in `data/sources.md`, using pymupdf text:

| Document | Articles | Median words | Longest | Over 300 words |
|---|---|---|---|---|
| Bankaların Kredi İşlemlerine İlişkin Yönetmelik | 20 | 110 | 556 (MADDE 9) | 3 |
| Banka Kartları ve Kredi Kartları Hakkında Yönetmelik | 36 + 2 transitional | 201 | 1111 (MADDE 30) | 10 |
| 5464 sayılı Banka Kartları ve Kredi Kartları Kanunu | 50 + 5 transitional | 89 | 530 (GEÇİCİ MADDE 5) | 3 |
| 22 BDDK Board Decisions (whole decision) | – | ~240 | 551 (11367) | 4 |

- The embedding model (`multilingual-e5-base`) reads at most 512 tokens. A Turkish word is roughly 1.5–2 tokens, so the limit is about 250–330 words. Text beyond it is not embedded.
- Regulations and the law are structured as `MADDE X`. Board Decisions are not; they use `1-`, `1)`, `A-`, `A)`, `a)`, `i)`, `-` and bullets.

## Splitting

1. **Laws and regulations: one chunk per `MADDE`.**
   If an article is longer than the split threshold, it is split at paragraph boundaries `(1)`, `(2)`, ... Every part keeps the same article number (e.g. MADDE 30, part 2 of 4).
   *Why:* citations stay at article level, which is the core idea of the project, and long articles are not cut off in the embedding.
2. **Board Decisions: one chunk per decision.**
   If a decision is longer than the split threshold, it is split at its top-level items (`1-`, `A-`, `1)`).
   *Why:* most decisions are short (90–260 words) and make sense only as a whole; the same split logic as rule 1 keeps the code consistent.
3. **Split threshold: 250 words.** It is a single constant in the code.
   *Why:* with the header from rule 4 (~15 words), a chunk stays safely under 512 tokens.

## Chunk text

4. **A header is added to the start of every chunk:** document title – article number – article heading.
   Example: `Banka Kartları ve Kredi Kartları Hakkında Yönetmelik – MADDE 22 – Asgari ödeme`
   *Why:* a split part or a short paragraph does not say which document it comes from. The header gives this context to both BM25 and the embedding. The same values are also stored as metadata.
5. **Removed from the text:**
   - **Board Decision boilerplate:** the opening sentence (`Kurulun ... yazı ve eklerinin incelenmesi sonucunda;`, which includes internal correspondence numbers) and the closing item (`Bu Kararın Kuruluş Birliklerine duyurulmasına ... yayımlanmasına`, `karar verilmiştir`). The closing item may be numbered (`3-`, `C-`).
     The legal basis (`... Yönetmeliğin 22 nci maddesinin yedinci fıkrası uyarınca`) is **not** boilerplate and stays in the text: it links the decision to a regulation article.
     *Why:* the boilerplate carries no information, makes decisions look alike to retrieval, and adds noise numbers. Decision number and date go to metadata.
   - **Footnotes in the law:** the footnote text at the bottom of the page and the footnote markers attached to words (e.g. `sağlamaktır.1`). The footnote text is kept in the metadata of the article it belongs to.
     *Why:* footnotes break the article text in the middle, and markers create fake numbers and fake words.
   - **Annexes and form pages:** application forms at the end of the card regulation, and the `Ekleri için tıklayınız` page of the credit regulation.
     *Why:* they contain no rules.
6. **Kept in the text:**
   - **Amendment tags** such as `(Değişik:RG-25/9/2020-31255)`.
     *Why:* the generation model can see that a provision was amended. The validity step may also copy them into metadata, without removing them from the text.
   - **Empty repealed paragraphs** such as `(2) (Mülga:RG-25/9/2020-31255)`.
     *Why:* they show that the paragraph was repealed, and paragraph numbers stay continuous.

## Special cases

7. **Transitional articles (`GEÇİCİ MADDE`)** become chunks like normal articles and are marked in metadata (e.g. `article_no = "GEÇİCİ 2"`).
   *Why:* some are expired, some are not; whether they are in force is decided in the validity step. They are also useful as old-provision traps for validity (type D) questions.
8. **Section headings** (e.g. `DÖRDÜNCÜ BÖLÜM` + title) are removed from the text and stored as `section` metadata on each article.
   *Why:* in the PDF text they are stuck to the end of the previous article.

## Technical notes (not decisions)

- An article heading (e.g. `Amaç ve kapsam`) appears on the line **above** `MADDE X`, so it belongs to the next article.
- Article numbers can have a letter suffix: `MADDE 26/A`.

## Out of scope for the chunker

The chunker only produces structural metadata (file, document type, article number, part, section, heading, decision number and date). In-force/repealed status and which provision overrides which are decided in the separate metadata/validity step.
