# Booklet Production Pipeline — Research & Format Spec

Goal: take Portuguese hymn text (input: PDF / DOCX / plain text), translate it
(German or English, parameterized), and produce print-ready A5 double-sided
booklets as `.pages` files (plus PDF) for two booklet types.

Booklets are **ring-bound**. The pipeline must respect binding margins and
keep translated (DE/EN) pages aligned with the Portuguese pages for binding.

---

## 0. Reproducing the pipeline from a fresh clone

- **Platform: macOS with Apple Pages 15.4.** The extract → render
  (DOCX) → verify chain is pure Python and platform-neutral, but the
  final DOCX → `.pages`/PDF conversion (`pages_convert.py`) drives
  Pages via AppleScript — on other platforms you stop at the DOCX
  (and the standing suite's PDF checks, which read the converted
  output). Big books (> ~60 pp) need the warm-app 600 s osascript
  variant (`KNOWLEDGE.md` §6 item 8).
- **Environment:** Python 3.12, `pip install -r requirements.txt`
  (PyMuPDF, python-docx, lxml — pinned as verified 2026-12-14).
- **Inputs are tracked:** source PDFs in `pipeline/data/sources/`
  (+ `pipeline/data/GG.pdf`, the vos cover artwork), masters in
  `pipeline/data/*.master.json`, POC evidence in
  `pipeline/data/pocs/`. Nothing needs to be copied in.
- **Full run, per book:** extract (scripts `extract_*.py`) →
  `pipeline/data/<book>.master.json` → `render_booklets.py` →
  `pages_convert.py` → `verify_booklet.py` (standing suite,
  `KNOWLEDGE.md` §8). All 5 books PASS the suite 2026-12-14
  (census 116:59 / 26:14 / 68:64 / 6 / 276:139).
- **`pipeline/out/` is NOT tracked** (user decision 2026-12-14):
  deliverables are regenerated locally after any change; re-verify
  with the standing suite, because the Pages conversion is not a
  stable function of its input (`KNOWLEDGE.md` §6 item 10).

## 1. File format findings (verified on Fluente Luz Universal)

### `.pages` files
- A `.pages` file is a ZIP bundle: `Index/*.iwa` + `Data/` (images) + `Metadata/`.
- `.iwa` = protobuf stream in a non-standard Snappy framing:
  `chunk = [1 byte type][3-byte LE length][body]`, body = raw Snappy block
  (varint uncompressed length + LZ77).
- The entire document text lives in type-`2001` messages as one long string
  per text frame. Full text extraction from `.pages` works **without Pages**.
  (Parser: `pipeline/scripts/iwa.py`.)
- Layout (positions, page breaks) is in other protobuf types and is not
  practically decodable → **page structure is read from the PDF instead**.

### Why we read layout from PDFs
The PDF export gives clean per-page text with font/size/position, which is
exactly what pagination needs. Workflow: `.pages` → (Pages) → PDF → parse.

### Verified typography (from PDFs)
- Page: A5 portrait, 420 × 595 pt.
- Text geometry: margins left 54 / right 38.5 / top 53.6 / bottom 57.5 pt
  (text right edge at 381.5 pt); body lines use **exact** leading of
  1.125 × font size (16 pt body → 18 pt pitch).
- Fonts: Arial family only (regular / bold / italic); a few legacy Times spans.
- Titles: **18 pt bold** is the norm in both books; the author used **16 pt**
  for a few titles (singers 17, 50, 52, 62; musicians 17, 50, 52, 54, 59, 62).
  The actual per-hymn size is extracted from the originals into the master
  (`title_size` / `title_de_size` / `title_pt_size`) and rendered verbatim.
- Body: 16 pt. The originals shrink individual over-long lines to 15/14/13 pt
  (sometimes a whole page to 15 pt); the renderer mirrors this.
- Musicians chords: 16 pt **bold**, right-aligned; form line 14 pt italic,
  right-aligned; CAPO 12 pt bold, right-aligned above the chord column.

---

## 2. Booklet type A — "Singers" (translated hymns)

Layout per hymn (DE/EN side + PT side):

- Title: **18 pt bold, left-aligned** (a few titles are 16 pt in the
  originals — see §1; the per-hymn size is stored in the master).
  **Wrap is to be avoided as a rule** — prefer a shorter (compressed)
  target-language title that fits one line at 18 pt; the originals wrap
  only when unavoidable (hymn 50 DE).
