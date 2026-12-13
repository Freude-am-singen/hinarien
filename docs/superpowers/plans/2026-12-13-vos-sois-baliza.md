# Vós sois baliza booklet (PT → EN) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the "Vós sois baliza" (S.R. Germano Guilherme) A5 booklet from `pipeline/data/GG.pdf`: 52 PT hymns with chords, EN translation, cover + TOC + repeat bars — and land the three approved renderer changes (paired-spread flow, per-booklet fit policy, TOC sizing/heading) in the shared pipeline.

**Architecture:** New extractor `extract_gg.py` on the `extract_sammelmappe.py` pattern (span-level parse, drawing-layer bars, explicit curation tables) → `pipeline/data/vos-sois-baliza.master.json` → shared `render_booklets.py` (modified: paired-spread flow, fit policy, TOC sizing, EN heading) → `pages_convert.py` → verify from the rendered PDFs.

**Tech Stack:** Python 3, PyMuPDF (`fitz`), python-docx, PIL, Pages 15.4 AppleScript. Run everything from the repo root.

**Spec:** `docs/superpowers/specs/2026-12-13-vos-sois-baliza-design.md`

**Status (2026-12-13): ALL TASKS DONE.** Both approval gates passed
with corrections, corrections baked, booklets rendered + converted +
fully verified (Task 6 Step 2 suite green on the rendered PDFs,
regressions 8/8 0-diff). Approval outcomes (supersede the draft
tables above):
- KEY_CAPO: 23 capos baked (2=2, 3=3, 5=3, 15=2, 16=3, 18=1,
  26–29=2, 30=3, 33=2, 36=2, 37=2, 38=3, 39=3, 40=4, 41=3, 42=3,
  43=4, 44=3, 46=2, 49=3, 50=2; 52=None — main Em group kept).
  User corrections: 15 → `D (or C Capo 2)` (capo 2), 18 →
  `FA (E capo 1)` (capo 1), 41–42 → `(Em capo 3 ou 4)` (capo 3).
- Anomalies (C): 1 `C  (only)` kept as printed (user); 2 hymn 39
  fixed to `O Divino Pai mandou` via `PT_FIX` (user); 3 hymn 16's
  `***` line REMOVED (user: 20 → 19 lines, EN trailing blank
  dropped); 4 end mark = the source's Wingdings U+F059 glyph,
  **print CENTERED as end mark on ALL 52 hymns** incl. the 9 that
  lack it in the source (user).
- EN: `Mestre` stays `Mestre` in EN (NOT "Master" — user reverted
  the convention; 22 draft lines fixed, incl. titles "Our Mestre" /
  "The Mestre"); everything else as drafted.
- End-mark mechanism: book option `end_mark: {image, size_pt: 14}` —
  asset `pipeline/data/vos-sois-baliza_end_mark.png` (118×134 RGB,
  cropped from the 14.04 pt instance on source p4 by
  `extract_end_mark`); one centered anchored DrawingML image on its
  own 18 pt verse line; consumes one fit-budget line (`em_extra`).
- Overflow chunk-window bug found in verification (hymns 17/25:
  phantom title-only blank + end-mark slots left a gap between
  chunk windows → lost lines + mark-only continuation page): fixed
  with `_chunk_window()` in `render_booklets.py`; re-render 8/8
  regression SAME.
- Final census (measured): singers 116 pp (3 front + 2 TOC + 104
  hymn + 3 overflow spreads + 1 back blank), musicians 59 pp
  (1 cover + 2 blanks + 55 hymn pages — two-page hymns 5/17/25 —
  + 1 back blank). All 156 marks
  (104 + 52) page-centered (x-center 210.26 vs 210.0), max 0.00 pt
  vertical centering deviation; EN/PT verse y-lists identical on
  every spread; 0 missing lines; 24 CAPO lines match the master;
  TOC 7 pt, 52 entries/page; cover 0.000 % pixel diff.
- Conversion: `pages_convert.py`'s 300 s cap is too short for this
  book — convert with Pages warm + direct osascript `with timeout
  of 600 seconds` (both books exported fine warm).
Corrections found while implementing (supersede the text below where
they conflict):
- Hymn 17 needs NO `MERGE_ADD` — both prints already carry the
  repeated closing stanza; the A/B diff is only "Quem seguir"→
  "Quem segue" (line 7) + a period (line 18).
- Hymn 18's A/B prints are line-for-line IDENTICAL (the planned
  "B's 3 closing lines" never existed) — the merge is a no-op.
