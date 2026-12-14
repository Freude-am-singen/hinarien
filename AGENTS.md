# AGENTS.md — agent notes for this repo

This repo is a library of Brazilian-Portuguese UMB hymnals (`.pages`
booklets + source PDFs) plus a production pipeline that ingests hymnals
and generates A5 ring-bound booklets.

## ⚠️ Evidence discipline — never assume, only claim what is proven

**User rule 2026-12-11 (strong): investigate first, and report ONLY what
can be proven from real sources — never what was assumed.**

- A fact about a *source* must come from the layer that carries it,
  dumped and checked: text → `get_text("dict")`; hand-drawn marks
  (repeat bars, fold lines) → `get_drawings()` — the Sammelmappe2 and
  Cruzeiro bars exist **only** in the drawing layer and are invisible to
  text dumps; user screenshots → the provided image. *Lesson:
  Excelência's two stanza bars were first assumed absent — the
  screenshot clearly shows a bar down each 4-line stanza. And the 8 PDF
  hymns' bars were found only by inspecting `get_drawings()`.*
- A fact about an *output* must come from the rendered-PDF census
  (first-line y, per-line y lists, bar y-ranges checked against line
  y's), a byte diff, or the master JSON — not from what the renderer
  code "should" produce.
- **`get_drawings()` line items report the stroke's CENTER x, not its
  edge.** The 2 pt outer-bar border is a stroke centered at x = 47 →
  visually 46.0–48.0; trusting the center as the left edge put the gapped
  bar image 1 pt off-center (the "two bars slightly offset" the user saw
  on REI DA FLORESTA, pass 4). For sub-point column geometry, verify with
  a **pixel run-scan**: `page.get_pixmap(matrix=fitz.Matrix(12, 12),
  clip=...)` (12× = 864 dpi) and read the dark-run extents per row —
  that is the ground truth for what is printed (`pipeline/data/pocs/bars/` POCs;
  `KNOWLEDGE.md` §8).
- Projections and hypotheses must be labeled as such ("expected ≈84 pt
  — estimate, unmeasured"). Measured values and estimates must stay
  distinguishable in the docs; never write a projection as a fact.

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
  test-caminho, santo-cruzeiro, ausgewaelte-hymnen, vos-sois-baliza.
  **Every artifact is part of the pipeline definition (user
  2026-12-14)** — the standing suite below re-verifies all of them
  against their masters; a failing book must be backfilled (re-
  rendered/converted), not left stale.
- `pipeline/scripts/verify_booklet.py` — **the standing verification
  suite** (promoted 2026-12-14 from the `tmp/` scratch scripts; user
  decision: the chord-bold census is part of it). Master-driven,
  reads only the rendered PDFs: census, per-line text identity (both
  sides), chord presence + **bold** (the font-steal census), EN/PT
  y-identity (fixed books), 864 dpi bar ink (strict columns fixed /
  band legacy), end marks, title y, bottom margin. Negative-tested
  (a mutated master fails exactly its three checks). All 5 books
  PASS 2026-12-14 (census 116:59 / 26:14 / 68:64 / 6 singers-only /
  276:139). Mechanics + ground truth: `KNOWLEDGE.md` §8.
- `pipeline/scripts/` — `extract_cruzeiro.py` (Cruzeiro source → master),
  `extract_sammelmappe.py` (Sammelmappe2/Ausgewählte Hymnen source →
  master; the German text lives in its `DE_TEXT` (verses) and
  `DE_TITLES` (titles) tables — draft → user approval → bake),
  `extract_gg.py` (GG.pdf/Vós sois baliza source → master; the
  **English** text lives in its `EN_TEXT` (verses) and `EN_TITLES`
  (titles) tables, the approved capo table in `KEY_CAPO`, source fixes
  in `PT_FIX`; also re-crops the end-mark asset
  `pipeline/data/vos-sois-baliza_end_mark.png`),
  `render_booklets.py` (master → DOCX), `pages_convert.py` (DOCX →
  `.pages`/PDF via Pages 15.4 AppleScript), `verify_output.py`.

Workflows: extract → `pipeline/data/<book>.master.json` → render →
`pipeline/out/<book>_{singers,musicians}.{docx,pages,pdf}`. Conda env has
`fitz`, `python-docx`; convert via `python3 pipeline/scripts/
pages_convert.py <docx...>` from the repo root (books > ~60 pp exceed
its 300 s cap — `KNOWLEDGE.md` §6 item 8: launch Pages first, then the
same osascript with `with timeout of 600 seconds`).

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
- Nested repeat bars ARE rendered since 2026-12-11 (pass 2: outer column
  `bars` + inner column `bars_in`, two-column bars per
  `pipeline/README.md` §2) — the pre-2026-12-11 "one bar per line"
  limitation no longer applies.
- Regression status (2026-12-11, third pass): the gap rule (see "Third
  pass" below) changed the committed fluente-luz output where the master
  carries adjacent bar ranges — singers p22/24/26/50/52, musicians
  p4/11/12/13/41/43 (plus the pre-existing p50 reflow); user-approved
  2026-12-11, everything else text-identical.

## Ausgewählte Hymnen (2026-12-11) — status & open work

**10 hymns**: 9 from `pipeline/data/sources/Sammelmappe2.pdf` (PT +
guitar chords, **no German in the source** → DE translated in the M3
direction, in the extractor's `DE_TEXT` table) + 1 hand-transcribed
(`MANUAL_HYMNS` in `extract_sammelmappe.py`: **"Excelência"**, Pad.
Alfredo, form Marcha, no key, from a user screenshot 2026-12-11 — not
in the source PDF; merged after source hymn 33 "No infinito do espaço").
First book to use the new house features: `front_image` (the
hummingbird artwork `ausgew.png`, white fill, **centered vertically and
horizontally** — user rule 2026-12-11, fill variant chosen from a
4-variant visual test), `typography: "fixed"` (house style, user rule
2026-12-11: titles 18 pt constant — wrap instead of shrink; verses
16 pt → 15 pt at most; CAPO / form / dedication / notes 10 pt; chords
always follow the verse line's size; ~18 pt top margin above the hymn
title), `numbering: "sequential"` (titles **renumbered 1–10** in
booklet order, old numbers 17/18/33/10/49/59/62/69/20b/53 removed —
user rule 2026-12-11) and `toc: true` (two-page TOC spread, **singers
only**, after the front matter — user rule 2026-12-11). Author lines:
the source prints **bare names** (no "of."), so the booklets keep them
bare — no dedication prefix (user rule 2026-12-11). Front matter:
cover (1) + `front_blanks: 2` = back of cover (white by construction)
+ the source's one blank (user model, confirmed 2026-12-11), then the
TOC spread (2) = 5 (odd) → first hymn DE on p6 (even), DE left in
every spread; `back_blanks: 1`. Booklets in `pipeline/out/` (singers
**26 pp**, musicians **14 pp**), mechanically verified (census,
spread alignment 0.0, cover full-bleed, no dedication prefixes, no
stale numbers, regressions 0-diff). A chord-line fit bug was fixed for
fixed books the same day (the chord gap had been added to the
per-point width, shrinking chord lines to 8.5–11 pt — legacy formula
kept verbatim, `KNOWLEDGE.md` §3).

Second pass (2026-12-11, user requests), re-rendered + mechanically
verified from the rendered PDFs:
- **Repeat bars (outer + inner)**: hand-drawn bars read from the source's
  drawing layer (vertical strokes, x < 60) — 8 of the 9 PDF hymns (none on
  53 ORAÇÃO); Excelência's two stanza bars (lines 1–4, 5–8) read from
  the user's screenshot. Rendered **PT side only** (`bars`/`bars_in`,
  never `bars_de`): the singers' PT page and the musicians page. The outer
  bar is a paragraph left border (fixed x=47 pt); the **inner** bar (hymns
  18 and 33: 4 + 2 inner) is a 2 pt **anchored DrawingML image** at
  x≈51.5–53.5 pt, one run per marked line, height = line pitch (the table
  / run-border / VML / text-box tricks are all dropped by the Pages import
  — POCs in `pipeline/data/pocs/bars/`). Proven, not assumed: in the rendered PDFs
  the inner-bar image tops coincide with the expected line y's (singers
  p9/p11, musicians p5/p6) and the outer bar y-ranges cover exactly the
  expected lines (p7/p9/p13 spot-checks).
- **TOC heading padding**: one empty 16 pt line between the
  INHALTSVERZEICHNIS / ÍNDICE heading and its entry list (user request
  2026-12-11); heading still at first-line y≈30.3, first entry y≈68.5.
- **Title top margin = title height + half** (user rule): the fixed-book
  spacer is one empty **27 pt** line (18 + 9; pitch 30.375 pt); the TOC
  heading gets the same margin. Measured census: first line of every
  body page (hymn titles + TOC) at **y = 30.26 pt**. Page count
  unchanged (singers 26 / musicians 14); spread alignment 0.0; hymn 5
  (18 lines) and hymn 10 (19) bottom y 403.6 / 428.4 < 537 usable.

Third pass (2026-12-11, user requests), re-rendered + mechanically
verified from the rendered PDFs:
- **Gaps between adjacent same-column bars** (user: hymn 3 showed no
  gap between the two short inner bars, hymn 8's two outer bars
  rendered as one long bar): `BAR_GAP = 5.0` pt — `_gapped_ends` finds
  the line that closes a range when the next range starts at `end+1`;
  that line's bar is a 2 pt anchored image of height `pitch − 5`
  (outer column too, at x≈47.0–49.0; `OUTER_BAR_X = 46.5`). The source
  prints the gap: Sammelmappe2 p5/p9 ≈ 7 pt at ≈ 23 pt pitch; Fluente
  Luz p27 3.0 pt, p31/p55 7.7 pt, p13 separate strokes. Measured in
  the re-rendered PDFs: hymn 3 inner gap 92.9→97.9 (singers p11 /
  musicians p6), hymn 8 outer 61.8–92.9 · 97.8–134.3 (singers p21 /
  musicians p11); hymn 2 and Excelência bars unchanged (no false
  gaps); census 26/14, first-line y 30.26. **The gap applies to all
  books (user decision 2026-12-11)** — the legacy Fluente Luz
  booklets were re-rendered with the gaps (singers p22/24/26/50/52,
  musicians p4/11/12/13/41/43; hymns 4/10/12/39/44).
- **ORAÇÃO title spacing**: title-only headers (no author/form/capo/
  note, fixed books) get one empty verse line between title and first
  line — ORAÇÃO "Senhor," at y = 68.5, DE/PT bottoms aligned 428.5,
  both booklets.

Fourth pass (2026-12-11, user requests), re-rendered + pixel-verified
at 864 dpi from the rendered PDFs:
- **Inner bars: equal gaps to outer bar and text** (user: inner bars
  too close to the text): inner column moved 51.5–53.5 →
  **50.0–52.0** (`INNER_BAR_X = 49.5`), so the gaps are 2.0 pt on
  both sides (outer bar right edge 48.0 → 50.0; 52.0 → text x0 54.0).
- **Outer gap image was 1 pt off-center** (user: REI DA FLORESTA's
  first bar looked like "two bars slightly offset"): the paragraph
  border is a 2 pt stroke *centered* at x = 47 (visual 46.0–48.0 —
  `get_drawings()` reports the center, not the edge), while the image
  rendered at 47.0–49.0. `OUTER_BAR_X` 46.5 → **45.5** (image now
  46.0–48.0, coinciding with the border). Pixel-verified: REI DA
  FLORESTA's bar column is (46.0, 48.0) on every line, border and
  image alike (singers p21, musicians p11; fluent booklets too).
  Census/first-line y unchanged (horizontal move only).

Fifth pass (2026-12-11, user request), re-rendered + verified from
the rendered PDFs:
- **German hymn titles** (user: the titles were the missing piece,
  "translated into the to-language"): new `DE_TITLES` table in
  `extract_sammelmappe.py` (source number → German title), drafted
  from the approved DE verses, **user-approved with two
  corrections: LOBSANG (not Canticule) and Michael (not Miguel)**.
  `make_master` threads it to `title_de`/`label_de`; the renderer
  renumbers and the TOC DE column reads `title_de` — no renderer
  change. Master diff vs previous: exactly the 19 expected values
  (9 `title_de` + 9 `label_de` + one DE verse line). The Michael
  correction also fixed the DE verse "Im Schwert des heiligen
  Miguel" → "…Michael" (hymn 62, user name rule). **Baked-in
  workflow rule (user 2026-12-11): DE titles (and lines) follow
  draft → user approval → bake into the extractor tables; the
  renderer never guesses a title.** Verified: all 10 DE page titles
  + TOC DE column German, census 26/14, musicians unchanged (PT
  only), verse sizes unchanged (16 pt; hymn 10's documented 14.5 pt
  on both sides).
- **Three DE titles wrap at 18 pt — with verse-alignment
  compensation (user rule 2026-12-11: "as long as the verses align,
  the wrapping is okay"):** hymns 1 (LOBSANG DES PROPHETEN DANIEL),
  7 (DAS SCHWERT DES HEILIGEN MICHAEL), 10 (GEBET DES HEILIGEN
  FRANZISKUS) exceed the 327.5 pt AVAIL_W at 18 pt, so they wrap
  (house rule: wrap, never shrink). The first render left the DE
  column one title-line lower (verses misfaced) — the renderer now
  predicts each side's title line count with `wrap_text(label, 18)`
  and pads the shorter side with empty 18 pt title lines right after
  its title (fixed books only). Measured after the fix: all 10
  spreads line-for-line aligned from the author line down (DE/PT y
  lists identical), hymn 10 base size unchanged (16 pt), DE/PT
  bottoms equal (316.0, 316.0, 448.8). The legacy books are
  untouched (their titles shrink instead of wrapping).

## Vós sois baliza (2026-12-13) — status & findings

**52 PT hymns + English** (S.R. Germano Guilherme) from
`pipeline/data/GG.pdf` (30 pp A4 score, guitar chords) —
**rendered, converted, and fully verified from the rendered PDFs**.
First book to use: the source's **end mark**, **English as out
language** (`pair: ["pt", "en"]`; the EN text lives in
`EN_TEXT`/`EN_TITLES` in `extract_gg.py` — draft → user approval →
bake, same workflow as the DE tables), and the three 2026-12-13
renderer rules. Booklets in `pipeline/out/` (singers **116 pp**,
musicians **59 pp**):

- **Source:** 62 printed headers collapse to **52 canonical hymns** —
  hymns 11–20 are printed **twice** (blocks A = pp. 5–9, B =
  pp. 10–14, small textual variants); the merged canon is the
  extractor's `MERGE_COPY`/`MERGE_ADD`/`MERGE_STRIP`/`MERGE_CHORDS`
  tables, every line page-verified. Chords ride **inline** (span
  x ≥ 100 = chord, x < 100 lyric; chord-only row within 3 pt binds to
  the previous line; a chord-only row *before* the first lyric is the
  key/capo line).
- **Key/capo (user-approval gate 2026-13; capo strip 2026-14):**
  `key` = the original key, **capo hint stripped** wherever the CAPO
  line prints the number (user rule 2026-12-14: the smaller capo is
  the correct one, it rides the CAPO line, not the title) — e.g.
  `Amaj (G capo2)`→`Amaj`, `FA (E capo 1) (D capo 3) (C capo5)..`→
  `FA`, 41–42 `Gm ou G#m (Em capo 3 ou 4)`→`Gm ou G#m`, 43 `Em capo 4
  (=Am bemol)`→`Em (=Am bemol)`; printed source forms recorded in the
  `KEY_CAPO` comment. `capo` = the retained group's, from `KEY_CAPO`
  — **24 capo'd hymns** (2=2, 3=3, 5=3, 15=2, 16=3, 18=1, 26–29=2,
  30=3, 33=2, 36=2, 37=2, 38=3, 39=3, 40=4, 41=3, 42=3, 43=4, 44=3,
  46=2, 49=3, 50=2; 52=None — main Em group kept). When the source
  prints a main + parenthesized alternative group, the **capo-side
  group is kept** (user rule; `CHORDS_KEEP_LEFT` otherwise, 5 hymns).
- **Anomalies (user decisions 2026-12-13):** hymn 8 `C  (only)` kept
  as printed; hymn 39 line 6 fixed to `O Divino Pai mandou`
  (`PT_FIX`); hymn 16's trailing `***` line **removed** (20 → 19
  lines, EN trailing blank dropped); **end mark = the source's
  Wingdings U+F059 glyph (49 instances, one symbol) cropped to
  `pipeline/data/vos-sois-baliza_end_mark.png` and printed CENTERED
  on all 52 hymns** — incl. the 9 that lack it in the source (1–8,
  10). Mechanism: book option `end_mark: {image, size_pt: 14}`, one
  page-centered anchored image on its own 18 pt verse line, consuming
  one fit-budget line (`em_extra`). Measured: all 156 marks
  (104 + 52) page-centered (x-center 210.26 vs 210.0), max 0.00 pt
  vertical deviation.
- **Verified (2026-12-13, from the rendered PDFs):** 0 missing lines
  in all 52 hymns × both booklets; EN/PT verse y-lists identical on
  every spread (incl. the 3 overflow spreads); all 18 pt titles at
  y = 30.3; TOC 7 pt (52 entries/page, last entry bottom 460.8);
  24 CAPO lines match the master; two 15.5 pt no-wrap shrinks
  (p71, p109); no text below y = 545; no author lines; hymn 16 ends
  clean; hymn 39 corrected; cover 0.000 % pixel diff (full res);
  8/8 committed booklets re-render byte-identical (docPr-
  normalized).
- **Overflow hymns** (singers paired flow, musicians two-page cap):
  **5 (34 lines after the stanza-blank restore), 17 (27), 25 (23
  incl. 3 blanks)** — singers on paired continuation spreads
  (p16/17, p42/43, p60/61), musicians on two pages at 16 pt (the
  15 pt rung never triggered; hymn 52's 12 lines fit one page).
  Since the even split + stanza blank (2026-12-14 passes, below):
  5 → 15+19 lines (12+16 verse lines, page 2 starts "São nove horas
  do dia"), 17 → 14+13 (12+12, page 2 starts "Tem a sempre Virgem
  Maria"), 25 → 12+11 (10+10, page 2 starts "O meu divino Pai");
  census unchanged (116/59).

**Defect pass (2026-12-14, user: "look at the bars" + duplicate
capo)** — re-rendered, converted, re-verified (commit `ed8055f`):

- **Bars: window rule** — the old top-in-range hit test dropped the
  FIRST line of every bar (the source's hand-drawn strokes start 3–9
  pt below the first line's top — hymns 5/6/8 named, 43 hymns
  affected; all 133 source strokes are ≥ 2 lines tall, min 20.8 pt,
  so no real one-line bar exists). New rule in `parse_hymn`: the
  stroke height fixes the line count `n = round(h/pitch)` and the bar
  is the run of `n` consecutive lyric lines with maximum total box
  overlap against the stroke (anchors even where the drawer started
  late / ended early — hymn 20's outer bar ends exactly where the
  inner one starts). 43 hymns changed bar ranges (start-extensions +
  6 end-corrections where the stroke bottom sat in the next line's
  descender zone), each mapped to its source stroke, no overlaps.
  Proven from the rendered PDFs: pixel run-scan at 864 dpi (x 47
  outer / x 51 inner columns, line midpoints) — 3008 samples, ink
  iff the line is in a bar range, 0 failures, both booklets, EN sides
  bar-free, continuation pages bar-free.
- **Capo: stripped from the title keys** — user rule 2026-12-14 (the
  smaller capo is correct; it rides the CAPO line, not the title):
  the 24 capo'd hymns now print `Amaj`/`Gm`/`FA`/`Bm`/… with the
  parenthetical capo hint gone (printed source forms in the
  `KEY_CAPO` comment); the 24 CAPO lines and all capo numbers are
  unchanged. Musicians PDF contains no "capo" text outside `CAPO n`.
- **Re-verified suite (from the new PDFs):** 156/156 verse lines
  text-identical (52 PT + 52 EN + 52 musicians); EN/PT y-lists
  identical on every spread; 156 end marks centered (max 0.26 pt off
  210.0); all 104 hymn first-lines at y = 30.26; no text below
  y = 545; census unchanged (singers 116 / musicians 59 — the shorter
  keys did not reflow any page).

**Even-split pass (2026-12-14, user: two-page hymns divide the verses
equally; musicians page 2 gets the first verse's chords 1:1)** —
re-rendered, converted, re-verified (commit `9dc1b20`):

- **Even two-page split, all fixed-book hymns that overflow** (user
  rule 2026-12-14, scope confirmed: all two-page hymns, not just the
  lone-line case): the fill-first split (19+1, 19+5, 19+9) is
  replaced by an even division of the VERSE lines — `_balanced_split_k`
  picks the verse boundary (page 2 starts at the first line of a
  verse; the separating stanza blank rides at the foot of page 1)
  closest to a 50/50 verse-line count; if none fits both pages'
  capacities, the fill-first split is kept. Singers: EN and PT must
  break at the same line (adopted only when they agree and the line
  is a verse on both). Measured: hymn 5 → 15+18 lines (12+16 verse
  lines, p2 starts "São nove horas do dia"), hymn 17 → 14+13 (12+12,
  p2 "Tem a sempre Virgem Maria"), hymn 25 → 12+11 (10+10, p2 "O
  meu divino Pai") — musicians pp8/9, 21/22, 30/31; singers
  pp14/15+16/17, 40/41+42/43, 58/59+60/61. (Hymn 5's page 1 later
  gained the restored dez/onze stanza blank → 15+19 lines, next
  pass; the 12+16 text-line split is unchanged.)
- **Page-2 first-verse chords (musicians only)**: the source writes
  chords on the first verse only, so the first verse landing on page
  2 carries the first verse's chord sequence **1:1**
  (`_apply_page2_chords`, fills only chord-free lines); the rest of
  page 2 stays chord-free. Hymn 25 p31 (user-confirmed mapping):
  "O meu divino Pai"→C, "Foi quem Lhe acompanhou"→C!, "E aqui Lhe
  colocou,"→Am / E, "E aqui Lhe colocou"→Am / Em, "Como Mestre
  ensinador."→G7 / C; hymns 5/17 page 2 first verse: Em/D/Em/C-D7-G
  and C/Am-C/Am-G/Am-G/Am-G/F-C.
- **Verified from the rendered PDFs:** 156/156 verse lines
  text-identical (12.5–16.6 pt filter — the no-wrap shrinks count);
  EN/PT y-lists identical on every spread; bar ink 2892
  line-samples (864 dpi, x 46–48 outer / 50–52 inner, master-line
  index → line y map, blanks walked) 0 failures — bars stay on page
  1, continuation pages bar-free; end marks 104+52 centered (max
  0.26 pt off 210.0); all titles y = 30.26 ± 0.5; no text below
  y = 545; census 116/59 unchanged. **Regression: the 8 other
  committed booklets re-render text-identical** (their code paths —
  legacy books, single-page hymns — are untouched by the new rules).

**Page-2 bars + hymn-5 stanza blank (2026-12-14, user: the first
stanza's bars also go on the first verse of page 2; hymn 5's dez/
onze stanzas must be separated)** — re-rendered, converted,
re-verified (commits `74abfb7` + `8d3818b`):

- **Page-2 first-verse bars (both booklets, PT side only)** — user
  rule 2026-12-14 (mirrors the page-2 chord rule: a split hymn must
  be singable/playable from page 2): a hymn whose first verse carries
  repeat bars ALSO draws them on the first verse landing on the
  continuation page. `_copy_first_verse_bars` copies only bars fully
  inside the first verse, shifted 1:1 onto the chunk's first verse
  (same length required); verse lines that already carry a bar are
  never doubled; the 5 pt gap rule is recomputed on the merged list.
  Woven into both chunk loops (singers PT continuation page +
  musicians page 2; the EN side is never inked). Measured at 864 dpi:
  hymn 5 p17 (singers PT) / p9 (musicians) lines 16–19, hymn 17
  p43/p22 lines 15–20, hymn 25 p61/p31 lines 13–17 — all inked at
  x 46–48, control lines on the same pages bar-free, EN pages at the
  same y's bar-free.
- **Hymn 5 stanza blank restored** — the source continues hymn 5
  across its p2/p3 page break WITHOUT the stanza gap (p2 ends the dez
  stanza, p3 opens the onze stanza), so the two 4-line stanzas were
  ingested clumped as one 8-line stanza. User rule 2026-12-14: **the
  first verse's line count defines the hymn's stanza structure —
  mostly** (a longer stanza straddling a source page break is an
  artifact; occasional exceptions exist and stay as printed).
  Curation table `STANZA_BLANKS = {5: [24]}` in `extract_gg.py`
  inserts the blank (mirrored into EN at the same line-paired index;
  the musicians lines mirror it from PT) — hymn 5 is now 34 lines
  (28 verse + 6 blanks). All 52 hymns scanned: hymn 5 is the only
  artifact; the other first-verse deviations are genuine,
  page-verified in the source (gaps 27.8–28.4 pt between the
  stanzas), and stay as printed: 8 [6,4,4], 10 [4,4,5], 15 [8,5,5],
  20 [6,4,4,4], 24 [6,4,4,4].
- **Master diff:** exactly hymn 5's three line lists (33 → 34 lines),
  everything else byte-equal. **Verified from the rendered PDFs:**
  156/156 verse lines master-identical; EN/PT y-lists identical
  every spread; hymn 5's p2 now shows the dez/onze blank (musicians
  p9 gaps 34.2/36.0/36.0 pt vs ≈17 intra-stanza); bar ink (incl. the
  page-2 copies) 0 failures both booklets; end marks 104+52
  centered; all titles y = 30.26 ± 0.5; no text below y = 545;
  census 116/59 unchanged. **Regression: the 8 other committed
  booklets re-render text-identical.**

**Chord-bold pass (2026-12-14, user: "render all in bold where
possible")** — re-rendered all 5 books, re-converted, re-verified
(commit `73ee072`):

- **Defect (measured in the pre-fix PDFs):** the LAST character of
  the chord rendered *regular* on every **bar-image** line (gap /
  inner / outer-image lines; border-only bar lines unaffected) —
  24 non-bold chord spans in the Vós sois baliza musicians booklet
  (all x≈369, 16 pt, e.g. hymn 5 line 2 "D", hymn 19's inner-bar
  lines), plus the same defect in the legacy books: Fluente Luz 6
  (musicians p4/11/12/13/41/43 — exactly its gap pages), Santo
  Cruzeiro 37, Ausgewählte Hymnen 9. Proven in the DOCX XML: the
  chord run is bold (`<w:b/>`) — the loss happens in the **Pages
  import**, not the renderer.
- **Mechanism (POCs `pipeline/data/pocs/pocbold*/`):** Pages re-renders the final
  glyph of the run that ends right before an anchored drawing with
  the **drawing run's rPr** ("font-steal"); a bold drawing run even
  bolds a regular lyric's last char, a bare one reg-ifies a bold
  chord's. Moving the drawing run earlier / spacer runs did not help
  — only the drawing run's own rPr does.
- **Fix:** `_bar_image`'s drawing run carries the weight of the run
  preceding it (`<w:b/>` when the line ends in a chord, explicit
  `<w:b w:val="0"/>` otherwise).
- **Verified from the re-rendered PDFs:** 0 non-bold chord spans in
  all 5 musicians booklets (329/655/2219/47 spans; cruzeiro's 9
  remaining "hits" are a census false positive — the italic form
  label "Marcha/Marsch (Fogos/Feuerwerk)" substring-matches the
  single-char chord "F"); Vós sois baliza full suite ALL PASS
  (156/156 master-identical, y-identity, 2892 bar-ink samples 0
  failures, end marks, titles, census 116/59). Char-level comparison
  of the 7 legacy booklets vs their pre-fix PDFs: page counts
  identical, no char missing or vertically moved, **zero
  bold→regular flips**; the only deltas are the stolen glyphs
  reg→bold (in place) plus a ≤ 1 pt horizontal shift of the chord on
  those lines (stolen glyph width changed, e.g. fluente p11 left
  edge 306.5→305.56 pt). All six fixed legacy booklets re-promoted
  to `pipeline/out/` (.pages + .pdf).
- **Conversion drift found + proven:** re-converting
  `test-caminho_singers.docx` — whose re-rendered DOCX is
  **byte-identical** (zero drawings in the file) — moved the front
  title y53.91 → y233.91, so the Pages DOCX→PDF step is not a
  byte-stable function of its input (KNOWLEDGE §6 item 10). The
  test-caminho booklet is left as committed (no source change
  justifies a re-promotion).

## ⚠️ Open todos (do in a later session, in this order)

Framing (user 2026-12-14): the open booklets below (Cruzeiro fixed
re-render, the proof-reads) are **few-shot teachings** for the
pipeline — each one completed extends what the standing suite and
the renderer are proven to handle, not just another deliverable.


1. **Re-render Santo Cruzeiro with `typography: "fixed"`** — add
   `"typography": "fixed"` to the Cruzeiro master's book options and
   re-render + convert + re-verify (census, spot-check hymns 3/6/36/56/
   45, section pages). This changes sizes vs. the committed legacy
   output (forms 14→10 pt, capo 12→10 pt, pages that shrank below 15 pt
   go back up) — expect a different page census; treat the new output as
   the deliverable only after the user sees it. (The old `MIN_PAGE` 9 pt
   shrink and `fit_title_size` title shrinking must NOT apply to fixed
   books.) The fixed title spacer (empty 27 pt line, pitch 30.375 pt)
   is untested without a cover: the Cruzeiro re-render has no
   `front_image`, so the title is *expected* at ≈53.6 + 30.4 ≈ 84 pt
   (estimate, unmeasured — the covered books measure 30.26 pt) —
   check the census first-line-y and decide whether the spacer should
   be cover-only. The master was
   already corrected on 2026-12-11 to drop the
   per-hymn "of. Mestre Irineu Serra" / "gew. Meister Raimundo Irineu
   Serra" dedication (he is the hymnal author, book-level — user rule
   2026-12-11), so the re-render must show **no author line** on the
   hymn pages; the committed legacy output still carries it.
2. ~~**Multi-page hymns: paired-spread flow**~~ — **DONE 2026-12-13
   (`d187512`)**: overflowing units split into page-sized sub-spreads,
   out-language left / PT right until the hymn ends; page 2+
   headerless flow; bars remapped per chunk (`_chunk_bars`); blank
   page keeps the pairing when one side overruns; the chunk→line
   window map (`_chunk_window`) accounts for the phantom title-only
   blank and end-mark slots (the hymn-17/25 lost-line bug, found +
   fixed 2026-12-13). Verified in Vós sois baliza (singers hymns
   5/17/25); 8/8 committed booklets re-render identical.
3. **Configurable translation languages** — make the input/output
   languages of the translation pass configurable/detectable (currently
   PT→DE is hard-wired into the prompt, the M3 direction, and the
   extractor's `DE_TEXT`/`DE_TITLES` tables).
4. **Section pages invert the side parity** (found 2026-12-11 while
   documenting page balance): a section page is a single page, so every
   hymn after it comes out DE-right / PT-left (Cruzeiro: hymns 117 ff.
   after p234 HINOS NOVOS, and 1-pra-pillar ff. after p265 DIVERSÕES).
   Line alignment across the spread still works; only the side
   convention flips vs. the front of the book. Decide: accept, make
   section pages two pages (title + blank), or insert a compensating
   blank before each section — then re-render. Details:
   `pipeline/KNOWLEDGE.md` §4 "Page balance".
5. **Proof-read the Ausgewählte Hymnen booklet** (see checklist below);
   the **musicians booklet is to be reviewed together with the user**
   (interactive session, user rule 2026-12-11) — it has no TOC and the
   renumbering/chord-line sizes were not shown to the user yet.

## ⚠️ Proof-reading todo (open — not yet done)

### Vós sois baliza (first in, it's the new book)

Mechanically verified (2026-12-13, see the book section) but **not
human-proofread**. Before any print run:

- [ ] **All 52 hymns, both booklets** vs. `pipeline/data/GG.pdf`:
      lyrics, chords, keys, capo lines, repeat bars. The **merged
      canon (11–20)** is the critical part — each merged line came
      from block A or B (provenance printed by the extractor).
- [ ] **The English translation** (`EN_TEXT`/`EN_TITLES` in
      `extract_gg.py`, agent-drafted — user-approved 2026-12-13 with
      the `Mestre`-stays-`Mestre` correction): singability, length
      balance vs. the PT lines, refrains identical, sacred names;
      the two EN titles "Our Mestre" / "The Mestre".
- [ ] **The 9 end marks the source lacks** (hymns 1–8, 10): confirm
      the user is happy they are printed there too (decision was
      "all 52", spot-check the look).
- [ ] **The 15.5 pt no-wrap lines** (singers p71 hymn 30
      "É Jesus Cristo Redentor, Filho da Virgem Maria", p109 hymn 49
      "Quem bem ouvir presta atenção no que Ele diz") — confirm
      acceptable.
- [ ] **Musicians booklet review with the user** (interactive, user
      rule pattern) — no TOC, key lines verbatim (incl. hymn 18's
      run-on and hymn 8 `C  (only)`), the 23 CAPO lines, the
      two-page hymns 5/17/25.
- [ ] **TOC at 7 pt** (52 entries/page) — readability check in the
      `.pages` file.
- [ ] Physical **test print** of a few spreads (chords on the line,
      end mark, binding margins).

### Ausgewählte Hymnen

- [ ] **All 9 source hymns, both booklets** (now numbered 1–3, 5–10)
      vs. `Sammelmappe2.pdf`: lyrics, chords (incl. hymn 1's D7/Gm
      bound to the "Louvai-o" line and **CAPO 2**), keys, authors;
      hymn 10 (ORAÇÃO) without author/chords. The old source numbers
      (17, 18, 33, 49, 59, 62, 69, 20b, 53) were removed by the
      renumbering (2026-12-11) — confirm that is wanted.
- [ ] **Hymn 4 "EXCELÊNCIA"** (singers p12/13, musicians p7):
      hand-transcribed from a user **screenshot** (not in the source
      PDF) — verify every line and chord against the screenshot
      ("Redentor", "hei de vencer", chords C / Am, A7 / Dm, Bm7(B5) /
      E, Dm / E / Am), bare "Pad. Alfredo", form "Marcha", no key, and
      the **repeat bar down each 4-line stanza** (the screenshot shows
      it; it was once wrongly assumed absent — see Evidence
      discipline).
- [ ] **Repeat bars, both booklets** (PT page only) vs. source: hymn 1
      lines 1–2; hymn 2 two outer bars **+ the 4 inner bars now
      rendered** (second column, anchored images — visually confirm
      spacing/placement); hymn 3 outer lines 1–4 **+ 2 inner, now
      with a 5 pt gap between them, and the inner column at equal
      2 pt gaps to outer bar and text (x 50.0–52.0, 4th pass)**;
      hymn 5 lines 1–4; hymn 6 lines 1–2; hymn 7 lines 1–4; hymn 8
      **two short outer bars with a 5 pt gap** (was one continuous
      bar, fixed 3rd pass; 4th pass fixed the 1 pt off-center double
      line in the first bar); hymn 9
      lines 1–2 + 4–5; hymn 10 none; Excelência lines 1–4 + 5–8
      (no gap — its two bars are separated by the unbarred line 5).
- [ ] **The German titles** (`DE_TITLES` table, drafted by me,
      user-approved 2026-12-11 with LOBSANG + Michael): all 10 DE
      page titles + the TOC DE column; hymns 1/7/10 wrap onto two
      lines (user rule: wrapping OK if the verses align — the
      renderer pads the PT side with an empty title line; verify
      the three wrapped spreads read well).
- [ ] **The German translation** (`DE_TEXT` table in
      `extract_sammelmappe.py`, mine — not the user's work):
      singability, length balance vs. the PT lines, sacred names,
      refrains identical; hymn 62 verse now reads "…heiligen
      Michael" (user correction). **Excelência's German is the
      least sure** ("Exzellenz" title from the user; "will ich
      siegen" for the stock "hei de vencer").
- [ ] Front page: the white, centered cover (artwork centered
      vertically + horizontally, no stretch/crop).
- [ ] **ORAÇÃO title spacing** (added 2026-12-11): the empty line
      between the title (y 30.3) and "Senhor," (y 68.5) reads
      harmoniously in both booklets (singers p24/25, musicians p13).
- [ ] The two hymn-10 (ORAÇÃO DE SÃO FRANCISCO, source 53) lines that
      still overflow at 15 pt ("Onde houver desespero…" PT, "Mache mich
      zu einem Werkzeug…" DE) were shrunk to 14.5 pt in that spread
      only — confirm acceptable.
- [ ] The **title top margin = title height + half** (fixed books:
      empty 27 pt line; TOC heading same; titles measured at y ≈ 30.26
      pt) reads harmoniously vs. the other margins — eyeball a few
      hymn pages in the `.pages` files.

### Santo Cruzeiro

The Santo Cruzeiro booklets in `pipeline/out/` are **mechanically
verified (page census, spread alignment, bar positions) but NOT
human-proofread**. Before any print run, review:

- [ ] **All 134 hymns, both booklets** — line-by-line against the source
      PDF (`pipeline/data/sources/Hymnarium_Mestre
      Irineu_Cruzeiro_Deutsch_PT.pdf`): lyrics, chords, repeat bars,
      labels. German lines kept verbatim incl. source hyphen breaks
      (`Ich bit-te`, `We - lt`) — confirm that is wanted.
- [ ] **Per-hymn dedication removed** (2026-12-11, user rule): the
      committed legacy output still prints "of. Mestre Irineu Serra" /
      "gew. Meister Raimundo Irineu Serra" on every hymn — wrong (he is
      the hymnal author, book-level). The corrected master has
      `author_pt`/`author_de: null` on all 134 hymns; confirm the
      fixed re-render shows no author line on the hymn pages.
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

- **Empty pages are kept.** If a source (or the layout logic) contains
  empty/blank pages, they stay in the booklet — they are what make the
  out-language / in-language alignment work (DE verso / PT recto across
  the spread). Never "clean up", merge, or skip a blank page: an
  extractor records it (`blank_after`, `front_blanks`, `back_blanks`,
  empty unit rows), a renderer emits it. (User rule 2026-12-11.)
- **Page balance is set by the master, not the renderer.** Everything
  before the first hymn must be an **odd** page count so the first DE
  page lands even (DE left / PT right), and the total should be even.
  Knobs: `front_image`/`front_title` (1 each), `front_blanks`,
  `back_blanks`; section pages consume 1 and invert following hymns
  (todo 4). Full even/odd math: `pipeline/KNOWLEDGE.md` §4 "Page
  balance".
- **Author line = dedication only when the source prints one** (user
  rule 2026-12-11): `of.` / `ofertado` / similar in the source →
  dedication (DE `gew.`). Bare name in the source → kept bare, no
  prefix added. The author of the whole hymnal is book-level, never a
  per-hymn dedication (Cruzeiro: Mestre Raimundo Irineu Serra is NOT
  rendered on the hymn pages).
- **Repeat bars: two columns, gapped where the source prints two bars**
  (user rules 2026-12-11, passes 2–4; mechanics in `KNOWLEDGE.md` §3):
  outer column = paragraph left border (2 pt stroke centered at x 47,
  visual 46.0–48.0) or a coinciding anchored image; inner column
  (`bars_in`) = 2 pt anchored image at 50.0–52.0 — **equal 2.0 pt
  gaps to the outer bar and to the text**. Adjacent same-column ranges
  (next starts at `end+1`) render as **two bars with a 5 pt gap** —
  applies to **all books**, user decision 2026-12-11 (Fluente Luz
  re-rendered with the gaps). PT side only. **Chords are bold
(user rule 2026-12-14):** bar-image drawing runs carry the weight of
the preceding run (Pages font-steal, `KNOWLEDGE.md` §3 / §6) or the
last chord char prints regular.
- **Titles: wrap, never shrink; but the verses must align** (user rule
  2026-12-11, fifth pass): fixed-book titles are 18 pt constant; a
  long title wraps, and when one side wraps more than the other the
  renderer pads the shorter side with empty title lines so author/form/
  verses still face across the spread.
- **Translated text (verses AND titles) follows draft → user approval →
  bake** (user rule 2026-12-11, fifth pass): the agent drafts into the
  extractor tables (`DE_TEXT` / `DE_TITLES`), the user approves each
  entry (this session: LOBSANG not Canticule; Michael not Miguel), then
  it is committed. The renderer never guesses a title or a line. Sacred
  names follow the user's corrections.
- **Title-only headers** (no author/form/capo/note, fixed books) get
  one empty verse line between title and first line (ORAÇÃO; user
  request 2026-12-11, third pass).
- **Capo chord group only** (user rule 2026-12-13): when the source
  prints a main + a parenthesized alternative chord group, the booklet
  keeps the **capo-side** group when the header carries a capo
  (extractor `CHORDS_CAPO_ONLY`); otherwise the main group
  (`CHORDS_KEEP_LEFT`). `key` = printed key verbatim; `capo` = the
  retained group's capo number (`KEY_CAPO`, draft → user approval →
  bake).
- **Verses never wrap — shrink instead** (user rule 2026-12-13): a
  verse line wider than the column shrinks in 0.5 pt steps (chords
  travel with the line); wrapping would break the line-for-line spread
  alignment. (Titles still wrap, never shrink.)
- **Fixed-book fit policy** (user rule 2026-12-13): singers — 16 pt
  always; an overfull unit **flows** onto paired continuation spreads
  (out-language left / PT right, headerless). Musicians — **never a
  third page**: 16 pt on 1–2 pages, 15 pt only to make two pages work.
  Legacy books keep their shrink behavior. A two-page split is the
  **even verse split** (user rule 2026-12-14): verse lines divided
  as equally as possible at a verse boundary (page 2 starts at a
  verse, never a stanza blank; EN/PT break at the same line), and in
  the musicians booklet the first verse of page 2 carries the hymn's
  first-verse chords 1:1 (rest of page 2 chord-free), **and both
  booklets** carry the first-verse repeat bars onto the first verse
  of page 2 (PT side only, `_copy_first_verse_bars` — a split hymn
  must be singable/playable from page 2; bars fully inside the first
  verse are copied 1:1, never doubled).
- **Stanza structure from the first verse** (user rule 2026-12-14,
  Vós sois baliza): the first verse's line count is the template for
  the hymn's stanzas — *mostly*. A stanza longer than the first's
  that straddles a source page break is an artifact (the source
  continues across the break without the stanza gap) and the blank
  is restored via the extractor's `STANZA_BLANKS` table (hymn 5
  dez/onze); genuine structural exceptions stay as printed (scanned
  2026-12-14: 8 [6,4,4], 10 [4,4,5], 15 [8,5,5], 20/24 [6,4,4,4]).
- **TOC entries shrink to fit the page**: entry size = largest of
  16…7 pt that fits one page; heading per out-language
  (INHALTSVERZEICHNIS / CONTENTS / ÍNDICE).
- **End mark** (user decision 2026-12-13, Vós sois baliza): the
  source's end-of-hymn glyph, cropped to a PNG and printed **centered
  on all 52 hymns** via book option `end_mark: {image, size_pt}` — one
  page-centered anchored image on its own verse line, consuming one
  fit-budget line; in the overflow path it rides the last chunk of
  each side. The chunk→line mapping must subtract the phantom
  title-only blank and the end-mark slot on the correct side
  (`_chunk_window`) or lines silently fall through the gap.
- **Pair slot is language-generic**: `pair: ["pt", "de"|"en"|…]`; the
  master's out-language fields keep the names `title_de`/`label_de`/
  `u["de"]` whatever the language (EN now lives there). Renaming is
  todo 3, not an in-build change.
- **Big-book conversion**: books > ~60 pp exceed `pages_convert.py`'s
  300 s cap — launch Pages first, then the same staged osascript with
  `with timeout of 600 seconds` (`KNOWLEDGE.md` §6 item 8).
- Commit as you go, grouped per stage (extractor → master → renderer →
  docs), like M1 (`dfcbe3d`).
- The pre-existing untracked files at the repo root (`Este_presenca.pages`,
  `Mestre_Irineu/…`, `Pd_Ze_Ricardo/…`, `Wunder_Berliner_Liederbuch/…`)
  are user material — leave them alone. (`pipeline/data/sources/` and
  the other pipeline inputs are tracked since 2026-12-14, for
  reproducible clones — `pipeline/README.md` §0.)
- `tmp/` is scratch space for renders and dumps.
- Booklet rules (chords bold right-aligned in the verse line's size,
  house typography 18/16→15/10 for `typography: "fixed"` books, author
  above form in the right column for new books, DE on verso / PT on
  recto — multi-page hymns keep pairing until the hymn ends — intentional
  blank pages) are specified in `pipeline/README.md` §2–§4 and
  `pipeline/KNOWLEDGE.md` §3–§4 — do not "optimize" them away.