- Author credit and musical form line (`marcha` / `valsa` / `mazurka`,
  DE: `Marsch` / `Walzer` / `Mazurka`) are **right-aligned in the chord
  column, author directly above form** — book option `"author_right":
  true` in the master (new booklets). The original singers book prints
  the author left-indented (x=84 pt); its reproduction keeps that
  verbatim (option off by default). The form line is 14 pt italic in
  the originals.
  **Dedication rule** (user 2026-12-11): the small line under the title
  is a *dedication* only when the source prints one — `of. Name`,
  `ofertado a …` or similar (DE: `gew. Name`). If the source prints a
  bare name, it is kept bare (a name line, not a dedication — no
  `of.`/`gew.` prefix is ever added). And the **author of the whole
  hymnal is book-level, never a per-hymn dedication** (Santo Cruzeiro:
  Mestre Raimundo Irineu Serra must not be rendered on the hymn pages).
- Body text: **16 pt** default. New books use the **fixed house typography**
  (book option `typography: "fixed"`): titles 18 pt constant (a too-long
  title wraps, it is never shrunk), verses 16 pt, and CAPO / form /
  author (dedication) / notes 10 pt; fixed books also
  give the hymn title a **top margin of the title's height plus half its
  size** (one empty 27 pt line = 18 + 9; the TOC heading gets the same
  margin; with a `front_image` cover, Pages drops the top margin on body
   pages, so the title lands ~30 pt from the page top — `KNOWLEDGE.md`
   §3). When one side of a spread's title wraps more than the other, the
   shorter side is padded with empty title lines, so the header and every
   verse still align across the spread (user rule 2026-12-11: wrapping is
   okay **as long as the verses align**). A title-only header (no
   author/form/capo/note) gets one empty verse line between the title and
   the first line (ORAÇÃO).
  Fixed-book fit policy (user 2026-12-13):
  - **Singers: flow, never shrink a page.** An overfull unit stays 16 pt
    and flows onto paired continuation spreads (EN left / PT right,
    headerless). (The old "verses 16 pt reduced to 15 pt at most" only
    survives in the musicians ladder, below.)
  - **A verse line never wraps.** A line wider than the text column
    shrinks in 0.5 pt steps (text + chord together) rather than
    wrapping — wrapping would break the line-for-line spread alignment.
    Measured in Vós sois baliza: the two longest PT lines at 15.5 pt,
    no verse wraps in either booklet.
  The original
   books keep their extracted per-hymn sizes (legacy default).
- Verse blocks ("units") are laid out **alternating: one DE page, one PT page**.
  A hymn with N units = 2N pages. **When a hymn overflows onto extra pages it
  keeps DE left / PT right until the hymn ends** (paired spreads), not
  all-DE-then-all-PT.
- **Horizontal alignment rule:** the PT page of a unit must mirror the DE page
  line-for-line — same number of lines, same stanza breaks, same vertical
  start — so that on the open leaf the two languages align across the spread.
  Master data is therefore line-paired: every PT line has exactly one DE line.
- If a translated verse is too long for one page: shrink font for that verse
  only (16 → smaller, in steps), before touching margins.
- Blank ("white") pages are intentional and required for correct
  double-sided alignment/binding — do not "optimize" them away.
- **Side alignment / page balance:** when the booklet is folded/ring-bound,
  each DE page must sit **left** of its PT page (DE on verso, PT on recto) —
  as in the originals (hymn 1: DE p6 / PT p7). Spreads are (p2k−1 right,
  p2k left), so the DE page of a hymn must land on an **even** page. Since
  every hymn consumes exactly 2 pages, **everything before the first hymn
  must add up to an ODD page count**: `front_image` (1) + `front_title` (1)
  + `front_blanks: n` (+ the design template's cover/TOC pages, which the
  pipeline does not render) must be odd — `front_blanks` is the tuning knob (the `toc` spread
  consumes 2 pages — even, so it never shifts the parity).
  The renderer does **not** auto-pad; the master does the arithmetic (a
  wrong count shows up in the census as the first hymn whose DE page is
  odd). The **total** page count should be even (`back_blanks` pads) so the
  booklet ends on a verso. Caution: section pages are single pages and
  **invert** the side of every hymn after them (open item — AGENTS.md).
  Full mechanics: `KNOWLEDGE.md` §4 "Page balance".
  Front page content: normally the **hinário (collection) title**, with
  an image in the full design; for a one-hymn test print added to an
  existing book, use the **hymn title in PT**.