- 5 more hymns print two chord groups, as a MAIN group + a
  PARENTHESIZED alternative: 26/27 `(Bm /D)`-side, 30 `(Cm)`, 39
  `(Gm / D7 / Gm)`, 52 `(capo 2 : Dm / A4 / Dm …)` — implemented as
  `CHORDS_KEEP_LEFT` (keep the main group). Hymn 52 is the odd one:
  its main group is the ORIGINAL key (Em) and the capo-2 alternative
  is the parenthesized one → my draft keeps Em / capo None; this is
  a NEW judgment call the user must confirm.
- End mark: 49 Wingdings U+F059 glyphs for 43 hymn numbers, MISSING
  on hymns 1–8 and 10 (refines the star/sun/moon todo).
- Key can ride inline in the title span (27/33/38/41/42/45/46/48/51)
  and hymn 32's title continuation sits at x=151 (lowercase test).
- **Cover-section top-margin quirk (found 2026-12-13, POC-verified in
  `tmp/pocA..D`)**: in books with a `front_image` cover (zero-margin
  cover section), Pages renders every `pageBreakBefore` page from the
  TOP OF THE PAGE (y=0), not the top margin — that is why the fixed
  book's house title y is 30.26 (27 pt spacer + top-of-page start),
  while the no-cover legacy books' first lines sit at y≈53.5/57.3.
  Consequence for the flow work: continuation pages (singers paired
  flow + musicians two-page cap) must carry the hymn-page **27 pt top
  spacer** or their first line lands at y≈-0.08 (clipped, 30 pt
  higher than every other first line). Fix applied to
  `render_booklets.py`: continuation pages get `{"text":"",
  "size":27}` and the second-page capacities (`cap_next`, `cn16`,
  `cn15`) subtract the spacer's 30.375 pt. Continuation first lines
  then land at y≈30.26, aligned with the house title y.

## Approval package (queued for the user, 2026-12-13)

### A. KEY_CAPO (draft — approve before the master is written)

`key` = original key verbatim; `capo` = the retained group's capo
(hint `KEY capo N` in the header, matched against the first two
retained chord lines). Draft:

| n | key | capo | | n | key | capo |
|---|-----|------|-|---|-----|------|
| 1 | G maj (a capela) | — | | 27 | Bm (=Am capo 2) | 2 |
| 2 | Amaj (G capo2) | 2 | | 28 | Bm (=Am capo 2) | 2 |
| 3 | Gm ( Em capo3) | 3 | | 29 | Bm (=Am capo 2) | 2 |
| 4 | C Maj | — | | 30 | Cm (=Am capo 3) | 3 |
| 5 | Gm (Em capo3) | 3 | | 31–32 | C | — |
| 6–14 | Am/Am/Am/Am/G/CMaj/D/D/G/C/C/C | — | | 33 | Bm (=Am capo 2) | 2 |
| 15 | D | 2 | | 34 | Dm | — |
| 16 | Cm (Am capo3) | 3 | | 35 | Am | — |
| 17–25 | C (18: FA (E capo 1)(D capo 3)(C capo5)..) | 18→1 | | 36 | Bm (Am capo2) | 2 |
| 26 | Bm (=Am capo 2) | 2 | | 37 | F#m (Em capo2) | 2 |
| 38 | Gm (Em capo 3) | 3 | | 39 | Gm (Em capo 3) | 3 |
| 40 | B (= G capo 4) | 4 | | 41–42 | Gm ou G#m (Em capo 3 ou 4) | 3 |
| 43 | Em capo 4 (=Am bemol) | 4 | | 44 | Cm (Am capo 3) | 3 |
| 45 | Am | — | | 46 | Bm (Am capo 2) | 2 |
| 47 | G ou G# | — | | 49 | A# ( G capo 3) | 3 |
| 48 | C | — | | 50 | Bm (Am capo 2) | 2 |
| 51 | Dm | — | | 52 | Em | — (see C3) |

Judgment calls: **52** — main group is the ORIGINAL key (Em) and the
`(capo 2 : …)` alternative is parenthesized and dropped → capo None;
**41/42** — hint "capo 3 ou 4", retained chords are Em-shape → capo 3.

### B. EN text (draft in `tmp/en_draft.py`, 52/52 line-verified)

Conventions to approve (all applied; any change is a find-replace):
- `Mestre` → **Master** (the DE book used "Meister" — translated)
- `sempre Virgem Maria` → **Ever-Virgin Mary**
- `Divino Pai Eterno` → Divine Eternal Father;
  `Jesus Cristo Redentor` → Jesus Christ the Redeemer
- `Vós/Vosso` → You/Your (reverent capitals); `Cruzeiro` → the Cross;
  `hinário` → hymn; `baliza` → beacon (hymn 42 title:
  **You Are the Beacon**); `Soloína` → Soloina;
  `Cires Beija Mar` → Countess Cires Beija-Mar;
  `Senhora da Conceição` → Our Lady of Conception
