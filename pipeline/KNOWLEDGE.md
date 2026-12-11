# Booklet pipeline — accumulated knowledge

Everything learned building the Fluente Luz Universal (M1), test-caminho,
Santo Cruzeiro (M2) and Ausgewählte Hymnen (first `typography: "fixed"`
book) booklets. Read `README.md` for the user-facing spec and
milestones; this file is the *how* — the hard-won mechanics, numbers,
and pitfalls that make a future session productive on day one.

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
| margins | left 54 / right 38.5 / top 53.6 / bottom 57.5 | text right edge = 381.5; **measured** chord/line right edge in the rendered PDFs = 385.5 (right tab stop, pass 4) |
| `AVAIL_W` | **327.5 pt** | 420 − 54 − 38.5 |
| `AVAIL_H` | **484.2 pt** | 595.3 − 53.6 − 57.5 |
| `CHORD_GAP` | 12 pt | min gap between lyric end and chord start |
| author indent (originals) | 10.5 mm | left-indented author line x≈84 pt |
| line pitch | **1.125 × font size** | 16 pt body → 18 pt pitch, `lineRule="exact"` |
| chords | **bold, right-aligned** at end of the line they play on, **always the verse line's size** (text + chord shrink together in 0.5 pt steps when the line is too wide) | tab stop at the right edge |

### Typography — house style vs. legacy (user correction 2026-12-11)

The older "shrink everything down to 8/9 pt" rule was a miscalculation.
**House style for new books** (`book.typography: "fixed"`, set on every new
master from now on):

| element | size |
|---|---|
| titles | **18 pt bold, constant** — a too-long title *wraps* (naturally), it is never shrunk |
| verses | **16 pt**, reduced to **15 pt at most** when a hymn must fit the page ("I sometimes reduce verses to 15 pt to fit") |
| CAPO / form (marcha/waltz/mazurka) / dedication (author line) / notes | **10 pt** |

**Chords follow the verse line's size** — never a fixed size. The line
shrinks as a unit (text + chord), which is the user's "reduce the line of
text by a point to balance it".

**Title top margin (fixed books only, user rule 2026-12-11):** fixed
books prepend one empty **27 pt** line before the hymn title — the
title's own height (18 pt) **plus half its size (9 pt)**; its 30.375 pt
pitch (PITCH 1.125) is the top margin. The TOC heading gets the same
margin. Never `space_before` for this (§6: Pages drops it at page tops).

**Title-only header (fixed books, user 2026-12-11):** a hymn whose first
page has *no* author, form, capo or note would sit flush under the
title — the renderer inserts one empty verse-sized line between the
title and the first line (`title_only` in both renderers, gated on
`fixed`). Measured (Ausgewählte Hymnen hymn 10 ORAÇÃO, singers p25 /
musicians p13): title y = 30.3, first line "Senhor," y = 68.5; DE/PT
bottoms stay aligned at y = 428.5.

**Where the title actually lands (measured 2026-12-11).** In books with a
`front_image` cover, Pages renders the *body* pages **without** the 53.6 pt
top margin — the first body line sits at y≈0 (already true in the very
first cover render, before this spacer existed). The legacy books — no
cover — honor the margin (first hymn title at y≈53.5). The zero-margin
cover section (`add_cover_page`) is the prime suspect (the DOCX body
section still carries top = 1072 twips; Pages drops it) — fixed
typography and the cover are confounded in the current data, so it is not
proven. Measured (Ausgewählte Hymnen census, 2026-12-11, after the 27 pt
spacer): every body page's first line — hymn titles **and** the TOC
heading — sits at **y = 30.26 pt**. For a fixed book *without* a cover
(the upcoming Cruzeiro re-render) the *estimate* is ≈53.6 + 30.4 ≈
84 pt (normal margin + spacer pitch) — an estimate, not a measurement;
check the census first-line-y after re-rendering and decide whether the
spacer should be cover-only (AGENTS.md todo 1).

