# AGENTS.md — agent notes for this repo

This repo is a library of Brazilian-Portuguese UMB hymnals (`.pages`
booklets + source PDFs) plus a production pipeline that ingests hymnals
and generates A5 ring-bound booklets.

## Pipeline — where things live

- `pipeline/README.md` — the format spec, milestones, and findings
  (read §10 for the Santo Cruzeiro ingestion findings).
- `pipeline/KNOWLEDGE.md` — **the how**: all accumulated mechanics —
  `.pages` format, A5 geometry/typography numbers, DOCX→Pages quirks,
  the PDF-extraction model, fit arithmetic, and the verification
  workflow. Read this first before touching the renderer or adding a
  new book.
- `pipeline/data/*.master.json` — one master JSON per book (source of
  truth). Source PDFs: `pipeline/data/sources/`.
- `pipeline/out/` — rendered booklets (`.docx` editable source, `.pages`
  deliverable, `.pdf` reference) for every book: fluente-luz-universal,
  test-caminho, santo-cruzeiro.
- `pipeline/scripts/` — `extract_cruzeiro.py` (Cruzeiro source → master),
  `render_booklets.py` (master → DOCX), `pages_convert.py` (DOCX →
  `.pages`/PDF via Pages 15.4 AppleScript), `verify_output.py`.

Workflows: extract → `pipeline/data/<book>.master.json` → render →
`pipeline/out/<book>_{singers,musicians}.{docx,pages,pdf}`. Conda env has
`fitz`, `python-docx`; convert via `python3 pipeline/scripts/
pages_convert.py <docx...>` from the repo root.

## Santo Cruzeiro ingestion (2026-12-10) — status & findings

Full-book ingestion of the 165-page A4 *Hinário Santo Cruzeiro* score
(Mestre Irineu Serra) is **done and committed** (extractor `4503df0` +
`068d662`, master `27e3faf`, renderer `6632d36`, docs `bb7bce8`).

Key facts (detail in `pipeline/README.md` §10):
- 134 entries: 2 intro samples (duplicates of hymns 29/30, kept as
  printed), 112 main (gaps at 7/14/25 — 25 reprinted as OFERECIMENTO in
  *hinos novos*), 15 *hinos novos* (incl. MARCHINHA, an instrumental
  title-only entry), 5 *Diversões do Mestre*.
- Source is a PT+DE+chords score: DE has **no titles** (booklets reuse the
  PT label on the DE page except MARCHINHA), no per-hymn author/key/capo
  (book-level author only, German chord names `Cis-m`, `Hm`, …).
- Curation lives in explicit tables in `extract_cruzeiro.py`
  (`DE_WRAP_MERGE`, `DE_NO_MERGE`, `DE_OFFSET`, `DE_GAP_AFTER`,
  `DE_VIVAS_TAIL`, `DE_REPRINT_MOVE`), each entry page-verified against
  the source.
- Hymns 36 (48 lines), 64 (43), and Diversões 5 (52) physically cannot
  fit one A5 page at the 9 pt minimum → they flow onto a headerless
  continuation page (DE then PT, as printed).
- Nested repeat bars cannot be rendered (one bar per line); the extractor
  reports the affected hymns.
- Regression status: fluente-luz singers 68/68 pages identical, musicians
  differs only on p50 (harmless reflow from the header-height fix).

## ⚠️ Proof-reading todo (open — not yet done)

The Santo Cruzeiro booklets in `pipeline/out/` are **mechanically
verified (page census, spread alignment, bar positions) but NOT
human-proofread**. Before any print run, review:

- [ ] **All 134 hymns, both booklets** — line-by-line against the source
      PDF (`pipeline/data/sources/Hymnarium_Mestre
      Irineu_Cruzeiro_Deutsch_PT.pdf`): lyrics, chords, repeat bars,
      labels. German lines kept verbatim incl. source hyphen breaks
      (`Ich bit-te`, `We - lt`) — confirm that is wanted.
- [ ] **Judgment calls** (§10): PT title on DE pages; `(Nx)`/`(de pé)`
      riding the label only on the PT (singers) page; hymns 3/6/76/1/
      OFERECIMENTO source asymmetries kept as printed; absent numbers
      7/14/25 left as gaps; hymn 16 source typo "Feuewerk" kept.
- [ ] **Overflow hymns** 36, 64, div 5: confirm "flow onto continuation
      page, no header on page two" is acceptable vs. a manual fold-out
      (as done in M1 for Fluente Luz hymn 51).
- [ ] **Section pages** (HINOS NOVOS / DIVERSÕES DO MESTRE): confirm the
      24 pt → ≥16 pt shrink of the too-long line is fine.
- [ ] **MARCHINHA**: title-only spread (no lyrics) in both booklets.
- [ ] **Section pages + front title** vertical centering (blank-line
      based, because Pages drops `space_before` at page tops).
- [ ] Physical **test print** of a few spreads (chords alignment on the
      line, repeat bars, binding margins) — same as the M2 test print
      that is still awaiting feedback.

## Conventions

- Commit as you go, grouped per stage (extractor → master → renderer →
  docs), like M1 (`dfcbe3d`).
- The pre-existing untracked files at the repo root (`Este_presenca.pages`,
  `Mestre_Irineu/…`, `Pd_Ze_Ricardo/…`, `Wunder_Berliner_Liederbuch/…`,
  `pipeline/data/sources/`, `tmp/`) are user material — leave them alone.
- `tmp/` is scratch space for renders and dumps.
- Booklet rules (chords bold right-aligned, CAPO 12 pt, author above form
  in the right column for new books, DE on verso / PT on recto,
  intentional blank pages) are specified in `pipeline/README.md` §2–§4 —
  do not "optimize" them away.