- **Repeat bars:** a vertical 2 pt black bar drawn just left of the text
  (x ≈ 38–50 pt, hand-drawn in the originals; text starts at x = 54 pt)
  marks the lines to be **sung again**:
  - one bar spanning a verse → the **whole verse** is repeated;
  - a smaller bar over part of a verse → only **that part** is repeated;
  - a small bar + a long bar (same or different column) → the small part
    is repeated, then the whole construction repeated again.
  Bars appear on the **PT pages only** (PT is the repeat source; the DE
  side is unaffected). Rendering: the bar hugs the marked lines exactly
  (top of the first line → bottom of the last line). **Two columns** are
  rendered: the outer column at x 46.0–48.0 pt (a 2 pt paragraph-left
  border stroke centered at x = 47; an anchored image in the same column
  where a gap is needed) and the inner column (`bars_in`) as a 2 pt
  anchored image at x 50.0–52.0 pt, giving equal 2 pt gaps to the
  outer bar and to the text (x0 = 54; user 2026-12-11) — the
  source's small bar + long bar construction (e.g. hymns 18/33 of
  Sammelmappe2) comes through in full. **Adjacent same-column bars**
  (one range's end immediately followed by the next range's start — the
  source prints them as two separate bars with a small gap) are rendered
  as **two bars with a 5 pt gap**: the closing line of the first range
  gets a shortened bar (pitch − 5 pt). Applies to both columns, all
  books (user 2026-12-11; verified in the rendered PDFs: Sammelmappe2
  hymns 33 and 69, Fluente Luz hymns 4/10/12/39/44 — the source's
  measured gaps there are 3.0–7.7 pt).

## 3. Booklet type B — "Musicians" (Portuguese + chords)

- **No page flipping while playing:** page breaks only **between verse units**,
  never mid-verse. (This "no flip" requirement applies to this booklet only.)
- Title: 18 pt bold, with the **key** bold, right-aligned on the title line
  (`1. SOU FILHO            Cm`). Two original quirks, kept verbatim:
  - hymn 50 (title too wide for the key): the key gets its own line,
    **left-aligned** (16 pt bold);
  - hymn 24 (wrapped title): the key rides the wrapped continuation line
    (`…E A` / `VIDA Am`);
  - a parenthesized first chord prints as regular `(` + bold `(Dm) Am`
    (hymn 9) — the master keeps the chord verbatim.
- Author line (e.g. `of. Pd Sebastião`) and form line in italic.
- **`CAPO II` etc.: 12 pt bold, right-aligned — in the same right column as
  the chords** (sits above the chord column).
- Chords: bold, right-aligned at the end of the line they play on
  (`Sou filho da Rainha Iemanjá          Am / E / Am`).
- Short hymn ending on a page → **blank page(s)** may follow so the next hymn
  starts on a fresh page where the layout wants it.
- **Fixed books: the two-page cap** (user 2026-12-13): a hymn renders at
  16 pt on 1 page when it fits, 16 pt on 2 pages when not, and shrinks
  to **15 pt only to make the two pages work** — it never flips to a
  third page (second page headerless, 27 pt top spacer, bars remapped).
  Vós sois baliza: hymns 5/17/25 on the 2-page rung at 16 pt; the 15 pt
  rung never triggered (measured).
- **Legacy books:** a hymn spanning > 2 pages is currently solved manually
  (3rd+ pages taped as a fold-out). The pipeline **detects and reports**
  such hymns so the fold-out can be prepared deliberately; a proper digital
  fold-out is a later feature.

## 4. Print / binding constraints

- Ring binding → **inner margin must be larger than outer** (gutter for the
  rings). Target: mirrored margins, e.g. outer 12 mm, inner 20 mm,
  top/bottom 15–16 mm. (Tune against a test print; originals used ~19 mm
  fixed left, ~13.5 mm right, ~19 mm top, ~20 mm bottom.)
- All page counts must work for double-sided A5; white pages are part of the
  layout (see §2/§3).

## 5. Master data (source of truth)

One JSON file per book in `pipeline/data/`, e.g.
`fluente-luz-universal.master.json`:

```
book: { id, title, source, pair: [pt, de|en],
        front_title?,    # front title page (rendered centered, 18 pt)
        front_image?,    # {file, fill?, align?, text?} — page 1 is the
                         # image, full width, never stretched/cropped; the
                         # rest of the page is filled with fill: "white"
                         # (default) or "blur" (blurred echo of the image);
                         # align: "bottom" (default) or "center"; text: an
                         # optional list of bold-white overlay lines
        front_blanks?,   # intentional blank pages after the front matter
                 # (empty pages found in the source are kept — they serve
                 # the DE/PT alignment, and this is the knob that sets the
                 # even/odd page balance — see the "Side alignment" rule)
back_blanks?,    # intentional blank pages after the last hymn (pad the
                 # total to an even count so the booklet ends on a verso)
        author_right?,   # true: author/form in the right chord column
                         # (new books); false (default): author left-indented
        typography?,     # "fixed": house style — titles 18 pt constant
                         # (wrap, never shrink), verses 16 pt (a
                         # too-wide line shrinks in 0.5 pt steps, never
                         # wraps), CAPO/form/author/notes 10 pt, top
                         # margin above the hymn title = title height +
                         # half (empty 27 pt line; TOC heading same).
                         # Singers overfull units flow onto paired
                         # spreads; musicians: 16 pt on 1-2 pages, 15 pt
                         # only to make two pages work (never 3).
                         # Absent:
                         # reproduce the original books' sizes verbatim
        numbering?,     # "sequential": titles numbered 1..N in booklet
                         # order
                         # (the source's leading number token is stripped
                         # from the label). Default "source" keeps the
                         # printed numbers
         toc?,           # true: a two-page TOC spread after the front
                         # matter, before the first hymn — out-language
                         # left / PT right; heading per out-language
                         # ("INHALTSVERZEICHNIS" de, "CONTENTS" en, "ÍNDICE"
                         # pt); entry size = largest of 16..7 pt that fits
                         # one page (10 entries stay 16 pt, 52 measure
                         # 7 pt). Singers booklet only
                         # end_mark?,      # {image, size_pt} — the end-of-hymn
                         # symbol: one page-centered image on its own
                         # verse line after the last line of every unit,
                         # both booklets (Vós sois baliza: the source
                         # glyph U+F059 at 14 pt on all 52 hymns; consumes
                         # one line of the page budget)
         sections?       # [{id, lines}] — a section title page is inserted
                         # before the first hymn with that "section" id
      }
hymns: [
  { number,             # null for unnumbered entries (intro samples, etc.)
    title_pt, title_de, form, author, key, capo,
    section?,           # id into book.sections
    label?,             # ready-made title for the musicians book
    label_singers?,     # ready-made title for the PT page (singers)
    label_de?,          # ready-made title for the DE page
    note_pt?, note_de?, # prose notes (meta zone), 12 pt left-aligned under
                         # the form: note_pt on the PT page, note_de on the
                         # DE page, both stacked on the musicians page
    title_size?,        # per-hymn title size from the source
    singers:   {                  # null when the hymn has no translation
        form_de, form_de_raw, form_pt, form_pt_raw,   # raw = as printed,
        author_de, author_pt,                         # e.g. "( Marsch )"
        title_de_size, title_pt_size,                 # 18 or 16, per originals
        units: [                                    # one unit = one spread
          { de: [line, ...],                        # blank line = stanza break
            pt: [line, ...],
            bars?: [{x, start, end}, ...],          # outer repeat bars (PT)
            bars_in?: [{x, start, end}, ...],       # inner bars (PT)
            bars_de?: [{x, start, end}, ...],       # repeat bars (DE lines)
            top_offset?: n } ] }                    # page pushed down by hand
    musicians: {                  # null when the hymn has no chords
        form, form_raw, author, title_size,
        author_form_together,     # form token printed on the author line
        units: [                  # one unit = one page (no flip mid-verse)
          { lines: [ { text, chord, h }, ... ],
            bars?: [{x, start, end}, ...],          # outer repeat bars (PT)
            bars_in?: [{x, start, end}, ...],       # inner bars (PT)
            top_offset?: n } ],
        blank_after }             # intentional white pages after this hymn
    } }
]
```