**Chord-line fit** (`fit_line_size`, musicians booklets): lyric + chord
must fit `AVAIL_W`. Fixed books keep `CHORD_GAP` **absolute** (12 pt):
`size = (AVAIL_W − 12 pt) / (w_text + w_chord)` per point of font. The
*legacy* formula adds the 12 pt gap to the **per-point** width, inflating
it 12× at 12 pt font — a line that really fits at 15 pt ("Louvai-o e
exaltai-o para todo o sempre  D7/Gm") was shrunk to 9.5 pt, whole chord
pages landing at 8.5–11 pt. The original books are typeset that way, so
legacy keeps the inflated gap verbatim (the `fixed` flag threads
`verse_specs → fit_line_size`; legacy `document.xml` verified
byte-identical after the fix).

**Legacy books keep the originals' sizes verbatim** (`typography` absent —
the renderer default): per-hymn `title_size` 18/16 extracted from the
source PDF, author 16 pt italic (left-indented x≈84, or right column with
`author_right: true`, directly above the form), form 14 pt italic,
CAPO 12 pt bold, notes 12 pt, single over-long lines shrink in 0.5 pt
steps to min 8 pt, and the whole page base may drop to min 9 pt
(`MIN_PAGE`) — this is how the original books were typeset, reproduced
faithfully. Do not apply the fixed sizes to fluente-luz / santo-cruzeiro
masters without a user decision (re-rendering Cruzeiro in fixed
typography is an open todo — AGENTS.md).

**A line's height is the paragraph's pitch, not the text size**: in legacy
mode a 14 pt form line sits in a 16 pt paragraph (18 pt pitch); in fixed
mode the paragraph takes the 10 pt size. Header height must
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
  (one centered 18 pt front page), `back_blanks: n` (honored by **both**
  booklets), `front_image` (see below).
- PT/DE must align **line-for-line across the spread**: same line count,
  same stanza breaks (blank line = break), same vertical start, same base
  size on both pages. Master data is line-paired. **Meta lines count
  too**: a per-hymn form line must appear on *both* sides — translated on
  the DE side (`singers.form_de` / `form_de_raw`) — or the whole column
  shifts one line (Excelência, 2026-12-11: "Marcha" on the PT side only
  desynchronized the spread).
- A PT stanza-break line is **blank on both sides** (grid is the PT's).
- **Multi-page hymns keep DE left / PT right until the hymn ends** (user
  rule 2026-12-11): a hymn that overflows must continue as *paired
  spreads* (DE₁/PT₁, then DE₂/PT₂ …), not as all-DE pages followed by
  all-PT pages. The current renderer flows DE first, then PT — a known
  deviation, open todo for the Cruzeiro re-render (hymns 36/64/div 5).
- Repeat bars on the PT page (`bars`); a new book may carry `bars_de` for
  the DE page.
- Blank pages are **intentional** for double-sided binding — **never
  auto-remove** (user rule 2026-12-11: empty pages found in a source or
  produced by the layout are kept in the booklet, because they are what
  make the out-language / in-language alignment work).
- **`front_image`** book option: page 1 is the image, scaled to full width,
  **never stretched or cropped**; the remaining page area is filled with
  `fill: "white"` (default) or `"blur"` (a full-bleed blurred echo of the
  artwork), the artwork is `align: "bottom"` (default) or `"center"`, and
  `text: [...]` overlays bold-white centered lines near the top. The
  zero-margin cover section break is embedded in the image paragraph's
  `pPr` (a separate break paragraph overflows the exact-height page).
  The image's white border is auto-trimmed. `ausgew.png` (hummingbird
  cover) chose white/center after a 4-variant visual test (centered
   vertically + horizontally, user rule 2026-12-11).
- **TOC** (book option `toc: true`; singers booklet only —
  `render_musicians` ignores it): a two-page spread after the front
  matter, before the first hymn — DE page left, heading
  "INHALTSVERZEICHNIS", PT page right, heading "ÍNDICE"; one line per
  hymn, `N TITLE` (the DE page carries `title_de` where the book has
  one). Same pairing as a hymn spread, so the DE/PT alignment holds by
  construction; 18 pt bold heading, 16 pt lines (fixed typography). It
  consumes **2 pages** — even, so it never shifts the page-balance
  parity.
- **Numbering** (book option `numbering: "sequential"`; default
  "source"): the leading number token of the label ("17 ", "20b.") is
  stripped and the 1-based booklet position prepended — "N TITLE"
  (singers), "N. TITLE" (musicians). The master's `number` stays the
  internal id (anchors, refs). Ausgewählte Hymnen renumbers 1–10
  (user rule 2026-12-11); the TOC lists the same numbers.

### The small author line: name vs. dedication (user rule 2026-12-11)

