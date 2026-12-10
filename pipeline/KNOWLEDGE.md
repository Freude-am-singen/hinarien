# Booklet pipeline — accumulated knowledge

Everything learned building the Fluente Luz Universal (M1), test-caminho, and
Santo Cruzeiro (M2) booklets. Read `README.md` for the user-facing spec and
milestones; this file is the *how* — the hard-won mechanics, numbers, and
pitfalls that make a future session productive on day one.

---

## 1. Big picture

```
source PDF/DOCX/text
   → ingest script → master JSON (pipeline/data/<book>.master.json)   [source of truth]
   → render_booklets.py → <book>_{singers,musicians}.docx
   → pages_convert.py (Pages 15.4 via AppleScript) → .pages + .pdf
   → verify with PyMuPDF (page census, spread alignment, size signatures)
```

- One master JSON per book drives **both** booklets **and** the M3
  translation work queue. A hymn whose `singers`/`musicians` is `null` is
  simply not rendered by that booklet; missing fields are later-pass work.
- Conda env has `fitz` (PyMuPDF), `python-docx`, `PIL`, `lxml`, `bs4`,
  `pypdf`. Run everything from the repo root.
- `pipeline/out/` is git-ignored on purpose (regenerable); masters are
  committed. `tmp/` is scratch.
- Commits are grouped per stage: extractor → master → renderer → docs.

## 2. What a `.pages` file actually is

- ZIP bundle: `Index/*.iwa` + `Data/` (images) + `Metadata/`.
- `.iwa` = protobuf stream in **non-standard Snappy framing**:
  `chunk = [1-byte type][3-byte LE length][body]`, body = raw Snappy block
  (varint uncompressed length + LZ77). Parser: `pipeline/scripts/iwa.py`.
- All document text lives in type-`2001` messages (one long string per text
  frame) → **full text extraction works without opening Pages**.
- **Layout (positions, page breaks) is in other protobuf types and is not
  practically decodable → page structure is read from the exported PDF.**
  Workflow: `.pages` → (Pages) → PDF → parse with PyMuPDF.
- There is **no public `.pages` writer**; hand-writing one is a research
  project. The proven route is **DOCX → Pages import** (POC passed: A5
  geometry, bold titles, right-aligned bold chords, CAPO all render).

## 3. Rendering geometry (verified against original PDFs)

| constant | value | note |
|---|---|---|
| page | A5 portrait **420 × 595.3 pt** | |
| margins | left 54 / right 38.5 / top 53.6 / bottom 57.5 | text right edge = 381.5 |
| `AVAIL_W` | **327.5 pt** | 420 − 54 − 38.5 |
| `AVAIL_H` | **484.2 pt** | 595.3 − 53.6 − 57.5 |
| `CHORD_GAP` | 12 pt | min gap between lyric end and chord start |
| author indent (originals) | 10.5 mm | left-indented author line x≈84 pt |
| line pitch | **1.125 × font size** | 16 pt body → 18 pt pitch, `lineRule="exact"` |
| body | **16 pt** Arial | over-long single lines shrink 0.5 pt steps, min 8 |
| page base shrink | min **9 pt** (`MIN_PAGE`) | whole page shrinks before any line is lost |
| title | **18 pt bold** (a few 16 in originals; per-hymn `title_size`) | left-aligned; wrap avoided, shrink instead (`fit_title_size`, min 14) |
| chords | **bold, right-aligned** at end of the line they play on | tab stop at the right edge |
| CAPO | 12 pt bold, right-aligned, above the chord column | |
| form line | 14 pt italic, right-aligned in the chord column | |
| author | new books (`author_right: true`): 16 pt italic, right column, **directly above the form**; originals: left-indented x≈84 | |
| prose notes (`note_pt`/`note_de`) | 12 pt, left-aligned, wrapped, below the form | PT note → PT page, DE note → DE page, both stacked on musicians |

**A line's height is the paragraph's pitch, not the text size**: a 14 pt
form line in a 16 pt paragraph takes **18 pt** of height. Header height must
be measured from the *actual spec list* (`spec_lines`: wrap count at the
text's size × the paragraph's pitch). A fixed estimate (old
`header_points`) under-counts and produces phantom blank pages.