Label fallbacks: without `label*` the renderer builds the originals'
`"N TITLE"` (singers) / `"N. TITLE"` (musicians). A source with no
target-language titles carries them in the extractor's approved
translation table (Ausgewählte Hymnen: `DE_TITLES`; workflow — agent
drafts, user approves, it is baked in); a book without such a table
(Santo Cruzeiro) leaves `title_de`/`label_de` empty and the renderer
prints the PT label on the DE page.

Rules:
- `de`/`pt` line counts per unit **must match** (translation must be
  line-for-line). Extractor and renderer both validate and report mismatches.
- `bars` (optional, PT side): repeat bars as line-index ranges
  `{x, start, end}` — the bar hugs lines `start..end` (inclusive).
  `x` is kept verbatim for reference; the renderer normalizes all bars
  to one column (Pages renders a paragraph left border at a fixed x = 47).
  Semantics and known limitations: §2.
- `top_offset` (optional): how far (in 18 pt steps) the author pushed
  the page's first text line below the standard top — reproduced with
  blank spacer lines so bars and text sit at the original positions.
- A new hymn (PT only, no translation, no chords) is added to the master by
  the ingestion script; translation and chords are later passes that fill in
  the missing fields. Same master file drives: singers booklet, musicians
  booklet, and the translation work queue.

## 6. Pipeline stages

```
ingest (PDF/DOCX/text) → master JSON
        → translate (LLM, line-for-line prompt, human review)
        → render:  docx (A5, mirrored margins, Arial, right tab stops)
        → convert: Pages 15.4 via AppleScript → .pages + .pdf
        → verify:  page count, line-pairing, verse fits one page (PyMuPDF)
```

### Generation: why DOCX, can we write `.pages` directly?
- No public writer exists for `.pages` (Snappy-framed protobuf, per-app
  schema registry); writing one is a research project with high risk.
- **DOCX → Pages works and is proven** (POC passed: A5 geometry, 18 pt bold
  title, right-aligned bold chords, 12 pt CAPO all render correctly).
  It is the "editable source" step; the loss is limited to exotic layout
  hints, which this simple single-column format doesn't use.
- Fallback (later): HTML/CSS → PDF directly for print, keep DOCX→Pages for
  the editable `.pages`.

### Known Pages quirks (this machine)
- The old Pages 14.5 (`com.apple.iWork.Pages`) has been **deleted** from
  /Applications; the installed app is Pages 15.4 "Pages Creator Studio"
  (bundle id `com.apple.Pages`). Leftover `~/Library/Containers/
  com.apple.iWork.Pages*` folders are inert ballast (optional to delete).
- Export to `.pages` must use **`as Pages 09`** (the sdef enumerator), not
  `as Pages` (which fails with `-1728 "cannot read every page"`).
  `as PDF` works normally.
- Address the app by `application id "com.apple.Pages"`.
- **Pages is sandboxed** and cannot open files from the repo. `pages_convert.py`
  therefore stages each DOCX into an approved temp dir, converts there, and
  moves the `.pages`/PDF back.
- **Line spacing must be exact, not multiple-based.** Multiple-based spacing
  renders ~20.2 pt per 16 pt line in Pages and overflows pages. The DOCX
  writer therefore emits per-paragraph `w:spacing w:lineRule="exact"` at
  1.125 × font size.
- **`space_before` is dropped at the top of a page** (verified for both the
  first page and a page-break-before paragraph). Vertical centering (front
  title, section title pages) therefore uses blank 18-pt spacer lines
  instead.
- The Pages round-trip steals a sub-point amount of vertical slack: a page
  sized to the exact limit overflows its last line onto a blank page. The
  renderer keeps a 2 pt safety margin (`FIT_SAFETY`).

## 7. Translation (optimization TODO — draft for discussion)

Current prompt (`Translation_prompt.txt`) produces translations that are
**too interpretive**. Constraints we need (draft rules):

1. **Line-for-line:** each Portuguese line = exactly one target-language line.
   No splitting, no merging, no added or dropped lines (singers-booklet
   alignment depends on it).
2. **Meaning-accurate first, poetry second:** prefer a natural, singable
   phrasing that stays close to the original wording; no imagery or content
   that is not in the source.
3. Preserve sacred names/forms exactly as in the existing books:
   `Iemanjá`, `São João`, `Nossa Senhora`, `Jungfrau`, `Muttergottes` …
4. Musical terms: `marcha→Marsch`, `valsa→Walzer`, `mazurka→Mazurka`;
   refrain lines (identical repeated PT lines) must translate to identical
   repeated target lines.
