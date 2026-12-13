#!/usr/bin/env python3
"""Extract the GG.pdf source (Vós sois baliza, S.R. Germano Guilherme)
into a master JSON.

Usage:
    python3 extract_gg.py SOURCE_PDF OUT_MASTER_JSON

Source model (all 30 pages probed 2026-12-13, span-level dumps):
- A4, 30 pp; 62 printed headers collapse to 52 hymns: hymns 11–20 are
  printed TWICE (block A pp. 5–9, block B pp. 10–14) with real
  line-level differences; the merged canon is the curation table MERGE
  (user rulings 2026-12-13, every line page-verified).
- Header: "NN – Title" at x=36; the key rides the same line — either a
  separate span at x >= 100 (142.3/177.6/184.4/213.2/241.3) or inline
  after a >=2-space run in the title span ("27 – Cruzeiro  Bm",
  "41 – A Sempre Virgem Maria  Gm ou G#m"). Key forms seen:
  "G maj (a capela)", "Amaj (G capo2)", "Gm (Em capo3)", "FA (E capo 1)
  (D capo 3) (C capo5)..", "Gm ou G#m", "Cm (Am capo3)", ... — kept
  VERBATIM on the title (user rule 2026-12-13); the CAPO line carries
  the capo of the retained chord group (KEY_CAPO table, user-approved).
- Chord material: any span starting at x >= X_CHORD (100), or any span
  (even at x=36) whose text is a full chord ("Am / C" — block B prints
  some chords as separate spans in the text column). A lyric span may
  also carry the chord inline at its right end
  ("...brilho do amor     D7/C/D7"). Two chord groups on one line
  (gap > 30 pt between spans) = the capo case (hymn 15: original group
  at x≈248.5, capo group at x≈319.5) — CHORDS_CAPO_ONLY keeps the
  capo-side (rightmost) group only (user rule 2026-12-13). Mark spans
  ("!!", "C !") travel with their line's chords as printed.
- The Wingdings private-use glyph \uf059 is the end-of-hymn mark (the
  pending star/sun/moon todo) — filtered, not a lyric character.
  49 glyphs for 43 hymn numbers: 13/14/17/18/19/20 carry it in BOTH
  prints, 11/12/15/16 only in the B print; MISSING on hymns 1–8 and
  10. It rides just past the last word (x 76–138.7, not centered).
- Lyric-column mark lines ("***", hymn 16-A) are kept as lines and
  dropped by MERGE.
- No per-hymn authors (the source has only the book-level
  "GERMANO GUILHERME" line at the top of p1 — dropped, book-level).
- Repeat bars: hand-drawn vertical strokes left of the lyrics
  (x 29.7–45.4, all of them; x is NOT a reliable column marker in this
  source). The OUTER bar is a single stroke; the INNER bar is drawn as
  a DOUBLE stroke (two parallel lines ~2–3 pt apart, same y range) —
  strokes with >=70 % y overlap and dx <= DOUBLE_DX merge into one
  bar. A bar whose y range sits inside another bar's is the inner one
  (bars_in); the rest are outer (bars). Adjacent outer bars (next
  starts at end+1) render with a 5 pt gap (BAR_GAP, all books).
- Stanza break: y-gap > 1.6x the median pitch.

English text: the source carries no EN. `EN_TEXT` / `EN_TITLES` below
are the translation tables (line-for-line, drafted → user-approved →
baked, same workflow as DE_TEXT/DE_TITLES in extract_sammelmappe.py);
the renderer never guesses a line or a title.
"""

import json
import re
import sys

import fitz

# a chord: A-G (+#/b) (maj/m/M7/7/dim/aug), optionally "/"-chained
_CH = r"[A-G](?:#|b)?(?:maj|Maj|m|M7|7|dim|aug)?"
CHORD_RE = re.compile(rf"^(?:{_CH})(?:\s*/\s*{_CH})*$")
HEADER_RE = re.compile(r"^(\d{1,2})\s*[–—-]\s*(.*)$")
X_CHORD = 100.0    # spans starting at/after this x are chord material
Y_TOL = 2.0        # spans closer than this y are one line
GROUP_GAP = 30.0   # x gap that splits one line's chord material into groups
DOUBLE_DX = 4.0    # max dx of the two strokes of a double (inner) bar
BAR_TOL = 3.0      # bar->line mapping tolerance (line tops vs bar y range)