The small line under the title (10 pt in fixed books) is a **dedication
only when the source prints one** — `of. Name`, `ofertado a …`, or
similar (DE: `gew. Name`). If the source prints a **bare name** (as
Sammelmappe2 does: "Cristina Tati", "Pd Alfredo", …), it stays bare —
**never add `of.`/`gew.`**. The German side of a bare name carries the
same proper noun (names don't translate). A **book-level author** — the
person who wrote/compiled the whole hymnal (Santo Cruzeiro: Mestre
Raimundo Irineu Serra) — is **not** a per-hymn dedication and must not
be rendered on the hymn pages. (The old Cruzeiro extractor stamped
"of. Mestre Irineu Serra" / "gew. Meister Raimundo Irineu Serra" on all
134 hymns; removed 2026-12-11 — the committed legacy output still
carries it until the fixed re-render, todo 1 in `AGENTS.md`.)

### Page balance — the even/odd page math (how to set it up)

**Why it exists.** A folded/ring-bound booklet is read as *spreads*:
spread 1 = p1 (right) + p2 (left), spread 2 = p3 (right) + p4 (left),
spread *k* = p(2k−1) right + p(2k) left. House rule: **DE left (verso),
PT right (recto)**. The renderer always emits a hymn's DE page first and
its PT page right after it, so the DE page must land on an **even** page
number — that is the whole balance problem.

**The one arithmetic rule: everything before the first hymn must add up
to an ODD number of pages** (1, 3, 5 …). After that, balance is
self-preserving, because:

- every hymn consumes exactly **2 pages** (one DE + one PT — even when a
  hymn overflows: DE₁ DE₂ PT₁ PT₂ is still even), so hymns never shift
  the parity of the next hymn;
- the knobs that *can* shift it are the single-page front matter:
  `front_image` = 1, `front_title` = 1, `front_blanks: n` = n;
  **section pages also consume 1 each and invert the parity of every
  hymn after them** (see "known deviation" below).

**There is no auto-padding in the renderer** — it emits hymns on
whatever page the front matter ends at. The *master* does the
arithmetic; `front_blanks` / `back_blanks` are the tuning knobs. A wrong
count is not fatal but is visible in one census pass: the first hymn
whose DE page is on an *odd* number is where the spreads start coming
out PT-left / DE-right.

**Back matter:** the total page count should be **even**, so the
booklet ends on a verso (left page) — the final spread is then
"last content | blank" and the back of the booklet closes clean.
`back_blanks: n` pads the remainder. (Double-sided printing would pad
an odd final page with a blank anyway, but a ring-bound booklet should
close on a pair.) Note that books whose front matter comes from the
*design template* (cover/TOC — not generated by the pipeline, e.g.
fluente-luz) must count the template's pages in the same arithmetic:
(template front pages + pipeline front pages) must be odd.

**Worked example (Ausgewählte Hymnen, updated 2026-12-11).** The
source's white after the front is the **back of the cover** (page 2,
white by construction — always exists, costs nothing) plus **one source
blank** (user model, confirmed 2026-12-11) → `front_blanks: 2`.
Pipeline: `front_image` (1) + `front_blanks: 2` = 3, then the TOC
spread (`toc: true`, 2 pages — even, no parity shift) = **5 front
pages (odd)** → first hymn's DE page is p6 (even) ✓ → 10 hymns × 2 =
20 → p6…p25 → `back_blanks: 1` → **total 26 (even)** ✓. Musicians
book: no TOC — same 3 front pages + 10 hymn pages + 1 = **14
(even)**; it has no DE/PT constraint.

**Verification (one command, from the census, §8):** the first hymn's
DE page is even, each hymn occupies (even, odd), total is even. The
spread-alignment dump (y-positions of both pages) then confirms
line-for-line alignment inside the spreads.