5. Output format: same stanza structure (blank lines), no chords, no numbers,
   no commentary.

Full prompt draft to be finalized together in a next step.

## 8. Milestones

- **M1 — done (2026-12-10):** master JSON rebuilt from both originals; both
  booklets regenerated (DOCX → Pages → PDF) and diffed page-by-page:
  - singers: **68 of 68 pages text-identical** to the original;
  - musicians: **63 of 64** — the one diff (p.26) is a *typesetting quirk in
    the original* (chord `G / D` printed with zero gap after the lyric);
    the generated page has the correct space and is the one to keep.
  - Extraction reports 15 known issues, all "no translation (musicians-only)"
    = the M3 translation queue (hymns 19, 21, 24, 27, 29, 32, 33, 37, 41,
    45, 47, 49, 51, 54, 59). Hymn 51 spans 4 musicians pages (the >2-page
    fold-out case, reported by the renderer).
- **M2 — done (2026-12-10):** ingestion proven end-to-end on the
  **Santo Cruzeiro** hymnal (165-page A4 source, PT + DE + guitar chords in
  one score): `extract_cruzeiro.py` produces the master
  (`pipeline/data/santo-cruzeiro.master.json`, 134 entries, 2 sections);
  renderer gains sections, ready labels, prose notes, DE-side bars,
  multi-page overflow. Verified: page census clean (singers 278 p,
  musicians 138 p — every page accounted for), spread alignment, repeat
  bars, section pages, front/back matter. Findings and judgment calls:
  §10.