# merged canon for the duplicated hymns 11–20 (block A = first print
# pp. 5–9, block B = second print pp. 10–14). User rulings 2026-12-13,
# line-by-line against the page dumps:
#   11 -> B  ("Deus do Céu" over A's "Deus do céu")
#   12 -> B  (B's corrected lines; B's closing stanza; "D !" chord kept)
#   13 -> A  (A's four closing lines)
#   14 -> B  ("À nossa Mãe", "Ela enche seu coração de todo primor.";
#             the "C !" chord kept; no closing chord — the lone "D"
#             near the 14/15 boundary is hymn 15's key, never 14's)
#   15 -> B  (B's one-line "Por todos Vossos filhos Ela roga e tem
#             amor."), chords from A: the capo-side group only
#             (CHORDS_CAPO_ONLY) with the "!!" mark before "F / Am"
#   16 -> A  (A's "para nossa Mãe receber" + "A7 / Dm" over B's
#             "A nossa Mãe receber" + "A4 / Dm"); the stray "***" line
#             dropped
#   17 -> B  (B's "Quem segue nesta estrada" over A's "Quem seguir";
#             both prints already carry the repeated closing stanza)
#   18 -> B  (A and B are line-for-line identical as printed — the
#             merge is a no-op kept for uniformity)
#   19, 20 -> A (A and B identical as printed)
MERGE = {
    11: {"copy": "B"},
    12: {"copy": "B"},
    13: {"copy": "A"},
    14: {"copy": "B"},
    15: {"copy": "B", "chords_from": "A"},
    16: {"copy": "A", "strip": ["***"]},
    17: {"copy": "B"},
    18: {"copy": "B"},
    19: {"copy": "A"},
    20: {"copy": "A"},
}

# hymns whose header carries a capo and print TWO chord groups: keep
# only the capo-side group (the rightmost group) — user rule
# 2026-12-13 (hymn 15: original D-group at x≈248.5 dropped, capo
# C-group at x≈319.5 kept, the "!!" mark travels).
CHORDS_CAPO_ONLY = {15}

# hymns that print the MAIN chord group (the side to sing) at left and
# a PARENTHESIZED alternative group at right (26/27/30/39: the
# original-key alternative; 52: the "(capo 2 : …)" alternative):
# keep the leftmost (main) group, drop the parenthesized one.
# 26/27: "Am / C" + "(Bm /D)"; 30: "Am" + "(Cm)"; 39: "Em / B7 / Em"
# + "(Gm / D7 / Gm)"; 52: "Em / B7 / Em" + "(capo 2 : Dm / A4 / Dm …".
CHORDS_KEEP_LEFT = {26, 27, 30, 39, 52}

# key/capo per hymn (user-approved before the master is written — same
# workflow as the EN titles): key = the original key exactly as
# printed in the header (incl. "ou" alternatives), capo = the retained
# capo-side group's number (None when the printed group is the
# original key's). Filled in Step 5 after the QA draft.
KEY_CAPO = {}

# ---------------------------------------------------------------- source

def page_spans(doc, pno):
    """All non-empty spans of a page as (y, x, text, idx) sorted by
    (y, x, idx). The end-of-hymn mark (Wingdings private-use area) is
    filtered — it is the pending star/sun/moon todo, not a lyric."""
    out = []
    for bi, b in enumerate(doc[pno].get_text("dict")["blocks"]):
        for li, l in enumerate(b.get("lines", [])):
            for si, s in enumerate(l.get("spans", [])):
                t = s["text"]
                if not t.strip():
                    continue
                if all(0xF000 <= ord(c) <= 0xF8FF for c in t):
                    continue
                # the SPAN's x (a line object can start at x=36 and
                # carry the key span at x=184 — the line x lies)
                out.append((l["bbox"][1], s["bbox"][0], t, (bi, li, si)))
    out.sort(key=lambda r: (r[0], r[1], r[3]))
    return out


def group_lines(spans, y_tol=Y_TOL):
    """Group spans into lines: spans closer than y_tol are one line.
    Returns [{"y": y, "parts": [(x, text, idx), ...]}] with parts in
    (x, idx) order."""
    out = []
    for y, x, t, idx in spans:
        if out and y - out[-1][0] <= y_tol:
            out[-1][1].append((x, t, idx))
        else:
            out.append([y, [(x, t, idx)]])
    lines = []
    for y, parts in out:
        parts.sort(key=lambda p: (p[0], p[2]))
        lines.append({"y": y, "parts": parts})
    return lines


