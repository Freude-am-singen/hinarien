#!/usr/bin/env python3
"""Render master data into .docx files for both booklet types.

Usage:
    python3 render_booklets.py MASTER_JSON OUT_DIR

Produces:
    OUT_DIR/<book-id>_singers.docx     (translated booklets, DE/EN + PT)
    OUT_DIR/<book-id>_musicians.docx   (Portuguese + chords)

The DOCX files are opened by Pages 15+ and exported to .pages / PDF
(see pages_convert.py). The `front_image` cover and (with `book.toc`) the
TOC spread ARE generated; design-template front/TOC/back pages (fluente-
luz) are still not.

Layout (A5 portrait, double-sided, ring-bound):
    margins: L 54 pt, R 38.5 pt, T 53.6 pt, B 57.5 pt (as in the originals)
    title:   18 pt bold ("N TITLE" singers / "N. TITLE" musicians)
    form:    14 pt italic, right-aligned (chord column)
    author:  16 pt italic, indented 10.5 mm
    key:     16 pt bold, right-aligned (chord column)
    capo:    12 pt bold, right-aligned (chord column, above the chords)
    chords:  16 pt bold, right-aligned
    verses:  16 pt Arial, line pitch 18 pt; blank line = stanza break

Auto-fit (as in the originals):
    - if a page's verse lines do not fit vertically at 16 pt, the base size
      of that page is reduced (in 0.5 pt steps, min 9 pt);
    - a verse line that does not fit horizontally is shrunk on its own
      (in 0.5 pt steps, min 8 pt); for the singers book both pages of a
      spread use the same base size so DE and PT stay aligned.

Extended book options / hymn fields (Santo Cruzeiro):
    - book.sections: [{id, lines}] — a centered 24 pt bold title page is
      inserted before the first hymn of that section (both booklets);
    - hymn.label / label_singers / label_de: ready-made titles (the
      originals build "N TITLE"; unnumbered entries carry their identity
      in the label);
    - hymn.note_pt / note_de: small left-aligned prose notes below the
      form line (note_pt on the PT page, note_de on the DE page; both on
      the musicians page);
    - singers unit bars_de: repeat bars for the DE page (the originals
      carry bars on the PT side only).

Extended book options (Ausgewählte Hymnen, 2026-12-11):
    - book.front_image: {file, fill?, align?, text?} — page 1 is the
      image (auto-trimmed white border; the artwork is scaled to full
      width, never stretched or cropped; the rest of the page is filled
      with fill: "white" (default) or "blur" = a full-bleed blurred echo
      of the artwork; align: "bottom" (default) or "center"); `text` is
      an optional list of overlay lines (bold white, centered, near top).
    - book.typography: "fixed" — house style: titles 18 pt constant
      (wrap, never shrink), verses 16 pt reduced to 15 pt at most, and
      CAPO / form / author (dedication) / notes 10 pt. Default "legacy"
      reproduces the original books' sizes (per-hymn title sizes, 16 pt
      authors, 14 pt forms, 12 pt capo/notes, page base down to 9 pt).
    - book.numbering: "sequential" — titles are numbered from 1 in
      booklet order (the source number is stripped from the label);
      default "source" keeps the printed numbers.
    - book.toc: true — a two-page TOC spread (DE left "INHALTSVERZEICHNIS"
      / PT right "ÍNDICE", 18 pt heading + 16 pt lines) after the front
      matter, before the first hymn (singers booklet only).
    - fixed books additionally get a top margin above the hymn title of
      the title's height plus half its size (one empty 27 pt line =
      18 + 9, its 30.375 pt pitch). The TOC heading gets the same
      margin.
"""

import json
import math
import os
import re
import sys

import fitz  # PyMuPDF, for text width measurement
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.shared import Mm, Pt
from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

PAGE_W_MM, PAGE_H_MM = 148, 210
ML_MM = 54.0 / 72 * 25.4     # 19.05
MR_MM = 38.5 / 72 * 25.4     # 13.57
MT_MM = 53.6 / 72 * 25.4     # 18.89
MB_MM = 57.5 / 72 * 25.4     # 20.31
TEXT_W_MM = PAGE_W_MM - ML_MM - MR_MM   # right tab stop position
AUTHOR_INDENT_MM = 10.5

AVAIL_W = 420.0 - 54.0 - 38.5          # 327.5 pt
AVAIL_H = 595.3 - 53.6 - 57.5          # 484.2 pt
PITCH = 1.125
BASE_SIZE = 16.0
MIN_LINE = 8.0
MIN_PAGE = 9.0
CHORD_GAP = 12.0          # min gap between lyric end and chord start

# Exact Arial metrics (the books use Arial); a Helvetica proxy skewed the
# width estimates by ~7% and mis-picked shrink/wrap points.
_FONT_DIR = "/System/Library/Fonts/Supplemental"
_FONTS = {
    False: fitz.Font(fontfile=f"{_FONT_DIR}/Arial.ttf"),
    True: fitz.Font(fontfile=f"{_FONT_DIR}/Arial Bold.ttf"),
}


def text_w(t, bold=False):
    """Text width in points, per point of font size."""
    return _FONTS[bold].text_length(t, fontsize=1)


def fit_line_size(text, chord, base, fixed=False):
    """Shrink one line (lyric + optional right chord) to fit the width.
    Fixed books keep the chord gap absolute (12 pt). The legacy formula
    adds the gap to the per-point width instead, which inflates chord
    lines (12 pt of gap per point of font size); the original books
    render that way, so it is reproduced verbatim."""
    if not text:
        return 0
    wpt = text_w(text)
    if chord:
        wpt += text_w(chord, bold=True)
        if not fixed:
            wpt += CHORD_GAP
    avail = (AVAIL_W - CHORD_GAP) if (chord and fixed) else AVAIL_W
    s = base * avail / (wpt * base)  # = avail / wpt, size at which it fits
    s = min(base, s)
    return max(MIN_LINE, math.floor(s * 2) / 2)


def fit_title_size(text, right, base=18.0, min_size=14.0):
    """Shrink the title (in 0.5 pt steps) until it fits one line.

    `right` is the right-column text on the same line (key), or None.
    The originals wrap only when even the minimum size does not fit.
    """
    wpt = text_w(text, bold=True)
    if right:
        wpt += text_w(right, bold=True) + CHORD_GAP
    s = base
    while s > min_size and wpt * s > AVAIL_W:
        s -= 0.5
    return s


FIT_SAFETY = 2.0   # pt: the Pages round-trip steals sub-point slack; a
                   # page sized to the exact limit overflows its last line

# house style (book option typography: "fixed"): titles 18 pt constant,
# verses 16 pt reduced to 15 pt at most, CAPO / form / author / notes 10
# pt (user rule 2026-12-11)
MIN_PAGE_FIXED = 15.0
FIXED_AUTH, FIXED_FORM, FIXED_CAPO, FIXED_NOTE = 10.0, 10.0, 10.0, 10.0


def fit_page_size(n_lines, header_pts, base=BASE_SIZE, min_page=MIN_PAGE):
    """Shrink the page base size until all verse lines fit vertically."""
    s = base
    while s > min_page and (header_pts + n_lines * s * PITCH
                            > AVAIL_H - FIT_SAFETY):
        s -= 0.5
    return s