**Known deviation — section pages invert following hymns.** In the
committed Santo Cruzeiro singers book the section pages (p234 HINOS
NOVOS, p265 DIVERSÕES) are single pages, so every hymn *after* a
section page comes out DE-right / PT-left (e.g. p235 DE / p236 PT),
while the front of the book is DE-left / PT-right. The cross-spread
line alignment still works (the languages still face each other); only
the side convention flips. Fix options if the user wants consistency:
make section pages two pages (title + blank) so parity survives, or
insert a compensating blank before each section (changes the committed
278 pp census — open item in `AGENTS.md`).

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
of a verse = that part; small+long = part then whole). Two columns exist:
- **Outer column** (`bars`): **paragraph left border** `w:pBdr left
  sz=16` (2 pt) — survives the Pages round-trip — at **fixed x = 47**,
  hugging lines `start..end` exactly. The one exception: a line that
  *closes a range whose next range starts immediately* is drawn as the
  same anchored image, 5 pt shorter (the gap, below), at
  `OUTER_BAR_X = 45.5` (renders x 46.0–48.0).
  **Border geometry gotcha (pixel-verified 864 dpi, 2026-12-11):** the
  2 pt border stroke is CENTERED at x = 47.0, i.e. visually spans
  **46.0–48.0** — `get_drawings()` reports the line's center x, so an
  anchored image at 47.0–49.0 sits 1 pt off and reads as a *doubled,
  offset* bar (the user's "two bars slightly offset" on REI DA
  FLORESTA's first bar). The gap image must therefore use posOffset
  45.5 (+0.5 rule) to coincide exactly.
- **Inner column** (`bars_in`, the source's second bar inside the outer
  group — hymns 18 and 33 of Sammelmappe2): an **anchored DrawingML
  image** — a 2 pt-wide black PNG, `wp:anchor` with
  `positionH relativeFrom="page"` (posOffset 49.5 pt → renders at
  x = 50.0–52.0, the +0.5 pt offset), `positionV relativeFrom=
  "paragraph"` offset 0 (tops align with the line box to the 0.1 pt),
  `wrapNone`, one run per marked line, height = the line's pitch. The
  x is chosen for **equal gaps**: outer bar right edge 48.0 → inner
  left 50.0 (2.0 pt) and inner right 52.0 → text x0 = 54.0 (2.0 pt)
  (user 2026-12-11: "same distance between text and inner bars as
  between inner and outer bars"; the earlier 51.5–53.5 left only
  0.5 pt to the text). Measured in the rendered PDFs (singers
  p9/p11, musicians p5/p6): 8 and 4 inner-bar images, tops
  coinciding with the expected line y's.
**Gaps between adjacent same-column bars** (`BAR_GAP = 5.0` pt, user
2026-12-11): `_gapped_ends(ranges)` returns the line index that closes
a range when the next range starts at `end + 1`; that line's bar is the
anchored image with height `pitch − BAR_GAP`, so the two bars read as
two short bars with a visible gap instead of one continuous bar. The
source prints the gap: Sammelmappe2 p5 (hymn 33 inner) and p9 (hymn 69
outer) ≈ 7 pt at ≈ 23 pt line pitch; Fluente Luz p27 (AMOR) 3.0 pt,
p31 (ESPIRITO SANTO) and p55 (GUIAI) 7.7 pt, p13 (CALMA) separate
strokes. Applies to both columns, all books — the legacy Fluente Luz
booklets were re-rendered with the gaps (user-approved 2026-12-11;
singers p22/24/26/50/52, musicians p4/11/12/13/41/43, gap images 13 pt
= pitch − 5, measured). Groups separated by an unbarred line (hymn 18,
Excelência) are *not* adjacent → `_gapped_ends` yields nothing → the
bar stays continuous, as before.
The verifier compares bars by *lines covered*, not x. **Why an image:**
Pages 15.4's DOCX import drops every second-column trick — run-level
`w:bdr`, DrawingML anchored text boxes, VML `v:line`, and tables
(anchored to the page bottom, reordered across page breaks; POCs in
`tmp/bars/`: bordertest, boxtest, tbltest, geo1–3, bt3–6) — while
paragraph borders and *anchored images* both survive. The image part is
shared per document (one 4×72 px PNG, `_bar_rid`); `docPr` names
`outerbar`/`innerbar` mark the column.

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
- `book`: `{id, title, pair, front_title?, front_image?, back_blanks?,
  author_right?, typography?, sections?: [{id, lines}]}`;
  `hymns[].section` selects the section page. `typography: "fixed"` =
  house style (18/16→15/10, see §3); absent = legacy original sizes.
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

### Sammelmappe2 model (one page per hymn, `extract_sammelmappe.py`)

A simpler source: each page holds one hymn — header row ("N. TITLE" with
the key as a separate right span at the same y), an author row hugging the
header (y < 55; may carry "(Am capo 2)"), then lyrics with the chord in a
**right chord column (x ≥ 190)**. Transferable mechanics:

- **Raw PDF rows are not lines.** A chord can be split across line objects
  at the same y ("Am /" + "E"), and a lyric can carry an inline chord.
  Merge rows within **y-tolerance 2 pt** into logical lines; the left part
  (x < 190) is text, the right part is the chord; split an inline trailing
  chord at the **leftmost** whitespace run before a full chord-to-end
  suffix (a greedy prefix peels "D" off "G / D").
- A **lone chord row** (chord in either column, no text) binds to the end
  of the *previous* lyric line (user decision, hymn 17 "D7/Gm").
- **Stanza breaks** = y-gap between consecutive lyric lines > **1.6 × the
  median pitch** (pitch = median of all gaps; breaks measured 28.5–48.9 pt
  vs 16.3 pt pitch).
- Decorative "♥" and the Wingdings private-use glyph `\uf052` are filtered.
- **No DE in the source** → the German text is a *translation pass*
  (`DE_TEXT` table in the extractor, M3 direction: line-for-line, PT
  wording first, refrains identical, DE ≤ ~40 % longer than the PT line,
  sacred names kept) and the German **titles** the `DE_TITLES` table
  (source number → title; `make_master` threads it to `title_de`/
  `label_de`, the renderer renumbers, the TOC DE column reads
  `title_de` — no renderer change). Both tables follow the workflow:
  agent drafts, **user approves each entry**, then it is baked in —
  the renderer never guesses a title or a line (AGENTS.md rule
  2026-12-11). Every new PT-only book follows this pattern.

## 8. Verification workflow (no originals to diff for new books)

- **Extract round-trip:** re-extract, diff the master; census must be
  stable (134 entries / 94 notes / 0 positional fallbacks for Cruzeiro).
- **Page census:** every page of the rendered PDF must be accounted for —
  front matter, 1 hymn × (1 or 2) pages, section pages, continuation pages,
  back blanks. Script pattern: first-line match against the label set
  (with `startswith(first[:18])` for shrunk titles) flags continuations;
  empty pages flag blanks.
- **Spread alignment:** dump y-positions of both pages of a spread;
  baselines must coincide line-for-line. **Wrapped titles
  (user 2026-12-11):** fixed-book titles are 18 pt constant and
  *wrap, never shrink* — the user accepts wrapping **as long as the
  verses align**. The renderer therefore compensates: it predicts
  each side's title line count with `wrap_text(label, 18)` (measured
  match on all 10 titles) and pads the shorter side with empty
  18 pt title lines right after its title, so the whole header —
  author, form, every verse — still faces across the spread.
  Ausgewählte Hymnen hymns 1, 7, 10 (DE titles
  "LOBSANG DES PROPHETEN DANIEL", "DAS SCHWERT DES HEILIGEN MICHAEL",
  "GEBET DES HEILIGEN FRANZISKUS" exceed the 327.5 pt AVAIL_W at
  18 pt) get one empty PT title line. Measured after the fix: all 10
  spreads line-for-line aligned from the author line down; hymn 10
  base size unchanged (16 pt, pitch 18.0); DE/PT bottoms equal
  (316.0 / 316.0 / 448.8). Legacy books are untouched (their titles
  shrink to fit).