**Fit arithmetic** — a hymn fits one page iff
`n_lines × size × 1.125 + header_pts ≤ AVAIL_H − FIT_SAFETY`,
with `FIT_SAFETY = 2 pt` (the Pages round-trip steals sub-point slack;
sizing to the exact limit overflows the last line onto a blank page).
Worked example: 48 lines + header needs ≥ 542 pt → hymn 36 *cannot* fit one
A5 page even at 9 pt; it must flow.

## 4. Booklet layout rules (do not "optimize" away)

**Singers** (translated + PT):
- DE page **left (verso)**, PT page **right (recto)**; hymns start on even
  positions; front matter pads for it. Book options: `front_title`
  (one centered 18 pt front page), `back_blanks: n`.
- PT/DE must align **line-for-line across the spread**: same line count,
  same stanza breaks (blank line = break), same vertical start, same base
  size on both pages. Master data is line-paired.
- A PT stanza-break line is **blank on both sides** (grid is the PT's).
- Repeat bars on the PT page (`bars`); a new book may carry `bars_de` for
  the DE page.
- Blank pages are **intentional** for double-sided binding — never
  auto-remove.

**Musicians** (PT + chords):
- **No page flipping while playing**: page breaks only between verse units.
- Title `N. TITLE` with the **key** bold right-aligned on the title line.
  Original quirks kept: key displaced to own left-aligned 16 pt line
  (hymn 50), key riding a wrapped title line (hymn 24).
- New books use ready-made `label` (+ period for numbered: `16. A MINHA MÃE
  …`), so `(2x)`-style annotations survive; the label-less fallback builds
  `N. TITLE`.
- Short hymn → `blank_after` pages. >2-page hymns are reported (M1: fold-out
  taped in by hand; still a manual step).

**Repeat bars (both books):** a vertical 2 pt black bar left of the marked
lines means *sing those lines again* (bar over a verse = whole verse; part
of a verse = that part; small+long = part then whole). Rendered as a
**paragraph left border** `w:pBdr left sz=16` (2 pt) — survives the Pages
round-trip — at **fixed x = 47**, hugging lines `start..end` exactly.
The verifier compares bars by *lines covered*, not x. Limitations: **nested
bars** (inner bar inside outer's lines) can't render — one bar per line,
outer only; adjacent same-column bars draw as one continuous bar. Both are
reported as master issues.

**Section pages** (`book.sections`): 24 pt bold, centered, vertically
centered, inserted before the first hymn with that `section` id (both
booklets). A line too wide for A5 at 24 pt shrinks to ≥ 16 pt. Centering
spacer is **blank lines**, never `space_before` (see §6).

## 5. Master JSON (source of truth) — schema & conventions

Full annotated schema: `README.md` §5. Conventions that matter:

- `hymns[].singers` / `.musicians` may be `null`; renderer skips.
- Singers unit: `{de: [..], pt: [..], bars?, bars_de?, top_offset?}` —
  **de/pt counts must match**; renderer validates.
- Musicians unit: `{lines: [{text, chord, h}], bars?, top_offset?}`;
  `blank_after` per hymn.
- `bars`: `[{x, start, end}]` line-index ranges, inclusive; `x` kept
  verbatim from source for reference, render column is normalized.
- `top_offset`: how far (18 pt steps) the author pushed the page's first
  text line down — reproduced with blank spacer lines.
- `label` / `label_singers` / `label_de`: ready-made page titles (new
  books). Without them: singers `N TITLE`, musicians `N. TITLE`.
- `note_pt` / `note_de`: prose notes from the source meta zone (hymn 17's
  long bilingual instruction, OFERECIMENTO's usage note, …).
- Books without target-language titles (Cruzeiro): `title_de`/`label_de`
  empty → DE page reuses the PT label.
- `book`: `{id, title, pair, front_title?, back_blanks?, author_right?,
  sections?: [{id, lines}]}`; `hymns[].section` selects the section page.
- German chord names as printed: `Cis-m`, `Fis-m`, `Hm`, `HØ`, `Hø`, …

## 6. DOCX → Pages: the quirks that cost time (all verified)

1. **Exact line spacing only.** Multiple-based spacing renders ~20.2 pt per
   16 pt line in Pages and overflows pages. Emit per-paragraph
   `w:spacing w:lineRule="exact"` at 1.125 × size.
2. **`space_before` is dropped at the top of a page** (first page AND
   page-break-before paragraphs). Vertical centering = blank spacer lines.
3. **Sub-point overflow:** a page sized to the exact vertical limit
   overflows its last line to a blank page → keep `FIT_SAFETY = 2 pt`.
4. **Pages 15.4 specifics:** app id `com.apple.Pages` (old 14.5 bundle
   `com.apple.iWork.Pages` deleted; leftover containers inert). Export must
   use **`as Pages 09`** (sdef enumerator) — plain `as Pages` fails
   −1728 "cannot read every page". `as PDF` works normally.
5. **Pages is sandboxed** and can't open repo files → `pages_convert.py`
   stages each DOCX into an approved temp dir, converts, moves
   `.pages`/PDF back.
6. Text extraction from rendered PDFs: paragraph marks show up as
   trailing `\t` spans at the right tab (a 16 pt paragraph mark at a tab
   stop can confuse span dumps — read baselines, not y0 of every span).
7. The round-trip is otherwise faithful: Arial TTF metrics via
   `fitz.Font` predict wrapping; bold/right-align/italic/tab stops/borders
   all survive.

## 7. Extracting a new hymnal from a PDF (Cruzeiro model)

Cruzeiro was an **A4 score, not a booklet** — each page = one reading
stream (left column top→bottom, then right, split at x≈300). The extractor
(`extract_cruzeiro.py`) is a per-hymn state machine over that stream:
header → meta zone → lyrics. Transferable lessons:

- **Chords sit one pitch above their text line** (y ≈ 12.7 pt for 15–16 pt
  text). Detect a "chord row" by size/word pattern, merge same-y rows per
  column (< 4 pt), then bind each chord row to the next lyric line in the
  **same column** within 2.4 × pitch.
- **Language phase machine** (PT→DE switch per hymn): marker-word switch
  with a `de_strong()` tie-break, a 3-firing lookahead rule, a
  refrain-repeat guard; PT_WORDS = `e/em/do/sou/quem` + others; `_words()`
  skips hyphen fragments; `(2x)`-style standalone annotations get their own
  rule. Zero false positives across 134 hymns.
- **Pairing model:** zip the DE *content* sequence against the PT *content*
  sequence (strip break lines, 1:1 in order); the PT sequence is the grid.
  Positional pairing exists only as a count-mismatch fallback (never fires
  when curated) and always raises a QA note.
- **Curation belongs in explicit tables**, keyed `(section, number)`, each
  entry page-verified against the source: `DE_WRAP_MERGE` (DE line printed
  as two physical lines → join into the first), `DE_NO_MERGE`,
  `DE_OFFSET` (DE translation starts at PT group N), `DE_GAP_AFTER` (DE
  omits a PT line), `DE_VIVAS_TAIL` (DE-only closing line),
  `DE_REPRINT_MOVE` (a PT refrain reprinted at the DE head is moved so
  pairing and bar-mirroring stay clean).
- Title/label handling: trailing parenthetical on a header or its
  continuation is an **annotation** (`(2x)`, `(de pé)`), folded into the
  label — repetition counts ride the label, language notes ride the
  singers label only. `(Hino N)` ref lines arriving *after* the title fold
  into unnumbered-entry labels.
- QA discipline: every run prints notes (`positional pairing`, `bar covers
  …`, `header while hymn open`, …); the census (hymn count, note count,
  pairing fallbacks) must match the previous run after every change.
- **Keep the source verbatim** (typos, mid-line German hyphens like
  `Ich bit-te`); record deviations in `README.md` §10-style findings
  instead of silently "fixing" them.

## 8. Verification workflow (no originals to diff for new books)

- **Extract round-trip:** re-extract, diff the master; census must be
  stable (134 entries / 94 notes / 0 positional fallbacks for Cruzeiro).
- **Page census:** every page of the rendered PDF must be accounted for —
  front matter, 1 hymn × (1 or 2) pages, section pages, continuation pages,
  back blanks. Script pattern: first-line match against the label set
  (with `startswith(first[:18])` for shrunk titles) flags continuations;
  empty pages flag blanks.
- **Spread alignment:** dump y-positions of both pages of a spread;
  baselines must coincide line-for-line.
- **Bars:** `page.get_drawings()` → vertical strokes; check x=47 and that
  top/bottom hug the intended lines.
- **Regression discipline:** after any renderer change, re-render the
  committed books and diff **size signatures** (per-page Counter of rounded
  span sizes) against `pipeline/out/` PDFs. Accept: 0 diffs (singers) or a
  single harmless reflow (musicians p50: one line 14→13.5 pt after the
  header-height fix). Anything else is a regression.
- **Manual page dumps** (`fitz` dict, y-sorted lines) are the reliable
  check; `get_text("text")` line order is not.
- Spot-render PNGs (`page.get_pixmap(dpi≈110–200)`) for the odd ones.
- Debug extractor state per page: `ec.page_rows(doc, pno-1)` +
  `ec.is_chord_row` per row dumps one source page.

## 9. Current status & what's open

- **M1 (Fluente Luz):** done; regenerated output page-identical (singers
  68/68, musicians 63/64 with the one diff being a *typo in the original*).
- **M2 (Cruzeiro):** done and committed (extractor `4503df0`+`068d662`,
  master `27e3faf`, renderer `6632d36`, docs `bb7bce8`). Booklets in
  `pipeline/out/` (278 pp singers / 138 pp musicians), mechanically
  verified. **Human proof-reading is open — checklist in `AGENTS.md`.**
- **M3 translation:** prompt direction agreed (line-for-line contract,
  fidelity hierarchy, ban list, glossary, few-shot, ~40 % length bound);
  15-hymn queue from M1 (19, 21, 24, 27, 29, 32, 33, 37, 41, 45, 47, 49,
  51, 54, 59). Cruzeiro needs no translation (DE in the source).
- **Open decisions:** overflow hymns 36/64/div-5 (continuation page vs
  fold-out); PT-title-on-DE-page; `(Nx)` routing to singers label only;
  nested-bar limitation; M1 musicians fold-out still manual; physical test
  print of a few spreads (binding margins, chord-on-line alignment).
- **Known source facts** (Cruzeiro): 134 entries (2 intro duplicates of
  hymns 29/30 kept as printed; gaps at 7/14/25 — 25 reprinted as
  OFERECIMENTO in *hinos novos*; MARCHINHA = title-only instrumental
  spread); book-level author only, no per-hymn keys/capo/author; front
  matter (title, author, version 3.6, "Von Mirko Danihel", luabranca.eu,
  17.09.2023).

## 10. Reproducible commands

```bash
# extract (Cruzeiro; expect stable census in last line)
python3 pipeline/scripts/extract_cruzeiro.py \
  "pipeline/data/sources/Hymnarium_Mestre Irineu_Cruzeiro_Deutsch_PT.pdf" \
  pipeline/data/santo-cruzeiro.master.json

# render all books (masters → DOCX)
python3 pipeline/scripts/render_booklets.py pipeline/data/santo-cruzeiro.master.json tmp/cz_render
python3 pipeline/scripts/render_booklets.py pipeline/data/fluente-luz-universal.master.json pipeline/out
python3 pipeline/scripts/render_booklets.py pipeline/data/test-caminho.master.json pipeline/out

# convert DOCX → .pages + .pdf (Pages 15.4, staged through temp)
python3 pipeline/scripts/pages_convert.py pipeline/out/santo-cruzeiro_singers.docx pipeline/out/santo-cruzeiro_musicians.docx

# verify: page census / first-line dump (see §8 for the patterns)
python3 -c "import fitz; d=fitz.open('pipeline/out/santo-cruzeiro_singers.pdf'); print(len(d))"
```