- Duplicate PT titles keep their duplicates in EN (6/12, 9/14, 34/41,
  47/49)
- Every verse line fits 16 pt (longest 313.0 pt < 327.5); no EN
  title wraps at 18 pt

### C. Source anomalies to confirm (kept as printed unless said)

1. Hymn 8 line 3 chord annotation **`C  (only)`** — printed in the
   source; the musicians booklet will carry it. Keep or drop?
2. Hymn 39 line 1 PT typo **`O Dvino Pai mandou`** — kept as printed
   (Cruzeiro precedent: typos kept). Fix to "Divino"?
3. Hymn 16's trailing **`***`** end-mark line → renders as a final
   blank line (the pending star/sun/moon design todo).
4. End mark (Wingdings U+F059): after 43 of 52 hymns, MISSING on
   1–8 and 10 — the design decision is deferred (user).

## Global Constraints

- **Evidence discipline** (AGENTS.md, user rule 2026-12-11): source facts from the layer that carries them (`get_text("dict")` span level; bars from `get_drawings()`); output facts only from rendered-PDF census / per-line y lists / pixel scans. Estimates labeled as estimates.
- **Commit as you go**, grouped per stage (renderer → extractor → master → docs).
- **The `de` master slot is the out-language slot**: for this book the out language is English but the master keeps the field names `title_de`/`label_de`/`u["de"]` (the renderer's pair slots are generic). Renaming to language-neutral fields is follow-up todo 3 (configurable languages) — do NOT rename in this build.
- **Bars**: PT side only (`bars`/`bars_in`, never on the EN slot); outer column = paragraph left border (2 pt stroke centered at x 47 → visual 46.0–48.0), inner = 2 pt anchored image at 50.0–52.0; adjacent same-column ranges → 5 pt gap (`BAR_GAP`, `_gapped_ends`). Mechanics: `KNOWLEDGE.md` §3.
- **Titles**: 18 pt constant, wrap never shrink, shorter side padded with empty title lines so verses align (fixed books).
- **Verses**: 16 pt. Singers fixed books: NO page-fit shrink — an overfull hymn flows onto the next spread (paired). Musicians: a hymn must never flip to a third page — shrink to 15 pt only to fit two pages. Legacy books keep their current shrink behavior (this build changes nothing for legacy fit, only the singers flow ORDER).
- **Key/capo**: `key` = original key as printed in the header (kept verbatim, incl. `ou` alternatives); `capo` = the capo number of the retained capo-side chord group; the booklet keeps only the capo-side chord group when the source prints two (user rule 2026-12-13).
- **Translated text (EN verses AND titles)**: draft → user approval → bake into `EN_TEXT`/`EN_TITLES` tables. The renderer never guesses a line or a title.
- **Blank pages kept**; page balance: front matter must be odd so the first EN page is even (verso/left).
- **No author line** on hymn pages (source has no per-hymn authors; GERMANO GUILHERME is book-level).
- Numbers: keep source numbering 1–52 (`numbering` default "source"; the 62 printed headers collapse to the 52 merged hymns).
- TOC: two-page spread, singers only, heading `CONTENTS` (EN) / `ÍNDICE` (PT), entry size computed to fit one page per language.
- `FIT_SAFETY = 2.0` pt, `PITCH = 1.125`, `AVAIL_H = 484.2`, `AVAIL_W = 327.5` (render_booklets.py constants — use them, don't re-derive).

## Review Focus

1. **A 52-line TOC at ~7 pt** — the computed entry size must actually fit one page (measured, not assumed); verify the last entry's bottom y < 537 and no page-overflow in the PDF.
2. **Hymn 5 flow (28 lines)** — singers: paired spreads EN₁|PT₁, EN₂|PT₂ with continuation pages headerless; musicians: exactly two pages (no third). Verify both from the PDFs.
3. **Hymn 15's two chord groups** — only the capo-side (C-based) group may reach the master; the original D-based group is dropped. Verify the master chord strings.
4. **Merged canon hymns 11–20** — every merged line must be page-verified against the source copy it came from; a wrong copy selection changes the printed lyrics. Verify with the master-vs-source dump check in Task 4.
5. **Key forms with alternatives** (`FA (E capo 1) (D capo 3) (C capo5)..`, `Gm ou G#m`) — the parser must not choke or mis-split; the printed key survives on the title, the kept capo prints on the CAPO line.
6. **Committed-book regressions** — fluent/cruzeiro/ausgew must re-render with zero diff except the intended flow-order change on the four overflowing singer hymns (fluent 51; cruzeiro 36, 64, div-5).

---

### Task 1: Cover pre-composite (exact-A5 letterbox)

**Files:**
- Create: `pipeline/scripts/make_gg_cover.py`
- Create: `pipeline/data/vos-sois-baliza_cover.png` (the pre-composited cover)

**Interfaces:**
- Consumes: `pipeline/data/Vos_Sois_Baliza_Germano_Guilherme.png` (736×1055 RGBA, 0.6976 aspect)
- Produces: `pipeline/data/vos-sois-baliza_cover.png` at exactly `COVER_PX = (1480, 2100)` (render_booklets.py:270, 254 dpi A5), full artwork visible, letterbox fill = the artwork's own border green (sampled from a corner pixel of the source PNG). The master's `front_image` will point at this file; `build_cover_image` then only trims white borders and applies fill — with an exact-A5 input it must be a pass-through, so the task also verifies that.

- [x] **Step 1: Write `make_gg_cover.py`**

Script: load the source PNG; canvas = (1480, 2100) filled with the sampled border green; scale the artwork to width 1480 → height = 1480×1055/736 = 2122 px; since 2122 > 2100, instead scale to height 2100 → width = 2100×736/1055 = 1462 px (letterbox 9 px left/right); paste centered. Save.

- [x] **Step 2: Run it and verify the composite**

Run: `python3 pipeline/scripts/make_gg_cover.py`
Expected: writes `pipeline/data/vos-sois-baliza_cover.png` (1480×2100). Verify with PIL: size exact; the artwork's white border frame is fully inside (scan: no non-green pixels lost — the source's outermost white frame row/column maps inside the canvas with ≥9 px horizontal margin).

- [x] **Step 3: Verify `build_cover_image` is a pass-through for this input**

Run: import `render_booklets` in a throwaway `python3 -c`, call `build_cover_image("pipeline/data/vos-sois-baliza_cover.png", "/tmp/gg_front.png", fill="white")` (or the function's actual signature — read `render_booklets.py:290` first), and compare: output must not crop the artwork (the composite's top/bottom green rows survive; check by pixel: output top row and bottom row are the green, artwork frame intact). If `build_cover_image` crops/stretch, adjust the composite (e.g. bake the white fill into the composite) so the final cover PNG is exactly what will be printed.
Expected: a cover PNG where the full artwork is visible, no seam.

- [x] **Step 4: Commit**

```bash
git add pipeline/scripts/make_gg_cover.py pipeline/data/vos-sois-baliza_cover.png
git commit -m "cover: pre-composite Vós sois baliza artwork to exact A5 (no crop)"
```

### Task 2: Renderer — paired-spread flow for overflowing singers units

**Files:**
- Modify: `pipeline/scripts/render_booklets.py` — `render_singers` (556–733)

**Interfaces:**
- Consumes: master schema unchanged; `u["de"]`/`u["pt"]` line lists, `u.get("bars")`/`u.get("bars_in")` = `{x, start, end}` ranges over unit line indices; `spec_lines`, `FIT_SAFETY`, `AVAIL_H`, `PITCH`; `add_page(doc, specs, first, bars, bars_in, bar_offset)`.
- Produces: `render_singers(master, path)` — same signature, same behavior for non-overflowing hymns (byte-identical DOCX), and for an overflowing unit: sub-spreads emitted **paired** (side `"de"` chunk i, then side `"pt"` chunk i) until both sides are exhausted; only sub-spread 0 carries the header (`hdr_specs`); continuation pages are headerless flow.

Algorithm (the one decision the signature doesn't make):

```
base  = 16 (fixed books — no page-fit shrink, user 2026-12-13)
      = fit_page_size(...) (legacy — unchanged from today)
hdr   = sum(spec_lines(s) for s in hdr_specs(side)) + off   (per side)
cap_first = floor((AVAIL_H - FIT_SAFETY - hdr) / (base * PITCH))
cap_next  = floor((AVAIL_H - FIT_SAFETY) / (base * PITCH))
for each side: split its lines into chunks [c0, c1, ...] using
              cap_first, cap_next, cap_next, ...
  (title_only empty line counts toward the side's first chunk)
n_spreads = max(len(chunks_de), len(chunks_pt))
for i in 0..n_spreads-1:
    for side in ("de", "pt"):
        chunk = chunks[side][i] if i < len(chunks[side]) else:
            # the other side is longer: emit a blank page to keep
            # the pairing (blank pages are kept, user rule)
        specs = (header specs if i == 0 else []) + verse_specs(chunk)
        bars  = this chunk's share of u["bars"]/["bars_in"]:
                range r -> clamp to [a, b) -> {start: r.start - a,
                end: min(r.end, b) - a}; drop empty;
                bars_in only on the pt side, as today
        first = add_page(doc, specs, first, bars, bars_in,
                         bar_offset=len(specs) - len(chunk_lines))
```

- [x] **Step 1: Implement the chunk-split + paired emission in `render_singers`**, keeping the existing single-page path byte-identical when both sides fit one page (n_spreads == 1 must produce exactly today's specs — guard: when `n_spreads == 1` keep calling `add_page` with the current specs construction).

- [x] **Step 2: Re-render + convert ALL committed books**

Run:
```
python3 pipeline/scripts/render_booklets.py pipeline/data/fluente-luz-universal.master.json pipeline/out/
python3 pipeline/scripts/render_booklets.py pipeline/data/santo-cruzeiro.master.json pipeline/out/
python3 pipeline/scripts/render_booklets.py pipeline/data/ausgewaelte-hymnen.master.json pipeline/out/
python3 pipeline/scripts/pages_convert.py pipeline/out/{fluente-luz-universal,santo-cruzeiro,ausgewaelte-hymnen}_{singers,musicians}.docx
```

- [x] **Step 3: Verify from the rendered PDFs**

Census must be unchanged: fluent 68/64, cruzeiro 278/138, ausgew 26/14.
Intended diffs (singers books only — musicians unchanged this task):
- fluent singers: hymn 51's continuation pages now read EN-left/PT-right per spread (was all-DE-then-all-PT);
- cruzeiro singers: hymns 36, 64, div-5 same — verify e.g. hymn 36: page k and k+1 carry DE-left/PT-right text of the SAME hymn (spot-check line text at the same y on both pages), continuation pages have no title line (first line y = page-top area, no 18 pt bold title).
Everything else: 0 diff (size signatures + first-line census per `KNOWLEDGE.md` §8).
Expected: the four hymns' page ORDER changes, page COUNTS do not; all other pages byte-comparable.

- [x] **Step 4: Commit**

```bash
git add pipeline/scripts/render_booklets.py pipeline/out/   # out/ is git-ignored — commit renderer only
git commit -m "renderer: paired-spread flow for overflowing singers hymns

User rule 2026-12-11 (AGENTS todo 2, approved for implementation
2026-12-13): an overflowing hymn continues out-language left / PT
right until the hymn ends (EN1|PT1, EN2|PT2), not all-DE-then-all-PT.
Fixed singers books keep 16 pt (no page-fit shrink) and flow; legacy
books keep their shrink, only the flow order changes.
Verified: census unchanged (68/64, 278/138, 26/14); fluent hymn 51
and cruzeiro 36/64/div-5 now paired; all other pages 0-diff."
```

### Task 3: Renderer — musicians two-page cap, TOC sizing + EN heading

**Files:**
- Modify: `pipeline/scripts/render_booklets.py` — `render_musicians` (734–885) fit block; `add_toc_spread` (242–271); constants near line 270

**Interfaces:**
- Produces:
  - Musicians (fixed books): a hymn renders on 1 page at 16 pt when it fits; else 2 pages at 16 pt (second page headerless, bars remapped as in Task 2); else shrunk to 15 pt to fit 2 pages. Legacy musicians: unchanged (shrink-to-one-page, `MIN_PAGE = 9`).
  - `add_toc_spread`: entry size = largest of `[16, 15, ..., 7]` (pt) such that `27*PITCH + 18*PITCH + 16*PITCH + n*entry*PITCH <= AVAIL_H - FIT_SAFETY` (n = entry count); heading for the out-language page from `TOC_HEADINGS = {"de": "INHALTSVERZEICHNIS", "en": "CONTENTS"}` keyed by the pair slot's language (`master["book"]["pair"][0]` is "pt", `[1]` the out language).

- [x] **Step 1: Implement the musicians fit policy** (read `render_musicians` 840–860 first; the `base = fit_page_size(...)` call is the single change point: replace with the 1-page/2-page/15-pt ladder; 2-page emission reuses Task 2's chunk helpers — extract the chunk logic from `render_singers` into a shared helper `_chunk_split(n_lines, cap_first, cap_next)` both call).

- [x] **Step 2: Implement TOC sizing + heading map** in `add_toc_spread`.

- [x] **Step 3: Re-render + convert the two fixed books + verify**

Expected:
- ausgewaelte-hymnen musicians: still 14 pp, all hymns 1 page (none needs 2 at 16 pt — verify, this is a check not an assumption); hymn-10's two 14.5 pt lines unchanged (that's a width shrink, untouched).
- ausgewaelte-hymnen singers: still 26 pp; TOC entries still 16 pt (n = 10 fits); headings still INHALTSVERZEICHNIS/ÍNDICE.
- Legacy books: 0 diff (musicians unchanged, singers already verified in Task 2).

- [x] **Step 4: Commit**

```bash
git add pipeline/scripts/render_booklets.py
git commit -m "renderer: musicians two-page cap (15 pt only to fit), TOC entry sizing + EN heading

User rule 2026-12-13: a musicians hymn never flips to a third page —
16 pt for 1 or 2 pages, 15 pt only when 2 pages at 16 pt won't fit.
TOC entries shrink to fit one page per language (10 entries stay 16
pt; 52 entries measure ~7 pt); out-language heading per pair
(CONTENTS for EN). Verified: fixed books 0-diff vs Task 2 output;
legacy untouched."
```

### Task 4: Extractor — `extract_gg.py` (parse, merge, bars, key/capo)

**Files:**
- Create: `pipeline/scripts/extract_gg.py` (modeled on `extract_sammelmappe.py` — read its full header + `page_rows`/bar code first and reuse what fits)
- Create: `pipeline/data/vos-sois-baliza.master.json` (task deliverable)

**Interfaces:**
- Produces: master per the existing schema with `book` options:
  `id: "vos-sois-baliza"`, `title: "VÓS SOIS BALIZA"`, `pair: ["pt", "en"]`, `author_right: True`, `typography: "fixed"`, `toc: True`, `front_image: "vos-sois-baliza_cover.png"` (Task 1), `front_blanks: 2`, `back_blanks: 1` (re-verify parity after the page count is known — see Step 6), book author line only on the TOC? No — no per-hymn author anywhere.
  Hymns: `number` 1–52 (source numbering, `label_singers` = `"N TITLE"` as printed), `title_pt`, `key` (verbatim), `capo` (int or null), `singers: {units: [{de: [], pt: [...]}]}` with `de` = placeholder EN lines (Task 5 fills them), `musicians: {units: [{lines: [{text, chord}]}]}`, `bars`/`bars_in` PT side.
- Curation tables (all in the extractor, every entry page-verified):
  - `MERGE_COPY = {"11": "B", "12": "B", "13": "A", "14": "B", "15": "B", "16": "A", "17": "B", "18": "B", "19": "A", "20": "A"}` (A = first block pp. 5–9, B = second block pp. 10–14)
  - `MERGE_ADD = {"17": ["Faz a entrega para o Divino", "Para um dia receber.", "Faz a entrega para o Divino", "Para um dia receber."]}` (A's closing stanza, appended)
  - `MERGE_STRIP = {"16": ["***"]}` (A's stray; B's trailing lone `C` chord line also dropped — user: drop the asterisks, no closing chord on 16; 14's apparent trailing `D` is hymn 15's key — parser must not bind it to 14)
  - `MERGE_CHORDS = {"15": {…the '!!' line: chord "F / Am" with "!!" kept in the lyric text, A's value over B's "F / Bm"}}` — locked when the canonical text is finalized
  - `CHORDS_CAPO_ONLY = {"15": True}` — hymns whose header carries a capo and print two chord groups: keep only the capo-side group (rightmost group); QA (Step 4) reports ALL candidates, the table is the decision
  - `KEY_CAPO = {…draft per Step 5, user-approved before the master is written…}` — e.g. `{"2": ("Amaj", 2), "3": ("Gm", 3), "4": ("C Maj", None), "5": ("Gm", 3), "16": ("Cm", 3), "18": ("FA", 1), "25": ("C", None), "26": ("Bm", 2), "27": ("Bm", 2), "33": ("Bm", 2), "34": ("Dm", None), "38": ("Gm", 3), "41": ("Gm ou G#m", None), "42": ("Gm ou G#m", None), "45": ("Am", None), "46": ("Bm", 2), "47": ("G ou G#", None), "48": ("C", None), "51": ("Dm", None), "1": ("G maj", None) + form "a capela", …}` — the draft is completed from the source during Step 1 and presented for approval (same workflow as the EN titles)

Parse model (decided, from the source probes):
- Hymn start: line matching `^(\d{1,2})\s*–\s*` at x < 60.
- **Span-level** split: spans with x ≥ 100 are chord material; x < 100 lyric. A row may carry both (inline chords like `…brilho do amor     D7/C/D7`).
- Chord-only rows bind to the previous lyric row when within 3 pt of it; a chord-only row BETWEEN the header and the first lyric row (e.g. hymn 6's lone `Am`) is the **key/capo line**.
- The `\uf059` private-use glyph (end-of-hymn mark in the source) is filtered — it is the pending star/sun/moon todo, NOT a lyric character (todo, not implemented here).
- Bars: `get_drawings()` vertical strokes with x < 50 (measured range 29.7–45.4 in this source), matched to lyric line tops with `BAR_TOL = 3`, outer vs inner by y-range containment — port `extract_sammelmappe.py`'s bar code verbatim where it fits.

- [x] **Step 1: Port the parse model + write `extract_gg.py` with the curation tables above** (MERGE_* locked against both copies — for every merged line, print which copy/page it came from in the QA output).

- [x] **Step 2: Run it to a temp master**

Run: `python3 pipeline/scripts/extract_gg.py pipeline/data/GG.pdf tmp/gg_master.json`
Expected: 52 hymns, QA printout: per-hymn line/chord/bar counts, the merged-copy provenance for 11–20, the two-chord-group candidate list, and NO "chord row bound to wrong line" warnings (each chord row's y within 3 pt of its lyric).

- [x] **Step 3: Master-vs-source verification script**

Independent `fitz` dump of the source (separate code path from the extractor) vs the master: for each of the 52 hymns, the master's PT lines (canonical, merges applied) must equal the source lines of the chosen copy + the documented MERGE_ADD/STRIP/CHORDS deltas — zero unexplained diffs. Bars: every master bar's line range maps back to a source stroke (count match per hymn).
Expected: 0 unexplained diffs, printed per-hymn summary.

- [x] **Step 4: Bars spot-check from the source** (evidence discipline): for 3 hymns with bars (pick 1 with inner bars, 1 with adjacent outer bars, 1 plain), dump the source stroke y-ranges + the lyric line y's and confirm the extractor's `start`/`end` are right.

- [x] **Step 5: Draft `KEY_CAPO` from the source; present to the user for approval** (table: number, printed header, key, capo, retained chord group). Do not write the master until approved.

- [x] **Step 6: Write the master + verify book options** (front-matter parity: cover 1 + 2 blanks = 3 odd → TOC pp. 4–5 → first hymn EN p6; totals even as-is — singers 116, musicians 59 → the single `back_blanks: 1` covers both; no per-booklet override needed).

- [x] **Step 7: Commit**

```bash
git add pipeline/scripts/extract_gg.py pipeline/data/vos-sois-baliza.master.json
git commit -m "extractor+master: Vós sois baliza (GG.pdf, 52 hymns, PT -> EN)

62 printed headers collapse to 52 (hymns 11-20 printed twice;
user-merged canonical text, MERGE_COPY/ADD/STRIP/CHORDS tables,
every merged line page-verified). Bars from the drawing layer
(PT side only). Key = printed key, capo = retained capo-side group
(user rules 2026-12-13). EN slots empty pending the EN_TEXT/EN_TITLES
draft."
```

### Task 5: EN translation — draft → user approval → bake

**Files:**
- Modify: `pipeline/scripts/extract_gg.py` — `EN_TEXT` (verse lines, line-for-line with PT) and `EN_TITLES` (52 titles) tables; `make_master` threads them to `u["de"]`/`title_de`/`label_de` (exactly as `DE_TEXT`/`DE_TITLES` do in `extract_sammelmappe.py`).

**Interfaces:**
- Produces: master with EN in the out slot; line counts per unit identical PT/EN (the renderer validates).
- Direction (same contract as M3): line-for-line, PT wording first, singability second, refrains translate to identical repeated lines, sacred names kept, EN line within ~40 % of the PT length. Hymn 42 is the book title — its EN title leads the TOC's first entry? No: TOC is in source order 1–52; the title hymn is entry 42.

- [x] **Step 1: Draft `EN_TEXT` + `EN_TITLES`** (all 52 hymns) in the extractor; run it; verify line-for-line counts (0 mismatches) and no wrap prediction blowups (`wrap_text` at 16 pt on the EN lines — report any line that shrinks below 14 pt, as a singability flag).

- [x] **Step 2: Present to the user in ~5 chunks** (e.g. hymns 1–10, 11–20, 21–30, 31–40, 41–52), each chunk: PT line / EN draft side by side + the 52 EN titles in one table up front. Collect corrections.

- [x] **Step 3: Bake the approved text into the tables; re-run the extractor; diff the master** — the only changes vs the Task 4 master are the EN slots (and `title_de`/`label_de`).

- [x] **Step 4: Commit** (grouped into the single extractor→master→renderer→out stage commits; EN + KEY_CAPO + PT_FIX + end mark all approved in the same gate, so one extractor commit + one master commit).

### Task 6: Render, convert, verify the booklets

**Files:**
- Create (via pipeline): `pipeline/out/vos-sois-baliza_{singers,musicians}.{docx,pages,pdf}`

- [x] **Step 1: Render + convert**

Run:
```
python3 pipeline/scripts/render_booklets.py pipeline/data/vos-sois-baliza.master.json pipeline/out/
python3 pipeline/scripts/pages_convert.py pipeline/out/vos-sois-baliza_singers.docx pipeline/out/vos-sois-baliza_musicians.docx
```

- [x] **Step 2: Full verification from the rendered PDFs** (script, per `KNOWLEDGE.md` §8):
  - **Census** every page accounted for: singers = 3 front + 2 TOC + 104 hymn pages + overflow (hymn 5, 15, 17 expected 2 spreads each — estimate, unmeasured; the census decides) + back blanks; expected ≈116. Musicians = 1 + 2 + 52 + overflow (5, 15, 17 → 2 pp each) + back = ≈59 (parity fix per Task 4 Step 6 if odd).
  - **TOC**: headings CONTENTS/ÍNDICE at y ≈ 30.3; first entry below the 16 pt padding line; **entry size = the computed value (measure; expected 7 pt)**; last entry bottom < 537; 52 entries each side.
  - **Spread alignment**: for EVERY hymn spread, EN and PT lines share identical y lists from the first verse line down (wrapped titles compensated).
  - **Title zone**: 18 pt bold, first line y ≈ 30.26 on hymn pages; wrapped titles (if any EN title exceeds 327.5 pt at 18 pt — check the 52 `label_de` with `wrap_text`) compensated with the empty-line pad; CAPO line 10 pt on the right for the capo'd hymns.
  - **No author line** on any hymn page (sizes per page: no 10 pt italic author spec anywhere).
  - **Bars**: outer border strokes + inner images at the expected columns (46.0–48.0 / 50.0–52.0), y-ranges hugging the marked lines, 5 pt gaps where the source has adjacent bars; PT (right) side only; continuation pages carry their chunk's bars.
  - **Musicians 2-page cap**: the hymns that actually overflow are 5/17/25 (15 fits one page — the pre-render guess 5/15/17 was wrong), each exactly 2 pages at 16 pt (the 15 pt rung never triggered), no third page anywhere; hymn 52's 12 lines fit one page.
  - **Cover**: full artwork, letterbox green, no crop (pixel check against the composite — 0.000 % diff at full res).
  - **Key/capo**: every capo'd hymn's musicians title carries the verbatim printed key + `CAPO n` (n = retained group); the dropped original-group chords appear nowhere in the musicians DOCX (grep the DOCX text).
- [x] **Step 3: Regression check** — re-render the six committed booklets in this same session, diff size signatures vs Task 2/3's verified output: 0 diffs. (8/8 docPr-normalized member hashes SAME, incl. after the `_chunk_window` fix.)
- [x] **Step 4: Commit** (renderer fixes that the verification forces, grouped; the out/ files are git-ignored).

### Task 7: Docs + todos

**Files:**
- Modify: `AGENTS.md`, `pipeline/KNOWLEDGE.md`, `pipeline/README.md`

- [ ] **Step 1: AGENTS.md** — new book section (source facts: 30 pp, 62 headers/52 hymns, merged canon, no per-hymn authors, EN first target language; verified measurements from Task 6); Conventions gains the 2026-12-13 rules: **capo chord rule**, **no-wrap rule (shrink before wrap, chords travel)**, **singers flow / musicians two-page cap**, **key as printed + capo of retained group**, **TOC entries shrink to fit the two-page spread**; Todos: star/sun/moon end-of-hymn mark (user: design later), EN proof-reading of all 52 (checklist), musicians review with the user, physical test print; todo 2 (paired-spread flow) marked DONE with commit ref.
- [ ] **Step 2: KNOWLEDGE.md** — GG source facts + parse model (span-level x≥100 chord rule, key-line-before-first-lyric rule, `\uf059` filter); `EN_TEXT`/`EN_TITLES` as the second language pair (PT→DE and PT→EN tables, same workflow); paired-spread flow mechanics (chunk split, per-chunk bars, blank page when one side is longer); TOC size formula; the two-page cap.
- [ ] **Step 3: README.md** — `pair: ["pt","en"]` supported, TOC heading map, capo chord rule in the booklet rules, the fit policy (singers flow / musicians two-page cap) replacing the old "15 pt at most" line for fixed books.
- [ ] **Step 4: Commit**

```bash
git add AGENTS.md pipeline/KNOWLEDGE.md pipeline/README.md
git commit -m "docs: Vós sois baliza book + 2026-12-13 pipeline rules (capo chords, no-wrap, flow vs two-page cap, TOC sizing)"
```