- **Bars:** `page.get_drawings()` → vertical strokes (border column; the
  reported x is the stroke's *center*, 47.0 = visual 46.0–48.0);
  `page.get_images(full=True)` + `get_image_rects` → anchored bar images
  (inner column 50.0–52.0, gapped outer images 46.0–48.0); check tops/
  bottoms hug the intended line y's and gap lines are pitch − 5. For
  sub-point column geometry use the **pixel run-scan**:
  `page.get_pixmap(matrix=fitz.Matrix(12, 12), clip=Rect(...))` (12× =
  864 dpi), then read the dark-run extents per row — that is the ground
  truth for what is printed (how the 1 pt off-center doubled bar was
  caught, pass 4).
- **Regression discipline:** after any renderer change, re-render the
  committed books and diff **size signatures** (per-page Counter of rounded
  span sizes) against `pipeline/out/` PDFs. Accept: 0 diffs, a single
  harmless reflow, or the *known, user-approved* change set (e.g. the
  2026-12-11 bar-gap re-render of Fluente Luz: singers p22/24/26/50/52,
  musicians p4/11/12/13/41/43). Anything else is a regression.
- **Pages conversion is deterministic per session, not across
  sessions** (measured 2026-12-11): the same DOCX converted twice in a
  row gives identical PDFs, but a conversion in a *later* session can
  shift right-aligned chord x's by ~1–1.5 pt (font-width rounding). To
  attribute a diff to code, compare **old-renderer vs new-renderer
  output from the same session** — never a fresh render against last
  session's on-disk PDFs. A DOCX-level diff (unzip, compare
  `word/document.xml` runs) isolates renderer changes exactly,
  independent of Pages.