def split_trailing_chord(t):
    """Split 'lyric      Chord' into (lyric, chord) if a chord tails
    the line; else (t, None). The leftmost whitespace run before a
    full chord-to-end suffix is the split point ('... G / D' keeps the
    whole 'G / D')."""
    m = re.search(rf"\s+({_CH}(?:\s*/\s*{_CH})*)\s*$", t)
    if m and m.start() > 0:
        return t[:m.start()].strip(), m.group(1)
    return t, None


def key_order(p):
    """Sort order for a header's key parts: a chord-ish part (the
    original key) before its "(... capo ...)" alternatives, then x,
    then document order — "FA" must lead "FA (E capo 1) (D capo 3)
    (C capo5).." even though the PDF prints the parens first."""
    return (0 if CHORD_RE.match(p[1].strip()) else 1, p[0], p[2])


def parse_header(parts):
    """A line's parts -> (number, title, key) or None. The title may
    ride on several spans ("32 – Estamos todos" + "trabalhando");
    key parts are the spans at x >= X_CHORD, chord-shaped spans, and
    "(...)" spans, plus any part after a >=2-space run in the title."""
    title_part = None
    key_parts = []
    title_cont = []
    for x, t, idx in parts:
        t = t.strip()
        if not t:
            continue
        if title_part is None and HEADER_RE.match(t) and x < X_CHORD:
            title_part = (x, t, idx)
        elif CHORD_RE.match(t) or t.startswith("(") \
                or (x >= X_CHORD and t[:1].isupper()):
            # key material: chord-shaped, a "(... capo ...)" hint, or an
            # uppercase token in the chord columns (key letters are
            # uppercase; a lowercase token is title text that the PDF
            # placed rightward — hymn 32 "trabalhando" at x=151)
            key_parts.append((x, t, idx))
        elif title_part is not None:
            title_cont.append((x, t, idx))
        else:
            return None   # a non-header part before the header part
    if title_part is None:
        return None
    m = HEADER_RE.match(title_part[1])
    number = int(m.group(1))
    rest = (m.group(2) + " " + " ".join(p[1] for p in title_cont)).strip()
    mi = re.search(r"\s{2,}\S", rest)   # inline key: "27 – Cruzeiro  Bm"
    if mi:
        key_parts.append((title_part[0], rest[mi.end() - 1:], title_part[2]))
        rest = rest[:mi.end() - 1].strip()
    key = " ".join(re.sub(r"\s+", " ", p[1]) for p in
                   sorted(key_parts, key=key_order)).strip()
    return number, re.sub(r"\s+", " ", rest).strip(), key or None