NOTE_SIZE = 12.0


def wrap_text(t, size):
    """Greedy word wrap at AVAIL_W for a plain line of `size` pt text."""
    out, cur = [], ""
    for w in t.split():
        if cur and text_w(cur + " " + w) * size > AVAIL_W:
            out.append(cur)
            cur = w
        else:
            cur = cur + " " + w if cur else w
    if cur:
        out.append(cur)
    return out


def note_specs(note, size=NOTE_SIZE):
    """Prose note (meta zone) -> small left-aligned lines, wrapped."""
    return [{"text": t, "size": size, "pitch": size * PITCH}
            for t in wrap_text(note, size)]


def spec_lines(spec):
    """Points a header spec occupies.  The line height is the paragraph's
    own pitch (add_page: pitch = size * PITCH, size defaulting to 16 — a
    14pt form line still takes a 16pt paragraph's height); the wrap width
    uses the text's size (right_size for right-column text).  Long forms
    wrap over two lines, as in the originals — counting the real height
    keeps the page fit honest."""
    size = spec.get("size", 16)
    tsize = spec.get("right_size") or size
    t = spec.get("text") or spec.get("right") or ""
    return (len(wrap_text(t, tsize)) or 1) * spec.get("pitch", size * PITCH)


def _blank_line(doc, break_before=False):
    p = doc.add_paragraph()
    if break_before:
        p.paragraph_format.page_break_before = True
    p.paragraph_format.line_spacing = Pt(BASE_SIZE * PITCH)
    return p


def add_section_page(doc, lines, first):
    """Section title page (24pt bold, centered, vertically centered; a
    line that cannot fit the A5 width at 24pt is shrunk to >=16pt).
    Pages drops space_before at the top of a page, so the centering
    spacer is blank lines."""
    sized = [(t, fit_title_size(t, None, min_size=16.0)) for t in lines]
    total = sum(sz * 1.33 for _t, sz in sized)
    n = max(0, round((AVAIL_H - total) / 2 / (BASE_SIZE * PITCH)))
    for i in range(n):
        _blank_line(doc, break_before=(not first and i == 0))
    for t, sz in sized:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = Pt(sz * 1.33)
        r = p.add_run(t)
        r.bold = True
        r.font.size = Pt(sz)
    return False


_SEQ_NUM = re.compile(r"^\d+[a-zA-Z]?\.?\s+")


def renumber_label(label, pos, dotted=False):
    """`numbering: "sequential"` — strip the source's leading number
    ("17 ", "20b.", …) and prepend the 1-based position (singers
    "N TITLE", musicians "N. TITLE"). A label without a leading number
    simply gets one."""
    body = _SEQ_NUM.sub("", (label or "").strip(), count=1)
    return f"{pos}{'.' if dotted else ''} {body}"


def add_toc_spread(doc, master, first):
    """`toc: true` — a two-page table-of-contents spread (DE left / PT
    right, the same pairing as the hymn spreads, so the DE/PT alignment
    holds) inserted after the front matter, before the first hymn.
    The out-language page lists the out-language title where the book
    has one, else the PT title; the PT page lists the PT titles. Fixed
    typography: 18 pt bold heading, entry lines 16 pt — shrunk in whole
    points (floor 7) until they fit ONE page (user 2026-12-13: 52-entry
    booklets shrink instead of growing the spread)."""
    seq = master["book"].get("numbering") == "sequential"
    pt_lines, out_lines = [], []
    for i, h in enumerate(master["hymns"], start=1):
        num = i if seq else h["number"]
        pt_lines.append(f"{num} {h['title_pt']}")
        out_lines.append(f"{num} {h.get('title_de') or h['title_pt']}")
    heading_out = TOC_HEADINGS[master["book"]["pair"][1]]
    n = len(pt_lines)
    entry = 16
    # heading block: 27 (top margin) + 18 (heading) + 16 (padding) specs
    while (entry > 7
           and (27 + 18 + 16) * PITCH + n * entry * PITCH
           > AVAIL_H - FIT_SAFETY):
        entry -= 1
    for lines, heading in ((out_lines, heading_out),
                           (pt_lines, "ÍNDICE")):
        specs = []
        # same top margin as the hymn titles: one empty line of
        # title-height + half (18 + 9 pt), its pitch ≈ 30.4 pt
        # (user 2026-12-11)
        specs.append({"text": "", "size": 27})
        specs.append({"text": heading, "size": 18, "bold": True})
        # padding between the heading and the list (user 2026-12-11)
        specs.append({"text": "", "size": 16})
        specs.extend({"text": t, "size": entry} for t in lines)
        first = add_page(doc, specs, first)
    return first


# out-language TOC heading (pair slot 1); ÍNDICE is fixed
TOC_HEADINGS = {"de": "INHALTSVERZEICHNIS", "en": "CONTENTS"}


COVER_PX = (1480, 2100)   # exact A5 ratio (148:210), 254 dpi