- **Ausgewählte Hymnen — done (2026-12-11):** first book on the new house
  features. 10 hymns: 9 from `Sammelmappe2.pdf` (PT + guitar chords,
  **no DE** in the source → German translated in the M3 direction,
  held in the extractor's `DE_TEXT` table (verses) and `DE_TITLES`
  table (titles) — both agent-drafted and user-approved, pending
  human proof-reading) + 1
  hand-transcribed (`MANUAL_HYMNS`: "Excelência", from a user screenshot,
  merged after source hymn 33).
  `extract_sammelmappe.py` (one page per hymn; chord column x≥190; raw-row
  merging; solo-chord binding; y-gap stanza breaks; hand-drawn repeat
  bars read from the source's drawing layer — outer + inner bars
  (`bars`/`bars_in`) rendered on the PT side only) →
  `pipeline/data/ausgewaelte-hymnen.master.json`. Renderer additions:
  `front_image` (full-page image, white/blur fill, bottom/center, text
  overlay), `typography: "fixed"` (house style: titles 18 pt constant,
  verses 16→15 pt, CAPO/form/author/notes 10 pt, title top margin =
  title height + half (empty 27 pt line, TOC heading same);
  chords always the verse line's size, absolute 12 pt chord gap),
  `numbering: "sequential"` (titles renumbered 1–10) and `toc: true`
  (two-page DE/PT TOC spread, singers only). Booklets in `pipeline/out/`
  (singers 26 pp, musicians 14 pp). Open todos in `AGENTS.md`:
  proof-read both booklets (the musicians booklet with the user);
  re-render Cruzeiro in fixed typography; configurable translation
  languages.
- **Vós sois baliza — done (2026-12-13):** 52 PT hymns from `GG.pdf`
  (30-page A4 score, guitar chords; 62 printed headers collapse to 52 —
  hymns 11–20 printed twice, merged canon in the extractor's
  `MERGE_*` tables) with **English** as the target language
  (`pair: ["pt", "en"]` — the first non-German out-language; same
  draft → user approval → bake workflow as `DE_TEXT`, held in
  `EN_TEXT`/`EN_TITLES`). `extract_gg.py` (span-level x≥100 chord
  split; key/capo line = solo chord row before the first lyric;
  `KEY_CAPO` table — key as printed, capo of the retained group, the
  capo-side chord group kept when the source prints two; the source's
  end-of-hymn glyph U+F059 cropped to the book's `end_mark` image and
  printed centered on all 52 hymns) →
  `pipeline/data/vos-sois-baliza.master.json`. First book on:
  `end_mark`, the paired-spread overflow flow (singers hymns 5/17/25),
  the musicians two-page cap (5/17/25 at 16 pt), the no-wrap verse
  rule, and 7 pt TOC entries (52 per page, CONTENTS/ÍNDICE). Booklets
  in `pipeline/out/` (singers 116 pp, musicians 59 pp), verified from
  the rendered PDFs (0 missing lines, 156 centered end marks, EN/PT
  y-lists aligned on every spread, 24 CAPO lines match the master,
  8/8 other booklets regression-identical). Open todos in `AGENTS.md`:
  proof-read both booklets (the EN translation is agent-drafted),
  musicians booklet review with the user, physical test print.
- **M3:** translation pass — rework the prompt together (see §7), then
  translate the 15 musicians-only hymns; new hymns get the non-chords variant
  first, the musicians variant is derived afterwards. Make the translation
  **input/output languages configurable/detectable** (currently PT→DE
  hard-wired).
- **M4:** remaining catalog books (Cura, Santa Maria, …) parameterized by
  language pair; cover/TOC/back pages come from a design template.

## 10. Santo Cruzeiro ingestion — findings & judgment calls (2026-12-10)

Source: 165-page A4 *score* (not a booklet): one hymn per reading stream
(left column top→bottom, then right column, split at x≈300); PT and DE
verses alternate per hymn; guitar chords sit one pitch above their line;
author/book-level credit only ("Mestre Raimundo Irineu Serra"), no per-hymn
key/capo/author.

**Extracted** (134 entries = 2 intro samples + 112 main + 15 *hinos novos* +
5 *Diversões do Mestre*), all 1:1 line-paired PT↔DE, zero positional
fallbacks. Curation lives in explicit tables in `extract_cruzeiro.py`
(`DE_WRAP_MERGE`, `DE_NO_MERGE`, `DE_OFFSET`, `DE_GAP_AFTER`,
`DE_VIVAS_TAIL`, `DE_REPRINT_MOVE`), each entry page-verified.

Judgment calls to review:
- **No DE titles in the source** → DE pages reuse the PT label (except
  MARCHINHA, which has a quoted DE subtitle → `title_de`/`label_de`).
- **`(Nx)` repetition counts** and `(de pé)` notes ride the label, not the
  title (as printed); continuation-line annotations fold into `ann_extra`
  (singers label only), matching main-header behavior.
- **Source asymmetries kept as printed:** hymn 3 DE starts at PT group 2
  (refrain reprints stay PT-only); hymn 6's PT refrain is reprinted at the
  head of the DE section before the translation (moved, `DE_REPRINT_MOVE`)
  so the repeat bars mirror PT↔DE; hymn 76 DE omits one line (gap); hymns
  1 and OFERECIMENTO close with a DE-only "VIVAS!".
- **Absent numbers 7, 14, 25** in the main list (25 reprinted as
  OFERECIMENTO in *hinos novos*); left as gaps, not renumbered.
- **Multi-page hymns:** 36 (48 lines), 64 (43), div 5 (52) physically do not
  fit one A5 page even at the 9 pt minimum → they flow onto continuation
  pages (no header), DE then PT, matching the printed order. A true fold-out
  remains a later feature (§3).
- **Section pages** (p141 *"HINOS NOVOS" OU CRUZEIRINHO*, p159 *DIVERSÕES DO
  MESTRE*) reproduced as own pages in both booklets; a line that cannot fit
  A5 width at 24 pt is shrunk to ≥16 pt.
- **Source typos kept verbatim** (e.g. hymn 16 "Feuewerk").
- **Nested repeat bars:** the renderer now draws **two** bar columns
  (`bars` = outer, `bars_in` = inner — §2, `KNOWLEDGE.md` §3). This
  extractor classifies any bar outside the outer column as `bars_extra`
  (statistics only, not written to the master), so **this book** carries
  inner bars nowhere — the committed booklets render outer bars only.
- **German hyphenated line breaks** in the source (e.g. `Ich bit-te`,
  `We - lt`) are kept as printed.

## 9. Open questions

1. Exact gutter/inner margin for the ring binding — decide after a test print.
2. Blank-page policy: which hymns must start on which side (right/verso)?
   Observed in current musicians book: hymns just continue page-by-page
   (hymn 2 = 1 page, hymn 4 starts immediately on the next page).
3. Cover/TOC/back pages: part of the design template — do we keep them as a
   fixed template (image + static pages) and only generate the hymn pages?
4. **Images:** needed (a) on the front page (with the hinário title) and
   (b) inside the hymnals themselves, occasionally. Not yet supported by
   the renderer; to design when we get to cover templates.