def parse_hymn(lines, bars, qa, label=""):
    """One printed block (lines sorted by y, header first) -> hymn
    skeleton: number, title, key, lyric lines (text + chord groups),
    stanza breaks, bars mapped onto line indices (incl. stanza
    blanks). Chord groups per line keep span order and x (the capo
    case needs them)."""
    hdr = parse_header(lines[0]["parts"])
    assert hdr, "bad header %s: %r" % (
        label, [p[1] for p in lines[0]["parts"]])
    number, title, key = hdr
    key_extra = None
    lyrics = []
    lone = []    # chord-only lines: (y, groups) — bound after the walk
    for ln in lines[1:]:
        text_parts = [p for p in ln["parts"]
                      if p[0] < X_CHORD and not CHORD_RE.match(p[1].strip())]
        chord_parts = [p for p in ln["parts"]
                       if p[0] >= X_CHORD
                       or CHORD_RE.match(p[1].strip())]
        text = " ".join(p[1].strip() for p in text_parts)
        if text:
            text, inline = split_trailing_chord(text)
            if inline:
                chord_parts = sorted(
                    chord_parts + [(X_CHORD - 0.1, inline, (-1, 0, 0))],
                    key=lambda p: (p[0], p[2]))
                if any(p[0] >= X_CHORD for p in chord_parts):
                    qa.append(f"hymn {number}: line with BOTH an inline "
                              f"chord and a chord-column span: {text!r}")
        # group the chord material by x (the capo case: two groups).
        # One span may carry BOTH groups (hymn 15 A prints "D / G / D
        # <19 spaces> C / F / C" as a single span) — split on >=10-
        # space runs; the right fragment gets a further-right x so it
        # forms its own group.
        frags = []
        for x, t, idx in chord_parts:
            t = t.strip()
            if not t:
                continue
            for k, part in enumerate(re.split(r"\s{10,}", t)):
                if part.strip():
                    frags.append((x + 60.0 * k, part.strip(), idx))
        groups = []
        for x, t, idx in frags:
            if groups and x - groups[-1]["x_last"] <= GROUP_GAP:
                groups[-1]["spans"].append(t)
                groups[-1]["x_last"] = x
            else:
                groups.append({"x_last": x, "spans": [t]})
        if not text and not groups:
            continue
        if not text and groups:
            # a chord-only line: before the first lyric it is the key
            # line; after, it binds to the nearest lyric line (the
            # chord columns sit up to ~4 pt off the lyric baseline —
            # hymn 15 A's "C" at y 141.8 vs the line at 145.3)
            gtext = " ".join(" ".join(g["spans"]) for g in groups)
            if not lyrics:
                key_extra = gtext
                qa.append(f"hymn {number}: chord-only line before the "
                          f"first lyric treated as key: {gtext!r}")
            else:
                lone.append((ln["y"], groups, gtext))
            continue
        if not groups and set(text) <= set("*!"):
            qa.append(f"hymn {number}: lyric-column mark line "
                      f"{text!r} (MERGE decides)")
        lyrics.append({"y": ln["y"], "text": text, "groups": groups})
    for y, groups, gtext in lone:
        best = min(lyrics, key=lambda l: abs(l["y"] - y))
        if abs(best["y"] - y) > 12:
            qa.append(f"hymn {number}: lone chord line {gtext!r} "
                      f"(y {y:.1f}) far from every lyric line — "
                      f"nearest {best['text']!r} ({abs(best['y'] - y):.1f})")
        else:
            qa.append(f"hymn {number}: lone chord line {gtext!r} bound "
                      f"to {best['text'][:30]!r}")
        best["groups"].extend(groups)
        best["groups"].sort(key=lambda g: g["x_last"])
    if key_extra:
        key = (key + " " + key_extra).strip() if key else key_extra
    # stanza breaks from y-gaps
    ys = [l["y"] for l in lyrics]
    gaps = sorted(b - a for a, b in zip(ys, ys[1:]))
    pitch = gaps[len(gaps) // 2] if gaps else 16.0
    pt, pt_y, prev = [], [], None
    for l in lyrics:
        if prev is not None and l["y"] - prev > 1.6 * pitch:
            pt.append("")
            pt_y.append(pt_y[-1])
        pt.append(l["text"])
        pt_y.append(l["y"])
        prev = l["y"]
    # bars -> line indices (line tops inside the bar's y range). A bar
    # whose y range sits inside another bar's is the INNER one.
    out_bars, in_bars = [], []
    if bars:
        pos = [(i, y) for i, y in enumerate(pt_y) if pt[i]]
        for b in bars:
            inner = any(o is not b and
                        o["y0"] - BAR_TOL <= b["y0"]
                        and b["y1"] <= o["y1"] + BAR_TOL
                        for o in bars)
            hits = [i for i, y in pos
                    if b["y0"] - BAR_TOL <= y <= b["y1"] + BAR_TOL]
            if not hits:
                qa.append(f"hymn {number}: bar at x{b['x']} "
                          f"(y {b['y0']:.0f}-{b['y1']:.0f}) covers "
                          f"no lines")
                continue
            (in_bars if inner else out_bars).append(
                {"x": b["x"], "start": min(hits), "end": max(hits)})
    chord_strings = []
    for l in lyrics:
        g = [" ".join(gr["spans"]) for gr in l["groups"]]
        chord_strings.append(" ".join(g) if g else None)
    return {
        "number": number, "title_pt": title, "key": key,
        "pt": pt, "chords": chord_strings,
        "groups": [l["groups"] for l in lyrics],
        "pt_flat": [l["text"] for l in lyrics],
        "bars": out_bars, "bars_in": in_bars,
        "pages": [],
    }


def page_bars(doc, pno):
    """Hand-drawn vertical repeat strokes of one page: vertical
    strokes left of the lyrics (x < 60), height >= 5 pt. Double
    strokes (the inner bar's two parallel lines) are merged: >=70 %
    y overlap and dx <= DOUBLE_DX."""
    found = []
    for dr in doc[pno].get_drawings():
        for it in dr["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.x - b.x) < 1 and abs(a.y - b.y) >= 5 and a.x < 60:
                found.append({"x": round(a.x, 1),
                              "y0": min(a.y, b.y), "y1": max(a.y, b.y)})
    merged = []
    for s in sorted(found, key=lambda s: (s["y0"], s["y1"], s["x"])):
        for m in merged:
            ov = min(s["y1"], m["y1"]) - max(s["y0"], m["y0"])
            h = min(s["y1"] - s["y0"], m["y1"] - m["y0"])
            if h > 0 and ov / h >= 0.7 and abs(s["x"] - m["x"]) <= DOUBLE_DX:
                m["x"] = min(m["x"], s["x"])
                m["y0"] = min(m["y0"], s["y0"])
                m["y1"] = max(m["y1"], s["y1"])
                break
        else:
            merged.append(dict(s))
    merged.sort(key=lambda b: (b["y0"], b["y0"] - b["y1"]))
    return merged


def extract(doc, qa):
    """One walk over the pages -> {number: [block, block?]} (52 hymns;
    11–20 carry two printed blocks each) + the pre-header lines of
    p1 (the book-level author line). A bar belongs to the block that
    owns the highest line at/above the bar's top (line tops sit
    within ~3 pt of the bar tops in this source)."""
    all_blocks = []   # in source order (52 + 10 duplicated prints)
    current = None
    pre_lines = []
    all_bars = []    # (pno, bar)
    for pno in range(len(doc)):
        lines = group_lines(page_spans(doc, pno))
        for ln in lines:
            ln["page"] = pno + 1
        all_bars.extend((pno, b) for b in page_bars(doc, pno))
        for ln in lines:
            hdr = parse_header(ln["parts"])
            if hdr:
                if current:
                    all_blocks.append(current)
                current = {"number": hdr[0], "lines": [ln], "bars": [],
                           "pages": [pno + 1]}
            elif current is None:
                pre_lines.append(ln)
            else:
                current["lines"].append(ln)
                if current["pages"][-1] != pno + 1:
                    current["pages"].append(pno + 1)
    if current:
        all_blocks.append(current)
    # bar -> block: the highest line of the same page at/above the
    # bar's top owns the bar
    for pno, b in all_bars:
        owner_line = None
        for blk in all_blocks:
            for ln in blk["lines"]:
                if ln["page"] == pno + 1:
                    if ln["y"] <= b["y0"] + BAR_TOL:
                        owner_line = ln
                    else:
                        break
        if owner_line is None:
            qa.append(f"p{pno + 1}: orphan bar x{b['x']} "
                      f"(y {b['y0']:.0f}-{b['y1']:.0f})")
            continue
        for blk in all_blocks:
            if owner_line in blk["lines"]:
                blk["bars"].append(b)
    hymns = {}
    for blk in all_blocks:
        h = parse_hymn(blk["lines"], blk["bars"], qa,
                       label=f"n{blk['number']}")
        h["pages"] = blk["pages"]
        n = h["number"]
        if n in hymns:
            assert len(hymns[n]) == 1, f"hymn {n} printed >2 times"
            hymns[n].append(h)
        else:
            hymns[n] = [h]
    return hymns, pre_lines

# ------------------------------------------------------------- merging

def _mode(n):
    if n in CHORDS_CAPO_ONLY:
        return "capo"
    if n in CHORDS_KEEP_LEFT:
        return "left"
    return None


def _final_chord(groups, mode, qa, number):
    """A line's chord groups -> the booklet's chord string. mode None:
    all groups in x order. "capo" (CHORDS_CAPO_ONLY): the mark spans
    (non-chord text, e.g. "!!") plus the RIGHTMOST chord group (the
    capo side) — the original-key group is dropped. "left"
    (CHORDS_KEEP_LEFT): the mark spans plus the LEFTMOST (main) chord
    group — the parenthesized alternative is dropped."""
    if not groups:
        return None
    if not mode:
        return " ".join(" ".join(g["spans"]) for g in groups) or None
    marks, chord_groups = [], []
    for g in groups:
        # a mark is a group of pure punctuation ("!!"); anything else
        # is chord material — including the parenthesized alternative
        # groups "(Bm /D)" / "(capo 2 : Dm / A4 / Dm", which the
        # left/capo modes drop, and "D !" (chord + mark in one span)
        if all(re.fullmatch(r"[!*]+", s) for s in g["spans"]):
            marks.extend(g["spans"])
        else:
            chord_groups.append(g)
    if not chord_groups:
        return " ".join(marks) or None
    pick = chord_groups[-1] if mode == "capo" else chord_groups[0]
    return " ".join(marks + " ".join(pick["spans"]).split())


def diff_ab(a, b):
    """Line-level diff of two printed blocks (QA: the user ruled every
    difference line-by-line)."""
    flat_a, flat_b = a["pt_flat"], b["pt_flat"]
    n = max(len(flat_a), len(flat_b))
    out = []
    for i in range(n):
        ta = flat_a[i] if i < len(flat_a) else "<absent>"
        tb = flat_b[i] if i < len(flat_b) else "<absent>"
        if ta != tb:
            out.append((i, ta, tb))
        ca = a["chords"][i] if i < len(a["chords"]) else None
        cb = b["chords"][i] if i < len(b["chords"]) else None
        if ca != cb:
            out.append((i, f"<chord A: {ca}>", f"<chord B: {cb}>"))
    return out


def merge_hymns(hymns, qa):
    """The 52-hymn canon: 11–20 from the MERGE table (copy + strip),
    the rest from their single printed block."""
    out = []
    for n in range(1, 53):
        assert n in hymns, f"source has no hymn {n}"
        if n in MERGE:
            spec = MERGE[n]
            A, B = hymns[n]
            assert len(hymns[n]) == 2, f"hymn {n}: expected 2 blocks"
            base = A if spec["copy"] == "A" else B
            other = B if base is A else A
            ch = base if not spec.get("chords_from") \
                else (A if spec["chords_from"] == "A" else B)
            h = dict(base)
            h["alt_key"] = other["key"]
            mode = _mode(n)
            if ch is base:
                chords = [_final_chord(g, mode, qa, n)
                          for g in ch["groups"]]
            else:
                # text and chords from different prints (hymn 15):
                # chord index for base line j -> ch line idx(j). Either
                # the prints are line-aligned, or ch has exactly ONE
                # extra line: two ch lines whose join equals one base
                # line (hymn 15 A: "...Ela roga" + "e tem amor." vs
                # B's one line) — from the merge point on, ch is
                # shifted by one.
                if len(ch["pt_flat"]) == len(base["pt_flat"]):
                    idx = lambda j: j
                elif len(ch["pt_flat"]) == len(base["pt_flat"]) + 1:
                    i = next((j for j in range(len(base["pt_flat"]))
                              if j < len(ch["pt_flat"])
                              and ch["pt_flat"][j] != base["pt_flat"][j]),
                             None)
                    ok = (i is not None
                          and " ".join(ch["pt_flat"][i:i + 2])
                          == base["pt_flat"][i]
                          and ch["pt_flat"][i + 2:] == base["pt_flat"][i + 1:])
                    if not ok:
                        raise AssertionError(
                            f"hymn {n}: chords_from "
                            f"{spec['chords_from']} not line-aligned "
                            f"with copy {spec['copy']}")
                    idx = lambda j: j if j <= i else j + 1
                else:
                    raise AssertionError(
                        f"hymn {n}: chords_from line count {len(ch['pt_flat'])}"
                        f" vs copy {spec['copy']} {len(base['pt_flat'])}")
                chords = [_final_chord(ch["groups"][idx(j)], mode, qa, n)
                          for j in range(len(base["groups"]))]
            h["chords"] = chords
            h["pages"] = f"{spec['copy']}: {base['pages']}"
            if spec.get("chords_from"):
                h["pages"] += f" (chords: {spec['chords_from']} " \
                              f"{ch['pages']})"
            # strips (hymn 16's stray "***")
            for s in spec.get("strip", ()):
                assert s in h["pt"], f"hymn {n}: strip {s!r} not found"
                h["pt"] = [t for t in h["pt"] if t != s]
                i = h["pt_flat"].index(s)
                h["pt_flat"] = h["pt_flat"][:i] + h["pt_flat"][i + 1:]
                h["chords"] = h["chords"][:i] + h["chords"][i + 1:]
            # QA: every difference between the two prints, so the
            # ruling's provenance is visible
            for i, ta, tb in diff_ab(A, B):
                qa.append(f"hymn {n} A/B diff line {i + 1}: "
                          f"A={ta!r}  B={tb!r} -> canon {spec['copy']}")
            qa.append(f"hymn {n}: merged from copy {spec['copy']}"
                      + (f", chords from {spec['chords_from']}"
                         if spec.get("chords_from") else "")
                      + (f", stripped {spec.get('strip')}"
                         if spec.get("strip") else ""))
            out.append(h)
        else:
            assert len(hymns[n]) == 1, f"hymn {n}: unexpected {len(hymns[n])} blocks"
            h = dict(hymns[n][0])
            h["chords"] = [_final_chord(g, _mode(n),
                                        qa, n)
                           for g in h["groups"]]
            out.append(h)
    return out

# -------------------------------------------------------- key / capo

SEMI = {n: s for n, s in
        zip("CDEFGAB", [0, 2, 4, 5, 7, 9, 11])}
# "KEY capo N" anywhere in the header key — "(G capo2)",
# "(=Am capo 2)" ("=" = the played key in front), "(or C Capo 2)",
# "Em capo 4 (=Am bemol)" (hymn 43, no parens around the hint),
# "(Em capo 3 ou 4)" (the "ou N" second half is the sharp-side
# alternative, not a hint of its own)
CAPO_HINT_RE = re.compile(
    r"([A-G](?:#|b)?m?)\s+capo\s*(\d+)", re.IGNORECASE)
ORIG_KEY_RE = re.compile(rf"^({_CH})")


def _pitch(tok):
    m = ORIG_KEY_RE.match(tok)
    if not m:
        return None
    t = m.group(1)
    p = SEMI[t[0]]
    if len(t) > 1 and t[1] == "#":
        p += 1
    elif len(t) > 1 and t[1] == "b":
        p -= 1
    return p


def key_capo_draft(canonical, qa):
    """Draft the (key, capo) table for user approval: key = the
    printed header key verbatim; capo = the hint number whose
    FRETted key's pitch appears among the chords of the first two
    retained lines (a capo-N group is printed in the fretted key's
    shapes — hymn 15's retained C-group prints C/F/Am, not D/A/Bm).
    Hints are read from the merged key and the other printed copy's
    key (hymn 15: the capo hint rides copy A's header "D (or C Capo
    2)" while the canon key is B's bare "D"). When no hint matches,
    None (the printed group is the original key's) + a QA flag."""
    table = {}
    for h in canonical:
        key = h["key"] or None
        hints = [(_pitch(m.group(1)), int(m.group(2)))
                 for m in CAPO_HINT_RE.finditer(key or "")]
        if h.get("alt_key"):
            hints += [(_pitch(m.group(1)), int(m.group(2)))
                      for m in CAPO_HINT_RE.finditer(h["alt_key"])]
        lines = [c for c in h["chords"] if c][:2]
        toks = [t for c in lines for t in c.replace("/", " ").split()]
        pset = {p for p in (_pitch(t) for t in toks) if p is not None}
        capo = None
        for hp, num in hints:
            if hp in pset:
                capo = num
                break
        table[h["number"]] = (key, capo)
        if hints and capo is None:
            qa.append(f"hymn {h['number']}: capo hints {hints} but "
                      f"first chords {lines} match none — check by hand")
    return table

# ------------------------------------------------------------ master

def make_master(canonical, en_text, en_titles, key_capo):
    out = {"book": {
        "id": "vos-sois-baliza",
        "title": "Vós sois baliza",
        "pair": ["pt", "en"],
        "author_right": True,
        "typography": "fixed",
        # source numbering 1–52 kept (user rule 2026-12-13)
        "toc": True,
        "front_image": {"file": "pipeline/data/vos-sois-baliza_cover.png",
                        "align": "center"},
        # cover (1) + 2 blanks = 3 odd -> TOC pp. 4–5 -> first hymn
        # EN p6 (verso/left); back blank so the last text has a page
        # behind it
        "front_blanks": 2,
        "back_blanks": 1,
        "source": "pipeline/data/GG.pdf",
    }, "hymns": []}
    for h in canonical:
        n = str(h["number"])
        key, capo = key_capo[h["number"]]
        de = en_text.get(n, [])
        pt = h["pt"]
        if de:
            assert len(de) == len(pt), (
                f"EN line count mismatch {h['number']}: "
                f"pt={len(pt)} en={len(de)}")
        hms_lines, ci = [], 0
        for t in pt:
            if not t:
                hms_lines.append({"text": "", "chord": None, "h": None})
                continue
            hms_lines.append({"text": h["pt_flat"][ci],
                              "chord": h["chords"][ci], "h": None})
            ci += 1
        tde = en_titles.get(n)
        s_unit = {"de": de, "pt": pt}
        m_unit = {"lines": hms_lines}
        if h.get("bars"):
            s_unit["bars"] = h["bars"]
            m_unit["bars"] = h["bars"]
        if h.get("bars_in"):
            s_unit["bars_in"] = h["bars_in"]
            m_unit["bars_in"] = h["bars_in"]
        out["hymns"].append({
            "number": h["number"], "ref": None,
            "title_pt": h["title_pt"], "title_de": tde,
            "form": None, "form_raw": None,
            "author": None,          # no per-hymn authors in the source
            "key": key, "capo": capo,
            "label": f"{h['number']} {h['title_pt']}",
            "label_singers": f"{h['number']} {h['title_pt']}",
            "label_de": (f"{h['number']} {tde}" if tde else None),
            "note_pt": None, "note_de": None,
            "section": None, "phase": None,
            "subtitle_pt": [], "subtitle_de": [],
            "pt_raw": h["pt_flat"], "de_raw": [], "meta": [],
            "singers": {
                "form_de": None, "form_de_raw": None,
                "form_pt": None, "form_pt_raw": None,
                "author_de": None, "author_pt": None,
                "title_de_size": None, "title_pt_size": None,
                "units": [s_unit],
            },
            "musicians": {
                "form": None, "form_raw": None, "author": None,
                "title_size": None, "author_form_together": False,
                "units": [m_unit],
                "blank_after": 0,
            },
        })
    return out

# -------------------------------------------------------------- main

# M-pass — English, line-for-line (see module docstring for the
# rules). Drafted -> user-approved -> baked; empty until approved.
EN_TEXT = {}
EN_TITLES = {}


def main():
    src, out_path = sys.argv[1], sys.argv[2]
    doc = fitz.open(src)
    qa = []
    hymns, pre = extract(doc, qa)
    canonical = merge_hymns(hymns, qa)
    table = key_capo_draft(canonical, qa)
    print(f"== {len(canonical)} hymns ==")
    for h in canonical:
        nb = len(h["bars"])
        ni = len(h["bars_in"])
        multi = sum(1 for g in h["groups"] if len(g) > 1)
        print(f"{h['number']:>2} {h['title_pt'][:34]:<36} "
              f"lines={len(h['pt_flat']):>2} bars={nb}+{ni} "
              f"2-group-lines={multi} key={h['key']!r} "
              f"draft-capo={table[h['number']][1]} "
              f"pages={h['pages']}")
    print("\n== QA ==")
    for q in qa:
        print(" ", q)
    print("\n== pre-header lines (book level, dropped) ==")
    for ln in pre:
        print("  ", " ".join(p[1].strip() for p in ln["parts"]))
    print("\n== key/capo draft (USER APPROVAL REQUIRED before the "
          "master is written) ==")
    for h in canonical:
        n = h["number"]
        k, c = table[n]
        ev = [x for x in h["chords"] if x][:2]
        alt = f"  alt-key={h['alt_key']!r}" if h.get("alt_key") else ""
        print(f"  {n:>2}: key={k!r}  capo={c}{alt}  chords={ev}")
    missing = [n for n in range(1, 53) if n not in KEY_CAPO]
    if missing:
        print(f"\nKEY_CAPO not yet approved ({len(missing)} hymns) — "
              f"writing the master with the DRAFT capo values; "
              f"re-run after approval (AGENTS.md rule: translated "
              f"text and key/capo follow draft -> approval -> bake).")
    kc = {n: (KEY_CAPO[n][0], KEY_CAPO[n][1])
          if n in KEY_CAPO else table[n] for n in table}
    master = make_master(canonical, EN_TEXT, EN_TITLES, kc)
    with open(out_path, "w") as f:
        json.dump(master, f, ensure_ascii=False, indent=1)
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