def _trim_white_border(im, thresh=245, frac=0.98):
    """Crop away a near-white border (scans often carry one)."""
    from PIL import Image
    W, H = im.size
    px = im.load()
    row_white = lambda y: sum(1 for x in range(0, W, 4)
                              if all(c > thresh for c in px[x, y])) / (W // 4)
    col_white = lambda x: sum(1 for y in range(0, H, 4)
                              if all(c > thresh for c in px[x, y])) / (H // 4)
    top = next((y for y in range(H) if row_white(y) < frac), 0)
    bot = next((y for y in range(H - 1, -1, -1) if row_white(y) < frac), H - 1)
    left = next((x for x in range(W) if col_white(x) < frac), 0)
    right = next((x for x in range(W - 1, -1, -1) if col_white(x) < frac),
                 W - 1)
    return im.crop((left, top, right + 1, bot + 1))


def build_cover_image(front, out_path):
    """Composite the front page image to full A5 (COVER_PX).

    The artwork is auto-trimmed, scaled to full width and placed on the
    page — never stretched or cropped. The remaining space is filled by
    `front["fill"]`: "white" (default) or "blur" (a full-bleed, blurred
    echo of the artwork itself); the artwork's position is
    `front["align"]`: "bottom" (default) or "center".
    `front["text"]` (optional list of lines) is overlaid bold white,
    centered near the top.
    """
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    im = _trim_white_border(Image.open(front["file"]).convert("RGB"))
    W, H = im.size
    cw, ch = COVER_PX
    if front.get("fill") == "blur":
        # blurred background: scale to cover the page, center-crop, blur
        s = max(cw / W, ch / H)
        bg = im.resize((int(W * s) + 2, int(H * s) + 2), Image.LANCZOS)
        x0, y0 = (bg.width - cw) // 2, (bg.height - ch) // 2
        bg = bg.crop((x0, y0, x0 + cw, y0 + ch))
        bg = bg.filter(ImageFilter.GaussianBlur(55))
    else:
        bg = Image.new("RGB", (cw, ch), "white")
    # sharp artwork at full width, bottom- or center-aligned
    fg = im.resize((cw, int(cw * H / W)), Image.LANCZOS)
    y = (ch - fg.height) // 2 if front.get("align") == "center" \
        else ch - fg.height
    bg.paste(fg, (0, y))
    if front.get("text"):
        draw = ImageDraw.Draw(bg)
        size = 110
        font = ImageFont.truetype(f"{_FONT_DIR}/Arial Bold.ttf", size)
        y = 130
        for line in front["text"]:
            w = draw.textlength(line, font=font)
            draw.text(((cw - w) / 2 + 3, y + 3), line, font=font, fill="black")
            draw.text(((cw - w) / 2, y), line, font=font, fill="white")
            y += int(size * PITCH)
    bg.save(out_path)
    return out_path


def add_cover_page(doc, img_path):
    """Page 1 = the full-page image.

    The section break ends the (zero-margin) cover section *inside the
    image paragraph's pPr* — python-docx' add_section would append a
    separate break paragraph that overflows the exact-height page.
    Subsequent pages belong to the normal-margin body section.
    """
    from docx.oxml.ns import qn
    p = doc.add_paragraph()
    p.add_run().add_picture(img_path, width=Mm(PAGE_W_MM))
    cover_sect = etree.fromstring(etree.tostring(doc.sections[0]._sectPr))
    for el in cover_sect.findall(f"{{{W_NS}}}pgMar"):
        cover_sect.remove(el)
    pgmar = etree.Element(f"{{{W_NS}}}pgMar")
    for a in ("top", "bottom", "left", "right", "header", "footer", "gutter"):
        pgmar.set(f"{{{W_NS}}}{a}", "0")
    cover_sect.find(f"{{{W_NS}}}pgSz").addnext(pgmar)
    p._p.get_or_add_pPr().append(cover_sect)


def new_doc():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Mm(PAGE_W_MM)
    sec.page_height = Mm(PAGE_H_MM)
    sec.left_margin = Mm(ML_MM)
    sec.right_margin = Mm(MR_MM)
    sec.top_margin = Mm(MT_MM)
    sec.bottom_margin = Mm(MB_MM)
    st = doc.styles["Normal"]
    st.font.name = "Arial"
    st.font.size = Pt(16)
    st.paragraph_format.space_before = Pt(0)
    st.paragraph_format.space_after = Pt(0)
    st.paragraph_format.line_spacing = 1.125
    return doc


def set_left_bar(p):
    """2pt black bar at the left of the paragraph (the repeat mark).

    Pages renders the paragraph's left border as a 2 pt stroke CENTERED
    at x=47 pt (ignoring the border space), so the bar visually spans
    46.0-48.0 (pixel-verified at 864 dpi) — anchored bar images must
    use OUTER_BAR_X = 45.5 to coincide with it. The originals were
    hand-drawn at 38-50 pt anyway.
    """
    pPr = p._p.get_or_add_pPr()
    pBdr = etree.SubElement(pPr, f"{{{W_NS}}}pBdr")
    left = etree.SubElement(pBdr, f"{{{W_NS}}}left")
    left.set(f"{{{W_NS}}}val", "single")
    left.set(f"{{{W_NS}}}sz", "16")        # 16/8 = 2 pt
    left.set(f"{{{W_NS}}}space", "100")    # ignored by Pages (fixed x=47)
    left.set(f"{{{W_NS}}}color", "000000")


EMU_PT = 12700
# page-relative posOffsets; the 2 pt image renders at x = offset + 0.5
# (POC +0.5 pt rule). The border column is a 2 pt stroke CENTERED at
# 47.0 (visual 46.0-48.0, pixel-verified); the text starts at x = 54.0.
INNER_BAR_X = 49.5     # renders at 50.0-52.0 — equal 2.0 pt gaps to the
                        # outer bar (48.0) and the text (54.0)
                        # (user 2026-12-11: same distance text-to-inner
                        # as inner-to-outer)
OUTER_BAR_X = 45.5     # renders at 46.0-48.0 — exactly coincides with
                        # the paragraph border stroke (the earlier 47.0-
                        # 49.0 was 1 pt off-center, visible as a doubled
                        # bar on gapped hymns — user 2026-12-11)
INNER_BAR_W = 2.0
BAR_GAP = 5.0          # pt between two adjacent bars of one column: the
                       # source leaves ≈7 pt between them at ≈23 pt line
                       # pitch (p4/p5 strokes); ≈5 pt at our 18 pt pitch


def _chunk_split(n_lines, cap_first, cap_next):
    """Split n_lines lines into page-sized chunks: the first page carries
    the header (capacity cap_first), continuations cap_next. Returns
    (a, b) line windows over the 0-based line list."""
    out, a = [], 0
    while a < n_lines:
        b = min(a + (cap_first if not out else cap_next), n_lines)
        out.append((a, b))
        a = b
    return out or [(0, 0)]


def _balanced_split_k(lines, cap_first, cap_next, title_only, em_extra):
    """Even two-page split (user rule 2026-12-14): a hymn that overflows
    onto a second page divides the VERSE lines as equally as possible
    between the two pages — the fill-first split stranded the tail
    (Vós sois baliza hymn 25: 19+1; hymn 17: 19+5; hymn 5: 19+9).
    The split lands on a VERSE boundary (page 2 starts at the first
    line of a verse — never mid-verse, so the page-2 chord rule's
    1:1 mapping stays intact, and never on a stanza blank, which
    rides at the foot of page 1). Among the verse boundaries, the one
    closest to a 50/50 verse-line count wins (ties: the closest
    total-line count). Returns the 0-based line index where page 2
    starts, or None (keep the fill-first split)."""
    L = len(lines)
    vpos = [i for i, t in enumerate(lines) if t]
    V = len(vpos)
    if V < 2:
        return None
    t = 1 if title_only else 0
    # verse starts: line 0 and any verse line preceded by a blank
    starts = [i for i in vpos if i == 0 or not lines[i - 1]]
    scored = []
    for k in starts[1:]:
        left = sum(1 for i in vpos if i < k)
        if left == 0 or left == V:
            continue
        scored.append((abs(left - (V - left)),
                       abs((k + t) - (L - k + em_extra)), k))
    scored.sort()
    for _, _, k in scored:
        if k + t <= cap_first and L - k + em_extra <= cap_next:
            return k
    return None


def _copy_first_verse_bars(bars, lines, va, vb):
    """Page-2 bar rule (user rule 2026-12-14): a hymn whose first
    verse carries repeat bars is split — the first stanza's bars are
    ALSO drawn on the first verse landing on the continuation page
    (mirrors the page-2 chord rule: a split hymn must be playable /
    singable from page 2). Only bars fully inside the first verse are
    copied, shifted onto the chunk's first verse; verse lines that
    already carry a bar are never doubled. Returns the extra ranges
    in whole-unit (0-based) indices — merge them into the chunk's
    remapped bars (see _chunk_bars, which subtracts the window start)."""
    if not bars:
        return []
    f = 0
    while f < len(lines) and not lines[f]:
        f += 1
    fend = f
    while fend < len(lines) and lines[fend]:
        fend += 1
    j = va
    while j < vb and not lines[j]:
        j += 1
    jend = j
    while jend < vb and lines[jend]:
        jend += 1
    if j >= jend or (jend - j) != (fend - f):
        return []  # chunk's first verse is not the same length
    shift = j - f
    covered = set()
    for b in bars or ():
        for i in range(max(b["start"], va), min(b["end"], vb - 1) + 1):
            covered.add(i)
    return [{"x": b["x"], "start": b["start"] + shift,
             "end": b["end"] + shift}
            for b in bars
            if b["start"] >= f and b["end"] < fend
            and not any(i in covered
                        for i in range(b["start"] + shift,
                                       b["end"] + shift + 1))]
def _apply_page2_chords(lines, chords, va, vb):
    """Overlay the hymn's first-verse chords onto the first verse of the
    continuation chunk [va, vb) (see _page2_first_verse_chords)."""
    win = list(chords)
    j = va
    while j < vb and not lines[j]:
        j += 1
    end = j
    while end < vb and lines[end]:
        end += 1
    if j >= end or any(win[j:end]):
        return win
    f, fend = 0, 0
    while f < len(lines) and not lines[f]:
        f += 1
    fend = f
    while fend < len(lines) and lines[fend]:
        fend += 1
    for q in range(min(end - j, fend - f)):
        if chords[f + q]:
            win[j + q] = chords[f + q]
    return win


def _chunk_window(a, b, n, title_only, end_mark_here):
    """Map a slot window [a, b) (out of n slots) to its real-line window.

    Two phantom slots consume page budget but no line: the title-only
    blank (slot 0) and the end mark (last slot, final chunk). Without
    subtracting them from the RIGHT place, an overflowing title-only
    hymn loses a line in the gap between chunk 1's window (shrinked for
    the blank) and chunk 2's window (still slot-indexed) — found 2026-12-13
    in Vós sois baliza hymns 17/25 (lost lines, mark-only blank spread)."""
    t = 1 if title_only else 0
    s0 = a + (1 if (title_only and a == 0) else 0)
    s1 = b - 1 - (1 if (end_mark_here and b == n) else 0)
    va = max(0, s0 - t)
    vb = max(va, s1 - t + 1)
    return va, vb


def _chunk_bars(ranges, a, b):
    """Remap bar ranges {x, start, end} (0-based verse-line indices over
    the whole unit) to the chunk's line window [a, b); drop ranges that
    fall outside it. The gap rule is recomputed per chunk by add_page,
    so a gap only renders when BOTH adjacent bars share the page."""
    out = []
    for r in ranges or ():
        s, e = max(r["start"], a), min(r["end"], b - 1)
        if s <= e:
            out.append({"x": r["x"], "start": s - a, "end": e - a})
    return out


def _gapped_ends(ranges):
    """Line indices that close a bar range and are immediately followed
    by the start of the next range (adjacent bars — the source prints a
    visible gap between them, so the closing line's bar is shortened)."""
    starts = {r["start"] for r in ranges or ()}
    return {r["end"] for r in ranges or () if r["end"] + 1 in starts}


def _bar_rid(doc):
    """Lazily add the inner-bar PNG (a plain black column) to the doc;
    return its rId. One image part, shared by every anchored run, so a
    10-hymn booklet gains ~300 bytes of image data per side."""
    rid = getattr(doc, "_bar_rid", None)
    if rid is None:
        from io import BytesIO
        from PIL import Image
        buf = BytesIO()
        Image.new("RGB", (4, 72), (0, 0, 0)).save(buf, "PNG")
        buf.seek(0)
        rid, _ = doc.part.get_or_add_image(buf)
        doc._bar_rid = rid
    return rid


def _bar_image(doc, p, x, height_pt, name="bar"):
    """One line's share of a repeat bar as a 2pt anchored image at page
    position `x`, height `height_pt`, anchored to the paragraph's top.

    Pages 15.4 drops every table/shape trick (POCs in tmp/bars/), but
    an *anchored* drawingml image survives the DOCX import at a fixed
    page-relative x, anchored to the paragraph's top (POC:
    tmp/bars/floattest — text stays at x=54, bar at 51.5-53.5).

    FONT-STEAL RULE (POCs tmp/pocbold/, found 2026-12-14): Pages
    splits the text run that ends right before the drawing and
    re-renders the stolen final glyph(s) with the DRAWING RUN's rPr.
    With no rPr, the last char of a BOLD chord comes out regular on
    every bar-image line (user: "render all in bold"). So the drawing
    run carries the SAME weight as the run preceding it — bold when
    the line ends in a chord, explicit regular otherwise (a regular
    lyric's stolen char stays regular, a bold chord's stays bold).
    """
    rid = _bar_rid(doc)
    x = int(x * EMU_PT)
    cy = int(height_pt * EMU_PT)
    last_bold = bool(p.runs) and bool(p.runs[-1].bold)
    rpr = '<w:rPr><w:b/></w:rPr>' if last_bold \
        else '<w:rPr><w:b w:val="0"/></w:rPr>'
    xml = (
        f'<w:r xmlns:w="{W_NS}" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'{rpr}'
        f'<w:drawing>'
        f'<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'distT="0" distB="0" distL="0" distR="0" simplePos="0" '
        f'relativeHeight="0" behindDoc="0" locked="0" layoutInCell="0" '
        f'allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page">'
        f'<wp:posOffset>{x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph">'
        f'<wp:posOffset>0</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{int(INNER_BAR_W * EMU_PT)}" cy="{cy}"/>'
        f'<wp:wrapNone/>'
        f'<wp:docPr id="{id(p) % 100000}" name="{name}"/>'
        f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:nvPicPr><pic:cNvPr id="1" name="bar.png"/>'
        f'<pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/>'
        f'<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="{int(INNER_BAR_W * EMU_PT)}" cy="{cy}"/>'
        f'</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        f'</pic:pic></a:graphicData></a:graphic>'
        f'</wp:anchor></w:drawing></w:r>')
    p._p.append(etree.fromstring(xml))


def _end_mark_rid(doc):
    """Lazily add the book's end-mark PNG to the doc; return its rId."""
    rid = getattr(doc, "_end_mark_rid", None)
    if rid is None:
        rid, _ = doc.part.get_or_add_image(doc._end_mark[0])
        doc._end_mark_rid = rid
    return rid


def _end_mark_image(doc, p, pitch):
    """The end-of-hymn mark: one centered anchored image on a verse line
    (the source's Wingdings U+F059 glyph, extracted by
    extract_gg.extract_end_mark — user 2026-12-13: print the source
    symbol centered at the end of every hymn). Same anchored-drawingml
    mechanism as the bar images; horizontally centered on the page,
    vertically centered in the line. doc._end_mark = (path, size_pt)."""
    path, size_pt = doc._end_mark
    from PIL import Image
    with Image.open(path) as im:
        iw, ih = im.size
    w = size_pt * iw / ih
    cy = int(size_pt * EMU_PT)
    cx = int(w * EMU_PT)
    page_w_pt = PAGE_W_MM * 72.0 / 25.4
    x = int((page_w_pt - w) / 2 * EMU_PT)
    y = int((pitch - size_pt) / 2 * EMU_PT)
    rid = _end_mark_rid(doc)
    xml = (
        f'<w:r xmlns:w="{W_NS}" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<w:drawing>'
        f'<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'distT="0" distB="0" distL="0" distR="0" simplePos="0" '
        f'relativeHeight="0" behindDoc="0" locked="0" layoutInCell="0" '
        f'allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page">'
        f'<wp:posOffset>{x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph">'
        f'<wp:posOffset>{y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:wrapNone/>'
        f'<wp:docPr id="{id(p) % 100000}" name="endmark"/>'
        f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:nvPicPr><pic:cNvPr id="1" name="endmark.png"/>'
        f'<pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/>'
        f'<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="{cx}" cy="{cy}"/>'
        f'</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        f'</pic:pic></a:graphicData></a:graphic>'
        f'</wp:anchor></w:drawing></w:r>')
    p._p.append(etree.fromstring(xml))


def add_page(doc, specs, first, bars=None, bars_in=None, bar_offset=0):
    """Write one page. specs: list of dicts with keys
    text, size, bold, italic, indent, right (right-column text),
    right_size, right_bold, right_italic.
    `bars` / `bars_in`: repeat bars [{x, start, end}] over the verse
    lines — outer column (paragraph left border) and inner column
    (anchored image); the verse specs start at index bar_offset
    (after the title/author/form header).
    """
    gapped_outer = _gapped_ends(bars)
    gapped_in = _gapped_ends(bars_in)
    for i, spec in enumerate(specs):
        p = doc.add_paragraph()
        if i == 0:
            p.paragraph_format.page_break_before = not first
        # exact pitch per line (Pages ignores multiple-based spacing for
        # mixed sizes); verse lines share the page base pitch so DE/PT
        # spreads stay aligned
        size = spec.get("size", 16)
        p.paragraph_format.line_spacing = Pt(spec.get("pitch", size * PITCH))
        if spec.get("indent"):
            p.paragraph_format.left_indent = Mm(spec["indent"])
        if spec.get("text"):
            r = p.add_run(spec["text"])
            r.font.size = Pt(spec.get("size", 16))
            r.bold = spec.get("bold", False)
            r.italic = spec.get("italic", False)
        if spec.get("right"):
            p.paragraph_format.tab_stops.add_tab_stop(
                Mm(TEXT_W_MM), WD_TAB_ALIGNMENT.RIGHT)
            r = p.add_run("\t" + spec["right"])
            r.font.size = Pt(spec.get("right_size", spec.get("size", 16)))
            r.bold = spec.get("right_bold", False)
            r.italic = spec.get("right_italic", False)
        # repeat bars covering this verse line: outer column = paragraph
        # left border, inner column = anchored image (hymns 18/33); the
        # closing line of a range followed by the next range gets a
        # shortened image in the same column (visible gap between the
        # two bars, as printed in the source)
        vi = i - bar_offset
        pitch = spec.get("pitch", size * PITCH)
        if (bars is not None and vi >= 0
                and any(b["start"] <= vi <= b["end"] for b in bars)):
            if vi in gapped_outer:
                _bar_image(doc, p, OUTER_BAR_X, pitch - BAR_GAP,
                           name="outerbar")
            else:
                set_left_bar(p)
        if (bars_in is not None and vi >= 0
                and any(b["start"] <= vi <= b["end"] for b in bars_in)):
            _bar_image(doc, p, INNER_BAR_X,
                       pitch - BAR_GAP if vi in gapped_in else pitch,
                       name="innerbar")
        if spec.get("end_mark"):
            _end_mark_image(doc, p, pitch)
    return False  # after the first page, subsequent pages break


def author_only(author_raw, form_raw):
    """Author line text without the form token (which may ride along on
    the same line in the originals)."""
    if not author_raw:
        return None
    a = author_raw
    if form_raw and form_raw in a:
        a = a.replace(form_raw, "")
    return a.strip() or None


def verse_specs(lines, chords, base, fixed=False):
    specs = []
    for i, t in enumerate(lines):
        ch = chords[i] if chords and i < len(chords) else None
        if not t:
            specs.append({"text": "", "size": base})
            continue
        specs.append({"text": t, "size": fit_line_size(t, ch, base, fixed),
                      "pitch": base * PITCH,   # uniform pitch keeps spreads aligned
                      "right": ch, "right_bold": bool(ch),
                      "right_size": fit_line_size(t, ch, base, fixed)})
    return specs


def render_singers(master, path):
    doc = new_doc()
    first = True
    # new booklets right-align the author directly above the form line
    # (user rule 2026-12-10); the original books keep the left-indented
    # author and are reproduced verbatim
    author_right = master["book"].get("author_right", False)
    fixed = master["book"].get("typography") == "fixed"
    min_page = MIN_PAGE_FIXED if fixed else MIN_PAGE
    front = master["book"].get("front_image")
    if front:
        # full-page cover image = page 1 (same page-shift role as
        # front_title: DE page ends up LEFT of its PT page)
        img = os.path.join(os.path.dirname(path) or ".",
                           f"{master['book']['id']}_front.png")
        add_cover_page(doc, build_cover_image(front, img))
        first = False
    # end mark: the source's end-of-hymn glyph, centered, at the end of
    # every hymn (book option "end_mark"; user 2026-12-13). It is one
    # line per hymn end, so it consumes line budget in the fit math.
    end_mark = master["book"].get("end_mark")
    if end_mark:
        doc._end_mark = (end_mark["image"], end_mark.get("size_pt", 14))
        em_extra = 1
    else:
        em_extra = 0
    # front title page (book option "front_title"): shifts the hymn pages
    # by one so that, when folded/ring-bound, each DE page sits LEFT of its
    # PT page (as in the originals: DE on verso, PT on recto)
    front_title = master["book"].get("front_title")
    if front_title:
        # Pages drops space_before at the top of a page: center the
        # title with ~180 pt of blank lines instead
        for _ in range(round(180 / (BASE_SIZE * PITCH))):
            _blank_line(doc)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(front_title)
        r.bold = True
        r.font.size = Pt(18)
        first = False
    # empty pages after the front matter, as found in the source
    # (user rule: blank pages are kept — they serve the alignment)
    for _ in range(master["book"].get("front_blanks", 0)):
        first = add_page(doc, [{"text": "", "size": BASE_SIZE}], first)
    # TOC spread (singers only): DE left / PT right, after the front
    # matter, before the first hymn
    if master["book"].get("toc"):
        first = add_toc_spread(doc, master, first)
    seq = master["book"].get("numbering") == "sequential"
    sections = {s["id"]: s for s in master["book"].get("sections", [])}
    emitted = set()
    for hidx, h in enumerate(master["hymns"], start=1):
        s = h.get("singers")
        if not s:
            continue
        sec = h.get("section")
        if sec in sections and sec not in emitted:
            first = add_section_page(doc, sections[sec]["lines"], first)
            emitted.add(sec)
        for ui, u in enumerate(s["units"]):
            de, pt = u["de"], u["pt"]
            # title: books without per-side labels (the originals) build
            # "N TITLE" from number + title; new books carry ready labels
            # (label_singers / label_de, PT title on the DE side as
            # fallback where the source has no DE title)
            tlabel = {
                "de": (h.get("label_de") or h.get("label_singers")
                       or f"{h['number']} {h['title_de'] or h['title_pt']}"
                       ).strip(),
                "pt": (h.get("label_singers")
                       or f"{h['number']} {h['title_pt']}").strip(),
            }
            if seq:
                # booklet position replaces the source number
                tlabel = {side: renumber_label(tlabel[side], hidx)
                          for side in tlabel}
            # same base size on both sides of the spread (alignment)
            off = u.get("top_offset", 0)   # author-pushed-down spread
            # title wrap compensation (fixed books only): titles are 18 pt
            # constant, so a long label WRAPS (house rule: wrap, never
            # shrink) — when one side wraps more than the other, pad the
            # shorter side with empty title lines right after its title,
            # so the author/form/verses still face across the spread
            # (user 2026-12-11: "as long as the verses align, the
            # wrapping is okay"). wrap_text predicts the Pages wrap —
            # measured match on all 10 titles (2026-12-11).
            if fixed and ui == 0:
                tl = {side: len(wrap_text(tlabel[side], 18)) or 1
                      for side in ("de", "pt")}
                max_tl = max(tl.values())
            else:
                tl = {"de": 1, "pt": 1}
                max_tl = 1

            def hdr_specs(side):
                specs = []
                if ui == 0:
                    if fixed:
                        # top margin above the title = the title's own
                        # height plus half (18 + 9 pt empty line, its
                        # 30.375 pt pitch), harmonious with the page
                        # margins (user 2026-12-11)
                        specs.append({"text": "", "size": 27})
                    tsize = (18 if fixed
                             else s.get(f"title_{side}_size")
                             or fit_title_size(tlabel[side], None))
                    specs.append({"text": tlabel[side], "size": tsize,
                                  "bold": True})
                    # pad to the other side's title line count (see the
                    # tl/max_tl block above)
                    specs.extend({"text": "", "size": tsize}
                                 for _ in range(max_tl - tl[side]))
                    author = s.get(f"author_{side}")
                    if author:
                        asz = FIXED_AUTH if fixed else 16
                        if author_right:
                            # above the form line, same right column
                            spec = {"text": "", "right": author,
                                    "right_size": asz, "right_italic": True}
                            if fixed:
                                spec["size"] = asz   # 10 pt paragraph pitch
                            specs.append(spec)
                        else:
                            specs.append({"text": author, "size": asz,
                                          "italic": True,
                                          "indent": AUTHOR_INDENT_MM})
                    form_raw = (s.get(f"form_{side}_raw")
                                or (f"({s['form_' + side]})"
                                    if s.get(f"form_{side}") else None))
                    if form_raw:
                        fsz = FIXED_FORM if fixed else 14
                        # legacy keeps a 16 pt paragraph (18 pt pitch)
                        # around the 14 pt form, as in the originals
                        spec = {"text": "", "right": form_raw,
                                "right_size": fsz, "right_italic": True}
                        if fixed:
                            spec["size"] = fsz
                        specs.append(spec)
                    # prose note (meta zone): small lines below the form,
                    # on the side the source prints it
                    if h.get(f"note_{side}"):
                        nsz = FIXED_NOTE if fixed else NOTE_SIZE
                        specs.extend(note_specs(h[f"note_{side}"], nsz))
                return specs
            hdr = {side: sum(spec_lines(sp) for sp in hdr_specs(side)) + off
                   for side in ("de", "pt")}
            # title-only header (no author/form/capo/note): the first
            # verse line would sit flush under the title — one empty
            # verse line between them (user 2026-12-11: ORAÇÃO)
            title_only = {
                side: (fixed and ui == 0
                       and not s.get(f"author_{side}")
                       and not (s.get(f"form_{side}_raw")
                                or s.get(f"form_{side}"))
                       and not h.get("capo")
                       and not h.get(f"note_{side}"))
                for side in ("de", "pt")}
            if fixed:
                # singers, fixed books: 16 pt constant — an overfull hymn
                # flows onto the next spread instead of shrinking
                # (user 2026-12-13)
                base = BASE_SIZE
            else:
                base = min(fit_page_size(len(de) + title_only["de"]
                                         + em_extra,
                                         hdr["de"], min_page=min_page),
                           fit_page_size(len(pt) + title_only["pt"]
                                         + em_extra,
                                         hdr["pt"], min_page=min_page))
            # paired-spread flow (user rule 2026-12-11): a unit that
            # overflows its first page continues on the NEXT spread,
            # out-side left / PT right, until the hymn ends — not
            # all-DE-then-all-PT (which a natural Pages overflow does).
            # Capacity = the largest n with hdr + n*pitch fitting the
            # page (the fit_page_size inequality), per side (headers
            # differ); the title-only blank counts as one line.
            pitch = base * PITCH
            # cover books (zero-margin cover section): Pages renders
            # pageBreakBefore pages from the TOP OF THE PAGE, so the
            # continuation pages carry the hymn-page 27 pt top spacer
            # (see below) — it consumes budget. No-cover books start
            # at the top margin and keep the full capacity (their
            # committed output is untouched).
            cont_top = 27 * PITCH if front else 0
            cap_next = int((AVAIL_H - FIT_SAFETY - cont_top) // pitch)
            cap1 = {side: int((AVAIL_H - FIT_SAFETY - hdr[side]) // pitch)
                    for side in ("de", "pt")}
            ch = {
                side: _chunk_split(len(u[side]) + (1 if title_only[side]
                                                   else 0) + em_extra,
                                   cap1[side], cap_next)
                for side in ("de", "pt")}
            if fixed and any(len(ch[side]) == 2 for side in ("de", "pt")):
                # even two-page split (user rule 2026-12-14): both sides
                # must break at the SAME line to keep the spread
                # line-aligned; the EN/PT lists mirror each other (same
                # length, same stanza blanks), so the split point is
                # computed per side and adopted only if they agree and
                # the line is a verse on both sides.
                twos = [side for side in ("de", "pt") if len(ch[side]) == 2]
                k = None
                for side in twos:
                    kk = _balanced_split_k(u[side],
                                           min(cap1[s] for s in twos),
                                           cap_next, bool(title_only[side]),
                                           em_extra)
                    if k is None:
                        k = kk
                    elif kk != k:
                        k = None
                if k is not None and all(
                        len(u[side]) > k and u[side][k]
                        for side in ("de", "pt")):
                    for side in twos:
                        t = 1 if title_only[side] else 0
                        L = len(u[side])
                        ch[side] = [(0, k + t),
                                    (k + t, L + t + em_extra)]
            n_spreads = max(len(ch["de"]), len(ch["pt"]))
            if n_spreads == 1:
                # single spread — the original path, unchanged
                for side in ("de", "pt"):
                    lines = u[side]
                    specs = [{"text": "", "size": BASE_SIZE}
                             for _ in range(off // 18)]
                    specs.extend(hdr_specs(side))
                    if title_only[side]:
                        specs.append({"text": "", "size": BASE_SIZE,
                                      "pitch": base * PITCH})
                    specs.extend(verse_specs(lines, None, base))
                    if end_mark:
                        specs.append({"text": "", "size": BASE_SIZE,
                                      "end_mark": True})
                    # repeat bars: PT page gets `bars`, DE page `bars_de`
                    # (the originals carry bars on the PT side only)
                    first = add_page(doc, specs, first,
                                     bars=(u.get("bars") if side == "pt"
                                           else u.get("bars_de")),
                                     bars_in=(u.get("bars_in")
                                              if side == "pt" else None),
                                     bar_offset=len(specs) - len(lines)
                                     - (1 if end_mark else 0))
            else:
                # overflow: paired sub-spreads; continuation pages are
                # headerless flow, bars remapped per chunk
                for i in range(n_spreads):
                    for side in ("de", "pt"):
                        if i >= len(ch[side]):
                            # the other side overran: a blank page keeps
                            # the pairing (blank pages are kept)
                            first = add_page(doc, [{"text": "",
                                                    "size": BASE_SIZE}],
                                             first)
                            continue
                        a, b = ch[side][i]
                        to_blank = bool(i == 0 and title_only[side])
                        n_slots = len(u[side]) + (1 if title_only[side]
                                                  else 0) + em_extra
                        va, vb = _chunk_window(a, b, n_slots,
                                               title_only[side],
                                               bool(end_mark
                                                    and i == len(ch[side]) - 1))
                        chunk_lines = u[side][va:vb]
                        specs = []
                        if i == 0:
                            specs.extend({"text": "", "size": BASE_SIZE}
                                         for _ in range(off // 18))
                            specs.extend(hdr_specs(side))
                            if to_blank:
                                specs.append({"text": "", "size": BASE_SIZE,
                                              "pitch": pitch})
                        elif front:
                            # the hymn-page 27 pt top spacer: cover books
                            # (zero-margin cover section) make Pages render
                            # pageBreakBefore pages from the TOP OF THE
                            # PAGE, so without it the continuation's first
                            # line lands at y≈0 instead of the house title
                            # y≈30.26 (POC-verified 2026-12-13, tmp/pocD)
                            specs.append({"text": "", "size": 27})
                        specs.extend(verse_specs(chunk_lines, None, base))
                        # the end mark rides the LAST chunk of each side
                        em_here = bool(end_mark and i == len(ch[side]) - 1)
                        if em_here:
                            specs.append({"text": "", "size": BASE_SIZE,
                                          "end_mark": True})
                        if side == "pt":
                            cbars = _chunk_bars(u.get("bars"), va, vb)
                            cbin = _chunk_bars(u.get("bars_in"), va, vb)
                            if fixed and i == len(ch[side]) - 1:
                                # page-2 bar rule (user rule 2026-12-14):
                                # the first stanza's bars also ride the
                                # first verse of the continuation page
                                cbars += _chunk_bars(
                                    _copy_first_verse_bars(
                                        u.get("bars"), u[side], va, vb),
                                    va, vb)
                                cbin += _chunk_bars(
                                    _copy_first_verse_bars(
                                        u.get("bars_in"), u[side],
                                        va, vb),
                                    va, vb)
                        else:
                            cbars = _chunk_bars(u.get("bars_de"), va, vb)
                            cbin = None
                        first = add_page(doc, specs, first, bars=cbars,
                                         bars_in=cbin,
                                         bar_offset=len(specs)
                                         - len(chunk_lines)
                                         - (1 if em_here else 0))
    # blank page(s) after the last hymn (book option "back_blanks") so the
    # final text has a page behind it, as in the originals
    for _ in range(master["book"].get("back_blanks", 0)):
        first = add_page(doc, [{"text": "", "size": BASE_SIZE}], first)
    doc.save(path)
    return path


def render_musicians(master, path):
    doc = new_doc()
    first = True
    fixed = master["book"].get("typography") == "fixed"
    min_page = MIN_PAGE_FIXED if fixed else MIN_PAGE
    front = master["book"].get("front_image")
    if front:
        img = os.path.join(os.path.dirname(path) or ".",
                           f"{master['book']['id']}_front.png")
        add_cover_page(doc, build_cover_image(front, img))
        first = False
    # end mark: one line per hymn end (see render_singers)
    end_mark = master["book"].get("end_mark")
    if end_mark:
        doc._end_mark = (end_mark["image"], end_mark.get("size_pt", 14))
        em_extra = 1
    else:
        em_extra = 0
    # empty pages after the front matter, as found in the source
    # (user rule: blank pages are kept — they serve the alignment)
    for _ in range(master["book"].get("front_blanks", 0)):
        first = add_page(doc, [{"text": "", "size": BASE_SIZE}], first)
    seq = master["book"].get("numbering") == "sequential"
    sections = {s["id"]: s for s in master["book"].get("sections", [])}
    emitted = set()
    for hidx, h in enumerate(master["hymns"], start=1):
        m = h.get("musicians")
        if not m:
            continue
        sec = h.get("section")
        if sec in sections and sec not in emitted:
            first = add_section_page(doc, sections[sec]["lines"], first)
            emitted.add(sec)
        for ui, unit in enumerate(m["units"]):
            lines = [l["text"] for l in unit["lines"]]
            chords = [l["chord"] for l in unit["lines"]]
            bars = unit.get("bars")
            bars_in = unit.get("bars_in")
            off = unit.get("top_offset", 0)   # author-pushed-down page

            def hdr_specs():
                specs = []
                if ui == 0:
                    if fixed:
                        # top margin above the title = title height +
                        # half (see render_singers' hdr_specs)
                        specs.append({"text": "", "size": 27})
                    # books with ready labels (new books) keep the
                    # annotation in the title ("33 PAPAI VELHO (2x)");
                    # the originals build "N. TITLE"
                    if seq:
                        # booklet position replaces the source number
                        tlabel = renumber_label(
                            h.get("label")
                            or f"{h['number']}. {h['title_pt']}",
                            hidx, dotted=True)
                    elif h.get("label"):
                        tlabel = h["label"]
                        if h.get("number") is not None:
                            tlabel = tlabel.replace(
                                f"{h['number']} ", f"{h['number']}. ", 1)
                    else:
                        tlabel = f"{h['number']}. {h['title_pt']}"
                    # fixed: 18 pt constant — a too-long title wraps
                    # naturally instead of shrinking
                    tsize = (18 if fixed
                             else m.get("title_size")
                             or fit_title_size(tlabel, None))
                    spec = {"text": tlabel, "size": tsize, "bold": True}
                    # Key placement (as in the originals):
                    #  - title fits one line AND key fits beside it:
                    #    same line;
                    #  - title fits one line but not with the key: key
                    #    gets its own right-aligned line;
                    #  - title wraps: key rides the last title line (tab).
                    t_w = text_w(tlabel, bold=True) * tsize
                    key_w = (text_w(h["key"], bold=True) * 16
                             if h["key"] else 0)
                    fits_line = t_w <= AVAIL_W
                    if h["key"] and fits_line and t_w + 4 + key_w > AVAIL_W:
                        specs.append(spec)
                        # the original renders the displaced key
                        # left-aligned
                        specs.append({"text": h["key"], "size": 16,
                                      "bold": True})
                    else:
                        if h["key"]:
                            spec.update({"right": h["key"],
                                         "right_size": 16,
                                         "right_bold": True})
                        specs.append(spec)
                    form_raw = (m.get("form_raw")
                                or (f"({m['form']})" if m.get("form")
                                    else None))
                    author = author_only(m.get("author"), form_raw)
                    together = (m.get("author") and form_raw
                                and form_raw in m["author"])
                    asz = FIXED_AUTH if fixed else 16
                    fsz = FIXED_FORM if fixed else 14
                    if author:
                        aspec = {"text": author, "size": asz, "italic": True,
                                 "indent": AUTHOR_INDENT_MM}
                        if together:
                            aspec.update({"right": form_raw,
                                          "right_size": fsz,
                                          "right_italic": True})
                        specs.append(aspec)
                    if form_raw and not together:
                        fspec = {"text": "", "right": form_raw,
                                 "right_size": fsz, "right_italic": True}
                        if fixed:
                            fspec["size"] = fsz
                        specs.append(fspec)
                    if h["capo"]:
                        cspec = {"text": "",
                                 "right": f"CAPO {h['capo']}",
                                 "right_size": FIXED_CAPO if fixed else 12,
                                 "right_bold": True}
                        if fixed:
                            cspec["size"] = FIXED_CAPO
                        specs.append(cspec)
                    # prose note (meta zone), PT then DE on the single page
                    for key in ("note_pt", "note_de"):
                        if h.get(key):
                            nsz = FIXED_NOTE if fixed else NOTE_SIZE
                            specs.extend(note_specs(h[key], nsz))
                return specs
            # title-only header: one empty verse line between the title
            # and the first line (see render_singers; user 2026-12-11:
            # ORAÇÃO)
            title_only = (fixed and ui == 0
                          and not m.get("author")
                          and not (m.get("form_raw") or m.get("form"))
                          and not h.get("capo")
                          and not h.get("note_pt")
                          and not h.get("note_de"))
            hdr = sum(spec_lines(sp) for sp in hdr_specs()) + off
            n = len(lines) + (1 if title_only else 0) + em_extra
            if fixed:
                # musicians, fixed books: a hymn never flips to a third
                # page (user 2026-12-13) — 16 pt on 1 or 2 pages, 15 pt
                # on 2 pages only when 16 pt needs them both; the legacy
                # one-page fit is the last resort for a >2-page hymn.
                p16 = BASE_SIZE * PITCH
                cf16 = int((AVAIL_H - FIT_SAFETY - hdr) // p16)
                # second-page capacity: cover-book continuations carry the
                # 27 pt top spacer (see the chunk loop below)
                cont_top = 27 * PITCH if front else 0
                cn16 = int((AVAIL_H - FIT_SAFETY - cont_top) // p16)
                p15 = MIN_PAGE_FIXED * PITCH
                cf15 = int((AVAIL_H - FIT_SAFETY - hdr) // p15)
                cn15 = int((AVAIL_H - FIT_SAFETY - cont_top) // p15)
                if n <= cf16:
                    base, chunks = BASE_SIZE, [(0, n)]
                elif n <= cf16 + cn16:
                    base = BASE_SIZE
                    chunks = _chunk_split(n, cf16, cn16)
                elif n <= cf15 + cn15:
                    base = MIN_PAGE_FIXED
                    chunks = _chunk_split(n, cf15, cn15)
                else:
                    base = fit_page_size(n, hdr, min_page=min_page)
                    chunks = [(0, n)]
                if len(chunks) == 2:
                    # even two-page split (user rule 2026-12-14)
                    k = _balanced_split_k(lines,
                                          cf16 if base == BASE_SIZE
                                          else cf15,
                                          cn16 if base == BASE_SIZE
                                          else cn15,
                                          bool(title_only), em_extra)
                    if k is not None:
                        t = 1 if title_only else 0
                        chunks = [(0, k + t), (k + t, n)]
            else:
                base = fit_page_size(n, hdr, min_page=min_page)
                chunks = [(0, n)]
            for i, (a, b) in enumerate(chunks):
                to_blank = bool(i == 0 and title_only)
                va, vb = _chunk_window(a, b, n, title_only,
                                       bool(end_mark
                                            and i == len(chunks) - 1))
                chunk_lines = lines[va:vb]
                specs = [{"text": "", "size": BASE_SIZE}
                         for _ in range(off // 18) if i == 0]
                if i == 0:
                    specs.extend(hdr_specs())
                    if to_blank:
                        specs.append({"text": "", "size": BASE_SIZE,
                                      "pitch": base * PITCH})
                elif len(chunks) > 1 and front:
                    # hymn-page 27 pt top spacer (cover books render
                    # pageBreakBefore pages from the top of the page —
                    # see the singers flow branch, POC-verified 2026-12-13)
                    specs.append({"text": "", "size": 27})
                chord_win = chords
                if fixed and len(chunks) > 1 and i == len(chunks) - 1:
                    # page-2 chord rule (user rule 2026-12-14): the first
                    # verse landing on the continuation page carries the
                    # hymn's first-verse chords, line for line
                    chord_win = _apply_page2_chords(lines, chords, va, vb)
                specs.extend(verse_specs(chunk_lines, chord_win[va:vb],
                                         base, fixed=fixed))
                # the end mark rides the last chunk of the hymn
                em_here = bool(end_mark and i == len(chunks) - 1)
                if em_here:
                    specs.append({"text": "", "size": BASE_SIZE,
                                  "end_mark": True})
                if len(chunks) > 1:
                    cbars = _chunk_bars(bars, va, vb)
                    cbin = _chunk_bars(bars_in, va, vb)
                    if fixed and i == len(chunks) - 1:
                        # page-2 bar rule (user rule 2026-12-14): the
                        # first stanza's bars also ride the first verse
                        # of the continuation page
                        cbars += _chunk_bars(
                            _copy_first_verse_bars(bars, lines, va, vb),
                            va, vb)
                        cbin += _chunk_bars(
                            _copy_first_verse_bars(bars_in, lines, va, vb),
                            va, vb)
                else:
                    cbars, cbin = bars, bars_in
                first = add_page(doc, specs, first, bars=cbars, bars_in=cbin,
                                 bar_offset=len(specs) - len(chunk_lines)
                                 - (1 if em_here else 0))
        for _ in range(m.get("blank_after", 0)):
            first = add_page(doc, [{"text": "", "size": BASE_SIZE}], first)
    # blank page(s) after the last hymn (book option "back_blanks"), so
    # the final text has a page behind it, as in the originals
    for _ in range(master["book"].get("back_blanks", 0)):
        first = add_page(doc, [{"text": "", "size": BASE_SIZE}], first)
    doc.save(path)
    return path


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    master_path, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    master = json.load(open(master_path, encoding="utf-8"))
    book_id = master["book"]["id"]
    p1 = render_singers(master, os.path.join(out_dir, f"{book_id}_singers.docx"))
    p2 = render_musicians(master, os.path.join(out_dir, f"{book_id}_musicians.docx"))
    print(f"wrote {p1}")
    print(f"wrote {p2}")


if __name__ == "__main__":
    main()