- **Manual page dumps** (`fitz` dict, y-sorted lines) are the reliable
  check; `get_text("text")` line order is not.
- Spot-render PNGs (`page.get_pixmap(dpi≈110–200)`) for the odd ones.
- Debug extractor state per page: `ec.page_rows(doc, pno-1)` +
  `ec.is_chord_row` per row dumps one source page.

## 9. Current status & what's open

- **M1 (Fluente Luz):** done; regenerated output page-identical (singers
  68/68, musicians 63/64 with the one diff being a *typo in the original*).
  2026-12-11 (pass 3, user-approved): the adjacent-bar gap rule changed
  the committed output where the master carries adjacent bar ranges —
  singers p22/24/26/50/52, musicians p4/11/12/13/41/43 (hymns
  4/10/12/39/44); the source prints the gap there (measured 3.0–7.7 pt).
- **M2 (Cruzeiro):** done and committed (extractor `4503df0`+`068d662`,
  master `27e3faf`, renderer `6632d36`, docs `bb7bce8`). Booklets in
  `pipeline/out/` (278 pp singers / 138 pp musicians), mechanically
  verified. **Human proof-reading is open — checklist in `AGENTS.md`.**
- **Ausgewählte Hymnen (2026-12-11, updated same day):** 10 hymns —
  9 from Sammelmappe2.pdf (PT + chords, no DE in the source → DE
  translated in the M3 direction, in the extractor's `DE_TEXT` table) +
  1 hand-transcribed (`MANUAL_HYMNS`: "Excelência", from a user
  screenshot, merged after source hymn 33). First book to use the new
  house features: `front_image` (ausgew.png, white fill, centered),
  `typography: "fixed"`, `numbering: "sequential"` (titles 1–10, source
  numbers kept as internal ids) and `toc: true` (singers only).
  Booklets in `pipeline/out/` (singers 26 pp / musicians 14 pp).
  Same-day passes 2–5 (all verified from the rendered PDFs, full log in
  `AGENTS.md`): two-column repeat bars + 5 pt gaps between adjacent
  bars (all books); ORAÇÃO title-only header blank; bar-column geometry
  fix (border center-x gotcha; inner bars at equal 2.0 pt gaps,
  50.0–52.0); German hymn titles (`DE_TITLES`, user-approved: LOBSANG,
  Michael) with wrap compensation so the verses still align.
  **Open todos (AGENTS.md):** proof-read both booklets (Excelência's
  German is mine — flagged), musicians booklet review with the user;
  re-render Cruzeiro in fixed typography; multi-page paired-spread
  flow; configurable translation languages.
- **M3 translation:** prompt direction agreed (line-for-line contract,
  fidelity hierarchy, ban list, glossary, few-shot, ~40 % length bound);
  15-hymn queue from M1 (19, 21, 24, 27, 29, 32, 33, 37, 41, 45, 47, 49,
  51, 54, 59). Cruzeiro needs no translation (DE in the source).
  **Input/output languages for translation should become
  configurable/detectable** (currently PT→DE is hard-wired into prompts
  and extractors) — todo.
- **Open decisions:** overflow hymns 36/64/div-5 (continuation page vs
  fold-out; and the new paired-spread DE-left/PT-right flow rule);
  PT-title-on-DE-page; `(Nx)` routing to singers label only; M1
  musicians fold-out still manual; physical test print of a few spreads
  (binding margins, chord-on-line alignment). (The nested-bar
  limitation is resolved — two columns since 2026-12-11.)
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
python3 pipeline/scripts/render_booklets.py pipeline/data/ausgewaelte-hymnen.master.json pipeline/out

# extract (Ausgewählte Hymnen; DE_TEXT table carries the translation)
python3 pipeline/scripts/extract_sammelmappe.py \
  pipeline/data/sources/Sammelmappe2.pdf pipeline/data/ausgewaelte-hymnen.master.json

# convert DOCX → .pages + .pdf (Pages 15.4, staged through temp)
python3 pipeline/scripts/pages_convert.py pipeline/out/santo-cruzeiro_singers.docx pipeline/out/santo-cruzeiro_musicians.docx

# verify: page census / first-line dump (see §8 for the patterns)
python3 -c "import fitz; d=fitz.open('pipeline/out/santo-cruzeiro_singers.pdf'); print(len(d))"
```
