# Design — new booklet "Vós sois baliza" (S.R. Germano Guilherme), PT → EN

Date: 2026-12-13. Source: `pipeline/data/GG.pdf` (30 A4 pages, user-provided).
First book of the pipeline with **English** as the target language (all
previous books: PT → DE).

## Intent & why

Build a house-style A5 ring-bound booklet from the Germano Guilherme
hymnal: PT lyrics + guitar chords on the recto (right), English
translation on the verso (left), cover + TOC + repeat bars, like the
other books. The book title is "VÓS SOIS BALIZA" (hymn 42) by
S.R. Germano Guilherme, per the cover artwork the user supplied.

## Source facts (proven from the PDF, 2026-12-13)

- 30 A4 pages, **62 printed headers, 52 distinct hymns**: hymns 11–20
  are printed twice (pp. 5–9 and 10–14) with real textual differences
  (compared line-by-line; see "Merge decisions").
- Opening line of p1: "GERMANO GUILHERME" — book-level author, no
  per-hymn authors anywhere → **no author line on hymn pages** (like
  Cruzeiro).
- Keys are written in varied forms: `G maj (a capela)`, `Amaj  (G capo2)`,
  `Gm  (Em capo3)`, `Bm   (=Am capo 2)`, `Cm  (Am capo3)`,
  `FA    (E capo 1)  (D capo 3)  (C capo5)..`, `Gm ou G#m`, `G ou G#`,
  `Dm`, `C`, `Bm`. Chords ride the right side of the line (x ≥ ~177) or
  appear as chord-only rows. Some hymns print **two chord groups**
  (original key + capo key) — see capo rule.
- Hand-drawn repeat bars on every page, outer + inner columns
  (`get_drawings()`, x < ~50) — same pattern as the other books.
- Stray marks exist in the source (`!`, `!!`, `***`) — kept or dropped
  per the merge decisions below.

## Book options (master)

- `pair: ["pt", "en"]` — EN verso/left, PT recto/right (spread as usual)
- `typography: "fixed"` — house style: titles 18 pt constant (wrap,
  never shrink, verse-alignment padding), verses **16 pt** —
  **singers: no page-fit shrink, an overfull hymn flows onto the next
  spread (paired EN|PT until the hymn ends)**; **musicians: a hymn is
  never allowed to flip to a third page — if it won't fit two pages at
  16 pt, the page-fit shrink to 15 pt applies** (user 2026-12-13),
  CAPO/form/notes 10 pt, chords at the verse line's size. Single-line
  width shrink still applies (no-wrap rule)
- `numbering: "source"` — keep the printed numbers 1–52 (user decision)
- `toc: true` — two-page TOC spread, **singers only**; EN column from
  `EN_TITLES`, PT column from the PT titles. 52 entries at 16 pt would
  need 936 pt > 484.2 pt usable → **the entry size is computed to fit
  one page per language** (measured from the fit math: 7 pt for 52
  entries at the current heading block — flagged to the user 2026-12-13;
  the spread stays two pages, user decision "diminish font size")
- `front_image` — `pipeline/data/Vos_Sois_Baliza_Germano_Guilherme.png`
  (736×1055, aspect 0.6976 — slightly *taller* than A5 0.705: a
  full-width placement would crop ≈2.2 mm of a finished design →
  **pre-composite the PNG onto an exact-A5 canvas letterboxed with
  the artwork's own border green**: no crop, no seam; the renderer's
  fill options stay white/blur)
- `front_blanks: 2`, `back_blanks: 1` — same parity math as
  Ausgewählte Hymnen: cover (1) + back of cover (1) + 1 blank (1) = 3
  odd → TOC spread on pp. 4–5 → first hymn EN on p6 (even/left)
- Book title `VÓS SOIS BALIZA`, book author `S.R. Germano Guilherme`
  (book-level only)

## Extractor — `pipeline/scripts/extract_gg.py`

Modeled on `extract_sammelmappe.py`:

1. **Parse**: headers `NN – Title` (left margin x < 60) start a hymn;
   lyric rows vs chord rows by x; chord-only rows bind to the previous
   lyric line; key/capo parsed from the header line (forms listed
   above, incl. `ou` alternatives and multi-capo `FA (E capo 1)…`).
