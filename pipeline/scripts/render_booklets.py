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


def fit_page_size(n_lines, header_pts, base=BASE_SIZE):
    """Shrink the page base size until all verse lines fit vertically."""
    s = base
    while s > MIN_PAGE and header_pts + n_lines * s * PITCH > AVAIL_H:
        s -= 0.5
    return s


def header_points(has_title, has_author=False, has_form=False, has_capo=False):
    pts = 0.0
    if has_title:
        pts += 18 * PITCH
    if has_author:
        pts += BASE_SIZE * PITCH
    if has_form:
        pts += 14 * PITCH
    if has_capo:
        pts += 12 * PITCH
    return pts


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
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(180)
        r = p.add_run(front_title)
        r.bold = True
        r.font.size = Pt(18)
        first = False
    for h in master["hymns"]:
        s = h.get("singers")
        if not s:
            continue
        for ui, u in enumerate(s["units"]):
            de, pt = u["de"], u["pt"]
            # same base size on both sides of the spread (alignment)
            off = u.get("top_offset", 0)   # author-pushed-down spread
            hdr = header_points(ui == 0,
                                ui == 0 and bool(s.get("author_de")),
                                ui == 0 and bool(s.get("form_de")))
            base = min(fit_page_size(len(de), hdr + off),
                       fit_page_size(len(pt), off +
                                      header_points(ui == 0,
                                                    ui == 0 and bool(
                                                        s.get("author_pt")),
                                                    ui == 0 and bool(
                                                        s.get("form_pt")))))
            for side in ("de", "pt"):
                lines = u[side]
                specs = []
                for _ in range(off // 18):
                    specs.append({"text": "", "size": BASE_SIZE})
                if ui == 0:
                    title = h["title_de"] if side == "de" else h["title_pt"]
                    tlabel = f"{h['number']} {title}"
                    tsize = s.get(f"title_{side}_size")
                    specs.append({"text": tlabel,
                                  "size": tsize or fit_title_size(tlabel,
                                                                  None),
                                  "bold": True})
                    author = s["author_de"] if side == "de" else s["author_pt"]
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
                specs.extend(verse_specs(lines, None, base))
                # repeat bars only on the PT side (as in the originals)
                first = add_page(doc, specs, first,
                                 bars=(u.get("bars") if side == "pt" else None),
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
    for h in master["hymns"]:
        m = h.get("musicians")
        if not m:
            continue
        for ui, unit in enumerate(m["units"]):
            lines = [l["text"] for l in unit["lines"]]
            chords = [l["chord"] for l in unit["lines"]]
            bars = unit.get("bars")
            off = unit.get("top_offset", 0)   # author-pushed-down page
            hdr = header_points(ui == 0, ui == 0 and bool(m.get("author")),
                                ui == 0 and bool(m.get("form")),
                                ui == 0 and bool(h.get("capo")))
            base = fit_page_size(len(lines), hdr + off)
            specs = []
            for _ in range(off // 18):
                specs.append({"text": "", "size": BASE_SIZE})
            if ui == 0:
                tlabel = f"{h['number']}. {h['title_pt']}"
                tsize = m.get("title_size") or 18
                spec = {"text": tlabel, "size": tsize, "bold": True}
                # Key placement (as in the originals):
                #  - title fits one line AND key fits beside it: same line;
                #  - title fits one line but not with the key: key gets its
                #    own right-aligned line;
                #  - title wraps: key rides the last title line (tab).
                t_w = text_w(tlabel, bold=True) * tsize
                key_w = text_w(h["key"], bold=True) * 16 if h["key"] else 0
                fits_line = t_w <= AVAIL_W
                if h["key"] and fits_line and t_w + 4 + key_w > AVAIL_W:
                    specs.append(spec)
                    # the original renders the displaced key left-aligned
                    specs.append({"text": h["key"], "size": 16, "bold": True})
                else:
                    if h["key"]:
                        spec.update({"right": h["key"], "right_size": 16,
                                     "right_bold": True})
                    specs.append(spec)
                form_raw = m.get("form_raw") or (f"({m['form']})"
                                                 if m.get("form") else None)
                author = author_only(m.get("author"), form_raw)
                together = (m.get("author") and form_raw
                            and form_raw in m["author"])
                if author:
                    aspec = {"text": author, "size": 16, "italic": True,
                             "indent": AUTHOR_INDENT_MM}
                    if together:
                        aspec.update({"right": form_raw, "right_size": 14,
                                      "right_italic": True})
                    specs.append(aspec)
                if form_raw and not together:
                    specs.append({"text": "", "right": form_raw,
                                  "right_size": 14, "right_italic": True})
                if h["capo"]:
                    specs.append({"text": "", "right": f"CAPO {h['capo']}",
                                  "right_size": 12, "right_bold": True})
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
