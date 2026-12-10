#!/usr/bin/env python3
"""Render master data into .docx files for both booklet types.

Usage:
    python3 render_booklets.py MASTER_JSON OUT_DIR

Produces:
    OUT_DIR/<book-id>_singers.docx     (translated booklets, DE/EN + PT)
    OUT_DIR/<book-id>_musicians.docx   (Portuguese + chords)

The DOCX files are opened by Pages 15+ and exported to .pages / PDF
(see pages_convert.py). Cover, TOC and back pages are NOT generated — they
come from the design template (open question in pipeline/README.md).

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
"""

import json
import math
import os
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


def fit_line_size(text, chord, base):
    """Shrink one line (lyric + optional right chord) to fit the width."""
    if not text:
        return 0
    wpt = text_w(text)
    if chord:
        wpt += text_w(chord, bold=True) + CHORD_GAP
    s = base * AVAIL_W / (wpt * base)  # = AVAIL_W / wpt, size at which it fits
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


def fit_page_size(n_lines, header_pts, base=BASE_SIZE):
    """Shrink the page base size until all verse lines fit vertically."""
    s = base
    while s > MIN_PAGE and (header_pts + n_lines * s * PITCH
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


def note_specs(note):
    """Prose note (meta zone) -> small left-aligned lines, wrapped."""
    return [{"text": t, "size": NOTE_SIZE, "pitch": NOTE_SIZE * PITCH}
            for t in wrap_text(note, NOTE_SIZE)]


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

    Pages renders the paragraph's left border at a fixed x=47 pt (it
    ignores the border space), so all bars normalize to that column —
    the originals were hand-drawn at 38-50 pt anyway.
    """
    pPr = p._p.get_or_add_pPr()
    pBdr = etree.SubElement(pPr, f"{{{W_NS}}}pBdr")
    left = etree.SubElement(pBdr, f"{{{W_NS}}}left")
    left.set(f"{{{W_NS}}}val", "single")
    left.set(f"{{{W_NS}}}sz", "16")        # 16/8 = 2 pt
    left.set(f"{{{W_NS}}}space", "100")    # ignored by Pages (fixed x=47)
    left.set(f"{{{W_NS}}}color", "000000")


def add_page(doc, specs, first, bars=None, bar_offset=0):
    """Write one page. specs: list of dicts with keys
    text, size, bold, italic, indent, right (right-column text),
    right_size, right_bold, right_italic.
    `bars`: repeat bars [{x, start, end}] over the verse lines; the verse
    specs start at index bar_offset (after the title/author/form header).
    """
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
        # repeat bar covering this verse line (only one per line is
        # renderable; the extractor reports nested bars)
        vi = i - bar_offset
        if (bars is not None and vi >= 0
                and any(b["start"] <= vi <= b["end"] for b in bars)):
            set_left_bar(p)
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


def verse_specs(lines, chords, base):
    specs = []
    for i, t in enumerate(lines):
        ch = chords[i] if chords and i < len(chords) else None
        if not t:
            specs.append({"text": "", "size": base})
            continue
        specs.append({"text": t, "size": fit_line_size(t, ch, base),
                      "pitch": base * PITCH,   # uniform pitch keeps spreads aligned
                      "right": ch, "right_bold": bool(ch),
                      "right_size": fit_line_size(t, ch, base)})
    return specs


def render_singers(master, path):
    doc = new_doc()
    first = True
    # new booklets right-align the author directly above the form line
    # (user rule 2026-12-10); the original books keep the left-indented
    # author and are reproduced verbatim
    author_right = master["book"].get("author_right", False)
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
    sections = {s["id"]: s for s in master["book"].get("sections", [])}
    emitted = set()
    for h in master["hymns"]:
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
            # same base size on both sides of the spread (alignment)
            off = u.get("top_offset", 0)   # author-pushed-down spread

            def hdr_specs(side):
                specs = []
                if ui == 0:
                    tsize = s.get(f"title_{side}_size")
                    specs.append({"text": tlabel[side],
                                  "size": tsize or fit_title_size(
                                      tlabel[side], None),
                                  "bold": True})
                    author = s.get(f"author_{side}")
                    if author:
                        if author_right:
                            # above the form line, same right column
                            specs.append({"text": "", "right": author,
                                          "right_size": 16,
                                          "right_italic": True})
                        else:
                            specs.append({"text": author, "size": 16,
                                          "italic": True,
                                          "indent": AUTHOR_INDENT_MM})
                    form_raw = (s.get(f"form_{side}_raw")
                                or (f"({s['form_' + side]})"
                                    if s.get(f"form_{side}") else None))
                    if form_raw:
                        specs.append({"text": "", "right": form_raw,
                                      "right_size": 14, "right_italic": True})
                    # prose note (meta zone): small lines below the form,
                    # on the side the source prints it
                    if h.get(f"note_{side}"):
                        specs.extend(note_specs(h[f"note_{side}"]))
                return specs
            hdr = {side: sum(spec_lines(sp) for sp in hdr_specs(side)) + off
                   for side in ("de", "pt")}
            base = min(fit_page_size(len(de), hdr["de"]),
                       fit_page_size(len(pt), hdr["pt"]))
            for side in ("de", "pt"):
                lines = u[side]
                specs = [{"text": "", "size": BASE_SIZE}
                         for _ in range(off // 18)]
                specs.extend(hdr_specs(side))
                specs.extend(verse_specs(lines, None, base))
                # repeat bars: PT page gets `bars`, DE page `bars_de`
                # (the originals carry bars on the PT side only)
                first = add_page(doc, specs, first,
                                 bars=(u.get("bars") if side == "pt"
                                       else u.get("bars_de")),
                                 bar_offset=len(specs) - len(lines))
    # blank page(s) after the last hymn (book option "back_blanks") so the
    # final text has a page behind it, as in the originals
    for _ in range(master["book"].get("back_blanks", 0)):
        first = add_page(doc, [{"text": "", "size": BASE_SIZE}], first)
    doc.save(path)
    return path


def render_musicians(master, path):
    doc = new_doc()
    first = True
    sections = {s["id"]: s for s in master["book"].get("sections", [])}
    emitted = set()
    for h in master["hymns"]:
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
            off = unit.get("top_offset", 0)   # author-pushed-down page

            def hdr_specs():
                specs = []
                if ui == 0:
                    # books with ready labels (new books) keep the
                    # annotation in the title ("33 PAPAI VELHO (2x)");
                    # the originals build "N. TITLE"
                    if h.get("label"):
                        tlabel = h["label"]
                        if h.get("number") is not None:
                            tlabel = tlabel.replace(
                                f"{h['number']} ", f"{h['number']}. ", 1)
                    else:
                        tlabel = f"{h['number']}. {h['title_pt']}"
                    tsize = m.get("title_size") or fit_title_size(
                        tlabel, None)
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
                    if author:
                        aspec = {"text": author, "size": 16, "italic": True,
                                 "indent": AUTHOR_INDENT_MM}
                        if together:
                            aspec.update({"right": form_raw,
                                          "right_size": 14,
                                          "right_italic": True})
                        specs.append(aspec)
                    if form_raw and not together:
                        specs.append({"text": "", "right": form_raw,
                                      "right_size": 14,
                                      "right_italic": True})
                    if h["capo"]:
                        specs.append({"text": "",
                                      "right": f"CAPO {h['capo']}",
                                      "right_size": 12, "right_bold": True})
                    # prose note (meta zone), PT then DE on the single page
                    for key in ("note_pt", "note_de"):
                        if h.get(key):
                            specs.extend(note_specs(h[key]))
                return specs
            hdr = sum(spec_lines(sp) for sp in hdr_specs()) + off
            base = fit_page_size(len(lines), hdr)
            specs = [{"text": "", "size": BASE_SIZE}
                     for _ in range(off // 18)]
            specs.extend(hdr_specs())
            specs.extend(verse_specs(lines, chords, base))
            first = add_page(doc, specs, first, bars=bars,
                             bar_offset=len(specs) - len(lines))
        for _ in range(m.get("blank_after", 0)):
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