2. **Bars** from the drawing layer (vertical strokes x < ~50): outer
   `bars`, inner `bars_in` (y range inside an outer's range = inner),
   matched to lyric line tops (BAR_TOL), **PT side only** — same as
   every other book. Adjacent same-column ranges → 5 pt gap rule.
3. **Merge table** `MERGE` (explicit curation, like `DE_OFFSET`): hymns
   11–20 take the user-merged canonical text (decisions below). All
   other hymns come from the source as printed. Every merged line
   page-verified against both copies.
4. **EN tables**: `EN_TEXT` (verses, line-for-line) and `EN_TITLES`
   (titles) — **draft → user approval → bake** (the same workflow rule
   as `DE_TEXT`/`DE_TITLES`; the renderer never guesses a line or a
   title). 52 hymns → the EN drafting is the long part, presented to
   the user in reviewable chunks.

### Merge decisions (user-approved 2026-12-13)

- **11**: B — `Deus do Céu nos manda o pão`
- **12**: B's corrected lines (`O Divino Pai eterno`, `Aqueles que
  procurar`) + **B's closing stanza** (`Senhora Mãe Santíssima /
  Senhora de todo poder / Seu bento Filho é uma flor / Para sempre
  resplandecer.`); the `!` on the chord line is kept
- **13**: A's four closing lines kept (`Louvado seja o nosso Pai / …`)
- **14**: B's text (`À nossa Mãe`, `Ela enche seu coração de todo
  primor.`); the apparent trailing `D` chord is hymn 15's key — no
  closing chord on 14 (user correction)
- **15**: **single capo chord group only** (see capo rule); `!!` kept
  before `F / Am`; `Por todos Vossos filhos Ela roga e tem amor.` on
  one line (the source's wrap was caused by the two chord groups)
- **16**: A's `para nossa Mãe receber` + chord `A7 / Dm` (user); the
  `***` dropped
- **17**: B's `Quem segue nesta estrada` + **A's repeated closing
  stanza kept** (`Faz a entrega para o Divino / Para um dia receber.`
  ×2)
- **18**: **B's three closing lines added** (`Filho da Virgem Maria, /
  É quem nos dá a santa luz / E nessa estrada é quem nos guia.`)
- **19, 20**: identical in both copies — as printed

### Key / capo mapping (user 2026-12-13)

- `key` = the **original key exactly as printed in the header**, kept
  on the title line ("keep original key in title if present") —
  including `ou` alternatives verbatim (`Gm ou G#m`, `G ou G#`)
- `capo` = the capo number of the **retained (capo-side) chord group**
  (evidence-derived per hymn, page-verified: 15 → CAPO 2, 16 → CAPO 3,
  18 → CAPO 1, `Bm (=Am capo 2)` → CAPO 2, …)
- no capo in the header and a single chord group → no CAPO line
- the per-hymn (key, capo) table is drafted at extraction and
  presented for user approval — same workflow as the EN titles

### New pipeline rules (record in AGENTS.md / KNOWLEDGE.md / README.md)

1. **Capo chord rule** (user 2026-12-13): a header carrying a key with
   capo and a hymn printing two chord groups → the booklet keeps the
   **capo-side group only**.
2. **No-wrap rule** (user 2026-12-13): avoid wrapping — shrink the line
   size first; wrap only if it cannot fit, and then the chords travel
   with the line they belong to.
3. **16 pt with flow (singers) / 2-page cap (musicians)** (user
   2026-12-13): in fixed books an overfull *singers* hymn flows onto
   the next spread, paired, verses stay 16 pt; an overfull *musicians*
   hymn must not flip to a third page — it shrinks to 15 pt to fit
   two pages. Single-line width shrink (rule 2) is unaffected.
4. **TOC entries shrink to fit, the spread stays two pages** (user
   2026-12-13).

## Renderer — three changes (verified against the code, 2026-12-13)

1. **Paired-spread flow** (standing user rule 2026-12-11, AGENTS open
   todo 2): an overflowing unit must continue EN₁|PT₁, EN₂|PT₂, …
   until the hymn ends — the current renderer flows all-EN-then-all-PT
   (proven: Cruzeiro hymn 36 is one 48-line unit and its committed
   output flows all-EN-then-all-PT). Restructure unit emission into
   page-sized sub-spreads with per-side headers (page 2+ headerless
   flow). Retires the Cruzeiro overflow todo (hymns 36/64/div-5 flow
   paired). All committed books re-rendered and diff-verified.
2. **TOC entry sizing + EN heading**: `add_toc_spread` writes all
   entries at 16 pt in one page per language (52 → 936 pt, overflow);
   compute the entry size to fit one page per language. The headings
   are hard-wired to INHALTSVERZEICHNIS/ÍNDICE → heading map per pair
   (EN page: **CONTENTS**).
3. **Fit policy per booklet**: singers — fixed books keep 16 pt and
   flow (no 16→15 page-fit shrink); musicians — keep the 16→15 shrink
   but *only* as the device that keeps a hymn within two pages
   (no third page). The committed fixed book (Ausgewählte Hymnen) may
   change where a spread had shrunk (documented hymn-10 14.5 pt
   lines) — re-render, verify from the PDFs, present the diff to the
   user.

The renderer is side-agnostic for the pair slots (`u["de"]`/`u["pt"]`
are the generic slots; the master carries `pair: ["pt","en"]`), so no
other renderer work is expected.

## Deliverables

- `pipeline/data/vos-sois-baliza.master.json`
- `pipeline/out/vos-sois-baliza_{singers,musicians}.{docx,pages,pdf}`
  - singers: cover + TOC + 52 hymn spreads; overflow hymns flow as
    paired spreads (hymn 5 certainly — 8 stanzas, 28 lines; 15/17
    expected — estimate, unmeasured); total expected ≈110 pp, measured
  - if the two booklets' overflow counts make one total odd, a
    per-booklet back-blank may be needed (raised only if it bites)
  - musicians: PT only, with chords, no TOC
- Docs: AGENTS.md book entry + new rules + todos; KNOWLEDGE.md (EN
  tables, capo rule, no-wrap rule, GG source facts); README.md spec
  notes (EN heading, capo chord rule)

## Open items (explicitly out of scope for this build)

- **End-of-hymn star/sun/moon sign** (user todo, later session): hymns
  end with a centered star/sun/moon mark as an end signal — the source
  has stray `***`/`!` marks hinting at it. Design together later.
- Human proof-reading of all 52 EN translations + PT lines against the
  source (checklist entry in AGENTS.md, like the other books).
- Physical test print.

## Approaches (one sensible path)

- **Chosen**: new `extract_gg.py` on the proven Sammelmappe pattern
  (same parse → curation tables → master → shared renderer → Pages
  convert → verify-from-PDF workflow).
- Rejected: extending `extract_sammelmappe.py` to handle GG — the
  double-printed 11–20 merge, the `ou` keys, and the EN target make it
  a different source; a separate script keeps each extractor
  source-verified and honest.
- Rejected: treating the two 11–20 blocks as 10 extra hymns — the user
  chose merged canonical versions.
