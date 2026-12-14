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
  on the title, but the capo hint is STRIPPED wherever the CAPO line
  prints the number (user rule 2026-12-14: the smaller capo is correct;
  printed forms recorded in the KEY_CAPO comment); the CAPO line
  carries the capo of the retained chord group (KEY_CAPO table,
  user-approved).
- Chord material: any span starting at x >= X_CHORD (100), or any span
  (even at x=36) whose text is a full chord ("Am / C" — block B prints
  some chords as separate spans in the text column). A lyric span may
  also carry the chord inline at its right end
  ("...brilho do amor     D7/C/D7"). Two chord groups on one line
  (gap > 30 pt between spans) = the capo case (hymn 15: original group
  at x≈248.5, capo group at x≈319.5) — CHORDS_CAPO_ONLY keeps the
  capo-side (rightmost) group only (user rule 2026-12-13). Mark spans
  ("!!", "C !") travel with their line's chords as printed.
- The Wingdings private-use glyph \uf059 is the end-of-hymn mark —
  user ruling 2026-12-13: print the SOURCE symbol CENTERED as the end
  mark of ALL 52 hymns (the renderer's `end_mark` book option; the
  glyph is cropped from its largest printed instance, 14 pt on p6, as
  a PNG asset — extract_end_mark). It is filtered from the lyric
  text. 49 glyphs for 43 hymn numbers: 13/14/17/18/19/20 carry it in
  BOTH prints, 11/12/15/16 only in the B print; missing on hymns 1–8
  and 10. In the source it rides just past the last word (x 76–138.7,
  not centered); all 49 instances render the SAME symbol (one
  vertical stroke with a leafed top through a double horizontal rail
  with side rungs), sizes 10.1/11.2/11.9/14 pt.
- Lyric-column mark lines ("***", hymn 16-A) are kept as lines and
  dropped by MERGE (strip + drop_trailing_blank; user 2026-12-13:
  remove).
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
#             and its blank removed (user 2026-12-13)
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
    16: {"copy": "A", "strip": ["***"], "drop_trailing_blank": True},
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

# key/capo per hymn — user-approved 2026-12-13, capo strip approved
# 2026-12-14 (draft -> approval -> bake, same workflow as the EN text).
# key = the original key as printed, EXCEPT the capo hint is omitted
# wherever a CAPO line prints the number (user rule 2026-12-14: the
# smaller capo is the correct one, and it rides the CAPO line, not the
# title). Printed source forms, for the record: 2 'Amaj (G capo2)',
# 3/5 'Gm (…Em capo3)', 15 'D (or C Capo 2)', 16 'Cm (Am capo3)',
# 18 'FA (E capo 1) (D capo 3) (C capo5)..', 26-29/33/46/50
# 'Bm (=Am capo 2)', 30/44 'Cm (…Am capo 3)', 36 'Bm (Am capo2)',
# 37 'F#m (Em capo2)', 38/39 'Gm (Em capo 3)', 40 'B (= G capo 4)',
# 41/42 'Gm ou G#m (Em capo 3 ou 4)', 43 'Em capo 4 (=Am bemol)',
# 49 'A# ( G capo 3)'. capo = the retained group's number
# (None = the printed group is the original key's — incl. 52: main Em
# group kept, the parenthesized "(capo 2 : …)" alternative dropped).
KEY_CAPO = {
    1: ('G maj (a capela)', None),
    2: ('Amaj', 2),
    3: ('Gm', 3),
    4: ('C Maj', None),
    5: ('Gm', 3),
    6: ('Am', None),
    7: ('Am', None),
    8: ('Am', None),
    9: ('G', None),
    10: ('CMaj', None),
    11: ('D', None),
    12: ('D', None),
    13: ('G', None),
    14: ('C', None),
    15: ('D', 2),
    16: ('Cm', 3),
    17: ('C', None),
    18: ('FA', 1),
    19: ('C', None),
    20: ('C', None),
    21: ('C', None),
    22: ('C', None),
    23: ('C', None),
    24: ('C', None),
    25: ('C', None),
    26: ('Bm', 2),
    27: ('Bm', 2),
    28: ('Bm', 2),
    29: ('Bm', 2),
    30: ('Cm', 3),
    31: ('C', None),
    32: ('C', None),
    33: ('Bm', 2),
    34: ('Dm', None),
    35: ('Am', None),
    36: ('Bm', 2),
    37: ('F#m', 2),
    38: ('Gm', 3),
    39: ('Gm', 3),
    40: ('B', 4),
    41: ('Gm ou G#m', 3),
    42: ('Gm ou G#m', 3),
    43: ('Em (=Am bemol)', 4),
    44: ('Cm', 3),
    45: ('Am', None),
    46: ('Bm', 2),
    47: ('G ou G#', None),
    48: ('C', None),
    49: ('A#', 3),
    50: ('Bm', 2),
    51: ('Dm', None),
    52: ('Em', None),
}

# PT corrections (user-approved 2026-12-13): hymn -> {1-based line:
# corrected text}. Hymn 39 line 6: the source typo "Dvino" -> "Divino".
PT_FIX = {39: {6: "O Divino Pai mandou"}}

# Stanza-blank insertions (user rule 2026-12-14: the first verse's line
# count defines the hymn's stanza structure — a stanza longer than the
# first's that sits on a source page break is a page-break artifact, not
# a long stanza). hymn -> 0-based line index BEFORE which the blank goes.
# Hymn 5: the dez stanza ends at the foot of source p2, the onze stanza
# opens the top of p3 with no stanza gap in the source (verified: p2
# ends at "...é quem nos dá." y537, p3 opens at "São onze horas" y38.6);
# the first six stanzas are all 4 lines + blank, so dez/onze are two
# 4-line stanzas clumped by the page break — the blank is inserted
# (user-confirmed 2026-12-14). The other first-verse deviations are
# genuine, page-verified in the source, and stay as printed (exceptions
# to the rule): 8 [6,4,4], 10 [4,4,5], 15 [8,5,5], 20 [6,4,4,4],
# 24 [6,4,4,4].
STANZA_BLANKS = {5: [24]}

# the end-mark glyph asset (extract_end_mark): the source's largest
# printed instance (14 pt, hymn 13 / p6), cropped to the ink.
END_MARK_PNG = "pipeline/data/vos-sois-baliza_end_mark.png"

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
                # carry the key span at x=184 — the line x lies); the
                # LINE's top and bottom (bars need the full box — the
                # hand-drawn bars start 3-9 pt below line tops)
                out.append((l["bbox"][1], l["bbox"][3], s["bbox"][0],
                            t, (bi, li, si)))
    out.sort(key=lambda r: (r[0], r[2], r[4]))
    return out


def group_lines(spans, y_tol=Y_TOL):
    """Group spans into lines: spans closer than y_tol are one line.
    Returns [{"y": y, "y1": y1, "parts": [(x, text, idx), ...]}] with
    parts in (x, idx) order; y/y1 = the line's text box."""
    out = []
    for y, y1, x, t, idx in spans:
        if out and y - out[-1][0] <= y_tol:
            out[-1][1].append((x, t, idx))
            out[-1][2] = max(out[-1][2], y1)
        else:
            out.append([y, [(x, t, idx)], y1])
    lines = []
    for y, parts, y1 in out:
        parts.sort(key=lambda p: (p[0], p[2]))
        lines.append({"y": y, "y1": y1, "parts": parts})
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
        lyrics.append({"y": ln["y"], "y1": ln["y1"],
                       "text": text, "groups": groups})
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
    pt, pt_y, pt_y1, prev = [], [], [], None
    for l in lyrics:
        if prev is not None and l["y"] - prev > 1.6 * pitch:
            pt.append("")
            pt_y.append(pt_y[-1])
            pt_y1.append(pt_y1[-1])
        pt.append(l["text"])
        pt_y.append(l["y"])
        pt_y1.append(l["y1"])
        prev = l["y"]
    # bars -> line indices (window rule, user defect pass 2026-12-14).
    # The hand-drawn strokes start 3-9 pt below the first line's top
    # and end a few pt off the last line's bottom, so neither top-
    # in-range (the old rule: dropped the first line of every bar —
    # "too short" bars on hymns 5/6/8) nor box-overlap is right.
    # There is NO one-line stroke in the source (min height 20.8 pt,
    # all 133 strokes >= 2 lines), so the stroke's height fixes the
    # line count: n = round(h / pitch + 0.5). The bar is the run of n
    # consecutive lyric lines whose text boxes overlap the stroke the
    # most (total overlap); that anchors the window even when the
    # drawer started late and/or ended early (hymn 20: the outer bar
    # ends where the inner one starts at the next line's top — a
    # clean handoff the per-line tests can't see). A bar whose y
    # range sits inside another bar's is the INNER one.
    out_bars, in_bars = [], []
    if bars:
        pos = [(i, y, y1) for i, (y, y1) in
               enumerate(zip(pt_y, pt_y1)) if pt[i]]
        for b in bars:
            inner = any(o is not b and
                        o["y0"] - BAR_TOL <= b["y0"]
                        and b["y1"] <= o["y1"] + BAR_TOL
                        for o in bars)
            n = max(1, int(round((b["y1"] - b["y0"]) / pitch + 0.5)))
            best_k, best_score = None, -1.0
            for k in range(len(pos) - n + 1):
                score = 0.0
                for i, y, y1 in pos[k:k + n]:
                    score += max(0.0, min(y1, b["y1"]) - max(y, b["y0"]))
                if score > best_score:
                    best_k, best_score = k, score
            if best_score < 2.0:
                qa.append(f"hymn {number}: bar at x{b['x']} "
                          f"(y {b['y0']:.0f}-{b['y1']:.0f}) covers "
                          f"no lines (best overlap {best_score:.1f})")
                continue
            hits = [i for i, y, y1 in pos[best_k:best_k + n]]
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
            # hymn 16: the blank line that preceded "***" goes too
            # (user 2026-12-13: the end-mark line is removed, not
            # blanked; the hymn ends with its last lyric + the
            # rendered end mark)
            if (spec.get("drop_trailing_blank")
                    and h["pt"] and h["pt"][-1] == ""):
                h["pt"] = h["pt"][:-1]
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


def apply_pt_fix(canonical, qa):
    """The user-approved PT corrections (PT_FIX): 1-based line numbers
    into the hymn's line list (blanks count — they are lines too). The
    fixed text is mirrored into pt_flat (chords are untouched: a fix
    changes text, not line count or chord alignment)."""
    by_n = {h["number"]: h for h in canonical}
    for n, fixes in PT_FIX.items():
        h = by_n[n]
        ci = 0
        for i, t in enumerate(h["pt"], 1):
            nonblank = bool(t)
            if i in fixes:
                assert nonblank, f"hymn {n} line {i}: fix on a blank line"
                qa.append(f"hymn {n} line {i}: {t!r} -> {fixes[i]!r} "
                          f"(user-approved PT fix)")
                h["pt"][i - 1] = fixes[i]
            if nonblank:
                h["pt_flat"][ci] = h["pt"][i - 1]
                ci += 1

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


def extract_end_mark(doc, out_path, qa):
    """Crop the end-of-hymn glyph (Wingdings U+F059) from its LARGEST
    printed instance (14 pt, hymn 13 / p6) as a tight PNG: the
    renderer places it centered at the end of every hymn (user
    2026-12-13). 12x zoom = 864 dpi; the crop is trimmed to the ink
    with a 0.5 pt pad so the centered placement is exact."""
    Z = 12
    best = None   # (pno, span bbox, size)
    for pno in range(len(doc)):
        for b in doc[pno].get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    if s["text"] == "\uf059" and (best is None
                                                  or s["size"] > best[2]):
                        best = (pno, s["bbox"], s["size"])
    assert best, "no end-mark glyph found in the source"
    pno, (x0, y0, x1, y1), size = best
    pix = doc[pno].get_pixmap(matrix=fitz.Matrix(Z, Z),
                              clip=fitz.Rect(x0 - 2, y0 - 2, x1 + 2,
                                             y0 + size + 4))
    # trim to the dark-pixel ink extent
    w, h, n = pix.width, pix.height, pix.n
    buf = pix.samples
    minx, maxx, miny, maxy = w, 0, h, 0
    for py in range(h):
        for px in range(w):
            i = (py * w + px) * n
            if sum(buf[i:i + 3]) / 3 < 210:
                minx, maxx = min(minx, px), max(maxx, px)
                miny, maxy = min(miny, py), max(maxy, py)
    from PIL import Image
    pad = int(0.5 * Z)
    img = Image.frombytes("RGB", (w, h), pix.samples)
    img.crop((max(0, minx - pad), max(0, miny - pad),
              min(w, maxx + pad + 1), min(h, maxy + pad + 1))).save(out_path)
    qa.append(f"end-mark glyph: p{pno + 1} {size:g}pt instance "
              f"({maxx - minx + 1}/{maxy - miny + 1} px ink at 12x) "
              f"-> {out_path}")
    return out_path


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
        # the source's end-of-hymn glyph, centered, at the end of every
        # hymn (user 2026-12-13); 14 pt = the source's largest instance
        "end_mark": {"image": END_MARK_PNG, "size_pt": 14},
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
        de = list(en_text.get(n, []))
        pt = list(h["pt"])
        # stanza-blank insertions (STANZA_BLANKS): a stanza longer than
        # the first verse's on a source page break is a page-break
        # artifact — the blank is restored, mirrored into EN (same
        # index: the lists are line-paired)
        for pos in STANZA_BLANKS.get(h["number"], []):
            assert pt[pos] and pt[pos - 1], (
                f"hymn {h['number']}: blank at {pos} is not between "
                f"two verse lines")
            assert len(de) == len(pt), (
                f"hymn {h['number']}: EN not line-paired with PT "
                f"before the stanza-blank insertion")
            pt.insert(pos, "")
            de.insert(pos, "")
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
# rules). Drafted -> user-approved 2026-12-13 (with the
# corrections: Mestre stays Mestre; hymn 16 loses its trailing
# blank) -> baked into these tables.
EN_TEXT = {
    "1": [
        "The Divine Eternal Father",
        "His world came and was formed",
        "His world came and was formed",
        "And dwelt, and dwelt",
        "With all creation",
        "With all creation",
        "With Your love",
        "He left and He took away",
        "And so far away He stayed",
        "And so far away He stayed",
        "Watching over His creation",
        "Watching over His creation",
        "With Your brilliance",
        "With Your brilliance of love",
        "With Your brilliance",
        "With Your brilliance of love.",
    ],
    "2": [
        "God, where are You",
        "Where are You, where are You",
        "Where are You, where are You",
        "With so much height, so much height",
        "With Your brilliance",
        "With Your brilliance of beauty.",
    ],
    "3": [
        "From the sun, to You light is born",
        "In this blue that astonishes",
        "You are the moon and are queen",
        "You are the light, You are the light,",
        "You are the light and flower of the sea.",
        "",
        "I keep following on this road",
        "In this house I will arrive",
        "This is the house of the truth",
        "That in this world, that in this world",
        "That in this world I have found.",
        "",
        "In my heart I carry the firmness",
        "And in the Divine up in the heights",
        "This is the house of the truth",
        "It is a beauty, it is a beauty",
        "It is a beauty of loveliness.",
    ],
    "4": [
        "Of whom Christ was born",
        "Of the blessed Virgin Mother",
        "Of the blessed Virgin Mother",
        "Of the blessed Virgin Mother.",
        "",
        "To whom God gave all power",
        "To the blessed Virgin Mother",
        "To the blessed Virgin Mother",
        "To the blessed Virgin Mother.",
        "",
        "On Your throne",
        "Jesus placed You there",
        "the blessed Virgin Mother",
        "the blessed Virgin Mother.",
        "",
        "As perpetual Queen",
        "The Divine Father crowned You",
        "the blessed Virgin Mother",
        "the blessed Virgin Mother.",
    ],
    "5": [
        "It is six o'clock of the day",
        "Our Father and our Mother we will love",
        "All that we need,",
        "Our Father and our Mother give to us.",
        "",
        "It is seven o'clock of the day",
        "Our Father and our Mother we will love",
        "All that we need,",
        "Our Father and our Mother give to us.",
        "",
        "It is eight o'clock of the day",
        "Our Father and our Mother we will love",
        "All that we need,",
        "Our Father and our Mother give to us.",
        "",
        "It is nine o'clock of the day",
        "Our Father and our Mother we will love",
        "All that we need,",
        "Our Father and our Mother give to us.",
        "",
        "It is ten o'clock of the day",
        "Our Father and our Mother we will love",
        "All that we need,",
        "Our Father and our Mother give to us.",
        "It is eleven o'clock of the day",
        "Our Father and our Mother we will love",
        "All that we need,",
        "Our Father and our Mother give to us.",
        "",
        "It is twelve o'clock of the day",
        "Our Father and our Mother we will love",
        "He who guards us and defends us",
        "And is who delivers us from all evil.",
    ],
    "6": [
        "Most holy Lady Mother",
        "She sent Your son",
        "He stands at the front of the road",
        "For whoever accompanies Him.",
        "",
        "For whoever accompanies Him",
        "With faith and joy",
        "To her most holy house",
        "She waits every day.",
        "",
        "She waits every day",
        "For the Divine Father to call",
        "To her most holy house",
        "Every son to arrive there.",
        "",
        "Every son to arrive there",
        "And She receives them all",
        "To give the holy glory",
        "To whoever deserves it.",
    ],
    "7": [
        "I have delight",
        "And I live with joy",
        "Beside the Lady Mother",
        "The Most Holy Virgin Mary.",
        "",
        "My Lady Mother",
        "The Most Holy Virgin Mary",
        "Here I live in this world",
        "Until my day arrives.",
        "",
        "When the sun hides itself",
        "And You remain with Your brilliance",
        "It is of my Lady Mother",
        "The Most Holy Virgin Mary",
    ],
    "8": [
        "Blessed be our Mother",
        "And our Father who created us",
        "I shall never forget again",
        "My divine Saviour.",
        "I shall never forget again",
        "My divine Saviour.",
        "",
        "Jesus Christ is on earth",
        "It was God from heaven who sent",
        "For Him to come and teach us",
        "The doctrine of the Saviour.",
        "",
        "Every day He teaches us",
        "And makes effort for us to arrive",
        "But Your sons are rebellious",
        "Because they do not want to believe.",
    ],
    "9": [
        "Let us love our Father",
        "For He has so much love for us",
        "Your brilliance pours out in us",
        "My divine Redeemer.",
        "",
        "Let us love our Mother",
        "For we ought to love well",
        "Your grace pours out in us",
        "Presents us to our Father.",
        "",
        "Let us love Your son",
        "Our Mother presents us",
        "With Your divine tenderness",
        "Spreads it over us.",
    ],
    "10": [
        "Let us have love, let us have love",
        "Let us have love for who teaches us",
        "Let us have love, let us have love",
        "Let us have love for who teaches us.",
        "",
        "Let us have love, let us have love",
        "For who teaches us, and is our guide",
        "Let us have love, let us have love",
        "For who teaches us, and is our guide.",
        "",
        "My Sovereign Father was who sent",
        "And the Divine Mother, Jesus son of Mary",
        "My Sovereign Father was who sent",
        "And the Divine Mother with Her splendor,",
        "Jesus son of Mary.",
    ],
    "11": [
        "Who gave us this joy",
        "We received it with joy",
        "Blessed be God",
        "And Jesus, son of Mary.",
        "",
        "He was who gave it to us",
        "And our Mother was who sent",
        "Blessed be God",
        "And our Mestre who taught us.",
        "",
        "God of Heaven sends us bread",
        "And our Mother to raise us",
        "Blessed be God",
        "And our Mestre to teach us.",
    ],
    "12": [
        "Most holy Lady Mother",
        "Her garden God prepared",
        "Placed His blessed son",
        "She is the tree and He the flower",
        "",
        "The Divine Eternal Father",
        "All power to You He gives",
        "To teach Your sons,",
        "Those who seek",
        "",
        "Most holy Lady Mother",
        "Lady of all power",
        "Her blessed Son is a flower",
        "To shine forever.",
    ],
    "13": [
        "Let us give praise, let us give praise",
        "To who gave us this teaching",
        "To the Divine Father who is sovereign",
        "And the Virgin Mother and Her son.",
        "",
        "Let us have love, let us have love",
        "To who gave us this teaching",
        "To the Divine Father who is sovereign",
        "And the Virgin Mother and Her son.",
        "",
        "Blessed be our Father",
        "Our Mother and Her son",
        "Let us give praise, let us give praise",
        "Let us have love for who gave to us.",
    ],
    "14": [
        "Let us love, let us love,",
        "To our Mother we will have love.",
        "Whoever loves our Mother,",
        "She fills their heart with all its beauty.",
        "",
        "My supreme Father",
        "Is our sovereign Lord.",
        "Let us love our Mother and our Father",
        "To deliver us from all this terror.",
        "",
        "Your son is on earth",
        "He is our teaching Mestre",
        "He goes step by step",
        "With His heart full of love.",
    ],
    "15": [
        "Our Father is divine, is sovereign,",
        "Is supreme, is most loving, is creator.",
        "I ask of our Father",
        "In my heart, give me comfort",
        "And give me love.",
        "I ask of our Father",
        "In my heart, give me comfort",
        "And give me love.",
        "",
        "Our Mother is divine, is sovereign",
        "For all Your sons She prays and has love.",
        "I ask of our Mother",
        "In my heart, give me comfort",
        "And give me love.",
        "",
        "Jesus Christ is divine, is sovereign",
        "He suffered, died on the cross for Your love",
        "I ask of Jesus Christ",
        "In my heart, give me comfort",
        "And give me love.",
    ],
    "16": [
        "Our Father was who sent",
        "For our Mother to receive",
        "That it was for this day",
        "That Jesus Christ was born.",
        "",
        "He was born on this day",
        "To come and teach us",
        "On the road that we came",
        "By it we have to return.",
        "",
        "Let us sing, all let us sing",
        "With love and with joy,",
        "Who sent us to be taught",
        "Was the Ever-Virgin Mary.",
        "",
        "All beings rejoice",
        "In seeing Jesus born,",
        "With this divine star",
        "That came to give us the Holy Light",
    ],
    "17": [
        "From the astral, astral",
        "From where come all teachings",
        "Of Jesus Christ the Redeemer",
        "To follow His destiny.",
        "Of Jesus Christ the Redeemer",
        "To follow His destiny.",
        "",
        "Who follows on this road",
        "God gives them the holy light",
        "Of Jesus Christ the Redeemer",
        "Forever, amen, Jesus",
        "Of Jesus Christ the Redeemer",
        "Forever, amen, Jesus.",
        "",
        "There is the Ever-Virgin Mary",
        "To accompany forever",
        "Until her holy house",
        "Until we arrive there.",
        "Until her holy house",
        "Until we arrive there",
        "",
        "Who works well in this world",
        "Has our Mother to reap",
        "Makes the offering to the Divine",
        "To receive one day.",
        "Makes the offering to the Divine",
        "To receive one day.",
    ],
    "18": [
        "This song I received",
        "On the line of the astral",
        "With love and with joy",
        "To sing it here today.",
        "",
        "My Mother is so beautiful",
        "Sovereign and is divine",
        "It is She who sends us",
        "For us these teachings.",
        "",
        "She sends these teachings",
        "For us to learn well,",
        "To follow on this path",
        "And know how to thank Her.",
        "",
        "Jesus Christ the Redeemer,",
        "Son of the Virgin Mary,",
        "Is who gives us the holy light",
        "And on this road is who guides us.",
    ],
    "19": [
        "I am here",
        "My Mother sent me",
        "Inside this house",
        "Of a good teaching Mestre.",
        "",
        "It is a treasure",
        "Here where I am",
        "Of the purest Virgin Mother",
        "And of Jesus Christ the Redeemer.",
        "",
        "Jesus Christ",
        "Is our protector",
        "With the purest Virgin Mother",
        "And our Creator Father.",
    ],
    "20": [
        "Our Mestre teaches us",
        "So that we may accompany",
        "Makes effort for us to go",
        "It is not for us to stay.",
        "Makes effort for us to go",
        "It is not for us to stay.",
        "",
        "Jesus Christ is who sends us,",
        "Jesus Christ is who gives us",
        "Our Mestre sent",
        "Here to teach us.",
        "",
        "Let us work on this road",
        "for us to cleanse ourselves,",
        "to have the light of splendor,",
        "for all to see.",
        "",
        "Our Mother is sovereign",
        "In the heights where She is",
        "And Your eternal son",
        "To guide us forever.",
    ],
    "21": [
        "Let us work, let us work",
        "Let us follow this Power",
        "What He teaches us",
        "Our Mother has to receive.",
        "",
        "What He teaches us",
        "Is with firmness and has love",
        "The Ever-Virgin Mary",
        "Was She who taught Him.",
        "",
        "Our Mother and Jesus Christ",
        "She gave Him the command",
        "To come and fulfill this mission",
        "As a teaching Mestre.",
        "",
        "Jesus Christ is divine",
        "And our Mother so powerful",
        "Our Sovereign Father",
        "Is who gives us the holy glory.",
    ],
    "22": [
        "We live in this reign",
        "With Your protection",
        "That our Mother delivered to Him",
        "To teach His brothers.",
        "",
        "My Mother, my Queen",
        "To Your sons You have love",
        "My Mother, my Queen",
        "Is who gives us all value.",
        "",
        "Keep following, keep following",
        "With the same direction",
        "With our protector",
        "Our Lady of Conception.",
        "",
        "Our Father gives us the comfort",
        "For us to accompany",
        "And all of us to learn",
        "What He will teach us.",
    ],
    "23": [
        "Our Mother, She is Queen",
        "And to all She shows Her power",
        "With Your divine virtues",
        "For all of us to know.",
        "",
        "Our Mother, She sends us",
        "To all, the food,",
        "With Your divine virtues",
        "For the great and the small.",
        "",
        "Our Mother, She sends us",
        "That of all we need",
        "And all of us receive",
        "As much as we deserve.",
        "",
        "Our Mother, She sent",
        "Our Mestre to teach us.",
        "To all of us He teaches",
        "To defend us from all evil.",
    ],
    "24": [
        "It is I, it is I, it is I",
        "My Mother sent me",
        "For me to live here",
        "With my teaching Mestre.",
        "For me to live here",
        "With my teaching Mestre",
        "",
        "I, leaning on my Mestre",
        "Beside my Mother I am,",
        "Beside Jesus Christ",
        "And our Creator Father.",
        "",
        "This planet that guides us",
        "Is who brings us all beauty",
        "Of our Mother and of Jesus Christ",
        "Of our Father who sent us.",
        "",
        "Sovereign is our Father",
        "And Jesus Christ the Redeemer",
        "And the purest Virgin Mother",
        "And our teaching Mestre.",
    ],
    "25": [
        "Who gives us this light",
        "Is for us to accompany",
        "And to follow on this path,",
        "And to follow on this path",
        "To arrive there with Him.",
        "",
        "This is the flower",
        "Of the brilliance of love,",
        "My Mother was who sent",
        "My Mother was who sent",
        "With the light of splendor.",
        "",
        "My divine Father",
        "Was who accompanied Her",
        "And placed Her here,",
        "And placed Her here",
        "As a teaching Mestre.",
        "",
        "The petals of this flower",
        "Is the divine Father who gives.",
        "Is the flower that shines most",
        "Is the flower that shines most",
        "In the kingdom of the astral.",
    ],
    "26": [
        "They gave me this song",
        "For me to sing it here.",
        "This song I received",
        "From Countess Cires Beija-Mar.",
        "",
        "I sing and I rejoice",
        "In seeing all sing",
        "This divine song",
        "That I received in the astral.",
        "",
        "I say to my brothers,",
        "Sons of the Virgin Mary,",
        "That it is necessary to work",
        "So, every hour and every day.",
        "",
        "Let us work, my brothers",
        "To all to receive",
        "That of the sun and of the moon",
        "Is where all power comes from.",
    ],
    "27": [
        "I am at the foot of this Cross",
        "My Mestre placed me here,",
        "This Cross is divine",
        "It is of Jesus Christ the Redeemer.",
        "",
        "In this divine Cross",
        "In Her is the holy light",
        "With all Your beings",
        "Who accompany Jesus.",
        "",
        "There is the Ever-Virgin Mary",
        "With the light of splendor,",
        "With Your divine virtues",
        "And Jesus Christ the Redeemer.",
        "",
        "Our most loving Father",
        "With Your light illuminating",
        "Looking upon your sons",
        "You are divine and sovereign.",
    ],
    "28": [
        "A hymn I will sing",
        "In praise, in praise.",
        "A hymn I will sing",
        "In praise, in praise.",
        "",
        "Jesus Christ the Redeemer",
        "He is my protector,",
        "Sends me to sing a hymn",
        "In praise, in praise.",
        "",
        "The Ever-Virgin Mary,",
        "My Mother is protector,",
        "Sends me to sing a hymn",
        "In praise, in praise.",
        "",
        "My divine Father",
        "Omnipotent and Creator",
        "Bathes us with Your virtues",
        "Let us give praise, let us give praise.",
    ],
    "29": [
        "The brilliance shines in the forest",
        "That Your light makes resplendent.",
        "Who brought me has love",
        "And who brought me has power.",
        "Who brought me has love",
        "And who brought me has power.",
        "",
        "We are inside the battle",
        "We have a defender to defend us",
        "Who brought me has love",
        "And who brought me has power",
        "Who brought me has love",
        "And who brought me has power",
        "",
        "There is the Ever-Virgin Mary",
        "Who forever strengthens us",
        "Who brought me has love",
        "And who brought me has power",
        "Who brought me has love",
        "And who brought me has power",
    ],
    "30": [
        "In the infinite, in the astral",
        "Your light makes the stars shine",
        "All are lights of divine beings",
        "That here show us where power is.",
        "",
        "This golden star that guides us",
        "It is Jesus Christ, Son of the Virgin Mary",
        "With His power He gives us these teachings",
        "For us to learn with love and with joy",
        "",
        "This silver light that shines on us",
        "She is divine, She is of the Ever-Virgin Mary",
        "That She is Mother, lady of all teachings",
        "Sends us to teach all Your sons.",
    ],
    "31": [
        "The Mestre who teaches me",
        "So I may learn well",
        "So I may have love,",
        "So I may have love.",
        "",
        "My Mother is Divine",
        "All teachings to You She gives",
        "And You have learned",
        "To teach us.",
        "",
        "My Mother is Divine,",
        "She is Queen of the sea.",
        "The earth trembles",
        "And the sea swings.",
        "",
        "My Father is Divine,",
        "Does not leave His place.",
        "It is the earth that turns",
        "To show us.",
    ],
    "32": [
        "We are all working",
        "Before this power",
        "Each one who has a gift",
        "As they shall deserve.",
        "",
        "The door is open",
        "Of this Divine power.",
        "Sees who seeks",
        "And who does not seek, does not see.",
        "",
        "Go out to seek",
        "This higher power,",
        "I am a son of my Mother",
        "And inside this house I am.",
    ],
    "33": [
        "I am on earth, I am on earth",
        "My Mother is who rules",
        "She is my protector,",
        "She rules and is Queen.",
        "",
        "This Divine power",
        "The Divine Father carved",
        "For the Ever-Virgin Mary",
        "And Jesus Christ the Redeemer.",
        "",
        "All sons who seek You",
        "You receive them as Mother",
        "And present them to our Father",
        "With Your divine virtues.",
        "",
        "The Mestre who teaches me",
        "So I may well give thanks and have love",
        "Is who gives us this light",
        "Of the Divine splendor.",
    ],
    "34": [
        "The Ever-Virgin Mary",
        "She is Queen of the flowers,",
        "Is who gives us this comfort,",
        "In the heart She gives us love.",
        "",
        "Jesus Christ, Your son",
        "And son of the Omnipotent",
        "Is who gives us these teachings",
        "And He is the King of science.",
        "",
        "The Divine Eternal Father",
        "Of the universe is Creator",
        "Has love for all sons",
        "But all sons do not have love.",
    ],
    "35": [
        "Right now I received",
        "From this garden this beautiful flower",
        "With all love, with all love,",
        "With all love, with all love.",
        "",
        "Follow your steps, I am teaching you",
        "More and more, I am showing you",
        "If you ask me, if you ask me",
        "If you ask me, I will give to you.",
        "",
        "The Virgin Mary comes accompanying,",
        "With this Divine light, comes illuminating",
        "On this path, on this path,",
        "On this path of the Holy Spirit.",
    ],
    "36": [
        "The sea rises and the earth lowers",
        "In various parts of the universe.",
        "The sons who dwell in it",
        "Complain to leave the earth.",
        "",
        "The Ever-Virgin Mary,",
        "As Mother, to console",
        "That God is a Divine Father",
        "Moves to another place.",
        "",
        "She says to all sons",
        "For all to accept",
        "That God was who made Her",
        "Is who can unmake it.",
    ],
    "37": [
        "All must seek",
        "To have firmness and to have love,",
        "What the Mestre teaches us",
        "My Mother was who sent.",
        "",
        "The Mestre, He teaches",
        "To all His brothers",
        "To engrave well and to have firmness",
        "Inside the heart.",
        "",
        "The Mestre, He teaches",
        "To well have love,",
        "To engrave well and to have firmness",
        "In our Creator Father.",
    ],
    "38": [
        "The divine Father sent",
        "Your son to raise Your banner",
        "In all the universe",
        "With Your Divine power.",
        "",
        "My Mother sent Him",
        "And shows in all the universe",
        "Your Son is on earth",
        "He is the true one.",
        "",
        "He is on earth",
        "He came to teach",
        "Whoever is rebellious",
        "Needs to be disciplined.",
        "",
        "With You I began",
        "And now I will finish,",
        "With Jesus forever",
        "My Mestre to teach.",
    ],
    "39": [
        "It is You, it is You, it is You",
        "With Your Divine power",
        "That gives me strength and give me love",
        "As I deserve.",
        "",
        "The divine Father sent",
        "Your son there from the heights",
        "For Him to teach",
        "All whoever seeks.",
        "",
        "This instruction He has",
        "And maintains in His power",
        "To teach who seeks Him",
        "Who is not to offer themselves.",
        "",
        "I always to You I ask",
        "So I may know how to thank You",
        "You give me the good teachings",
        "And I may know how to understand",
    ],
    "40": [
        "The Divine Mother, with Your gaze",
        "And Your light on all the terrestrial",
        "Leads to the heights in all universe",
        "The Divine Mother, with Your power.",
        "",
        "The Divine Mother was who gave me",
        "And will give to all who well seek.",
        "Leads to the heights with Your power",
        "And well presents Him to our Father.",
        "",
        "Let us love God in the heights",
        "And the Divine Mother where She is",
        "She pours out in us Your virtues",
        "She is forever, to not be lacking.",
    ],
    "41": [
        "The Ever-Virgin Mary",
        "She sent me to sing,",
        "I ask of You, as Mother,",
        "To teach me forever.",
        "",
        "Jesus Christ the Redeemer",
        "Is the owner of this mission",
        "It is He who teaches me",
        "I engrave God in the heart",
        "",
        "Jesus Christ the Redeemer",
        "Son of the Virgin Mary",
        "Is who gives us the instructions",
        "And forever is who guides us.",
    ],
    "42": [
        "You are the beacon, You are the beacon",
        "In this universal globe.",
        "You lower the wind of the heights,",
        "Dissolve the earth and remain as sea.",
        "",
        "My Mother was who gave me",
        "To sing here today.",
        "I sing with obedience",
        "On this Christmas night.",
        "",
        "I see my Father up in the heights",
        "And Your son where He is",
        "Giving us this divine light",
        "Hail the Christmas night",
    ],
    "43": [
        "I keep following, I keep following",
        "And You keep guiding me.",
        "I with You, I with You",
        "For You to keep teaching me.",
        "",
        "For You to keep teaching me",
        "And I may learn well.",
        "I with You, I with You",
        "To never forget.",
        "",
        "To never forget",
        "What You will teach me",
        "I with You, I with You,",
        "Forever to praise God.",
    ],
    "44": [
        "My Father was who gave me",
        "To me this mission,",
        "I say to all, I say to all",
        "That they pay good attention.",
        "",
        "From You I received",
        "With love in the heart,",
        "I am here and I live here",
        "Leaning on my brother.",
        "",
        "That star that guides us",
        "Is from beside the Virgin Mary",
        "Is who brightens this light",
        "Is of Her that my day comes.",
        "",
        "That star that guides us",
        "For me to well recognize,",
        "Is where this strength comes",
        "Is of this Divine power.",
    ],
    "45": [
        "Ask of You",
        "And I always wait from You,",
        "Now I have received",
        "Forever to praise You.",
        "",
        "We, in this world,",
        "Need to well stand firm",
        "On the moon and on the stars",
        "And on the Divine where He is.",
        "",
        "You are Divine",
        "And have all to give us,",
        "Represented in this star",
        "To guide us forever.",
    ],
    "46": [
        "I give you, I give you",
        "It is with tenderness and with love,",
        "I give you, I give you",
        "It is with tenderness and with love.",
        "",
        "Who sent, who sent",
        "Was the divine light of love,",
        "Who sent, who sent",
        "Was the Divine light of love.",
        "",
        "I tell you, for you",
        "And for the others you tell",
        "I tell you, for you",
        "And for the others you tell.",
        "",
        "Whoever is sleeping, wake up",
        "That the time has come.",
        "Whoever stays sleeping",
        "Stays without having the light of love.",
    ],
    "47": [
        "My Mother made me great",
        "For me to eternally thank You",
        "Of who I am, of who I am",
        "Of who I am, of who I am.",
        "",
        "To my Divine Father",
        "All good praises I give to You",
        "Of who I am, of who I am",
        "Of who I am, of who I am.",
    ],
    "48": [
        "Well blessed be our Mother",
        "Well blessed be, let us give praise,",
        "Well blessed be, well blessed be",
        "Our Mother who created us.",
        "",
        "Your son is in the world",
        "With His sheep, He is the good shepherd",
        "Well blessed be, well blessed be,",
        "Well blessed be, let us give praise.",
        "",
        "Well blessed be our Father,",
        "Well blessed be, let us give praise,",
        "Well blessed be, well blessed be",
        "Our Father who created us.",
    ],
    "49": [
        "My Mother teaches Your son",
        "Teaches Him for Him to come and teach us.",
        "Who listens well, attend to what He says",
        "She, by His side, there She is.",
        "",
        "My Mother sends us these beauties",
        "With joy and with love She gives them to us.",
        "And all of us pay good attention, well",
        "This joy and this love never lacking.",
        "",
        "To all of us She shows these stars",
        "In the firmament, so we know how to count",
        "Which star shines most in the firmament?",
        "It is the Divine in the heights where He is.",
    ],
    "50": [
        "You are Divine, You are Divine",
        "You are Divine with Your love.",
        "You are Divine, You are Divine",
        "I consecrate in You this love",
        "",
        "You are Divine, You are Divine",
        "To all show this love",
        "You are Divine, O Divine Mother,",
        "You present to me this flower",
        "",
        "This flower is little",
        "She shines in every garden.",
        "Is Divine, You are Divine,",
        "I ask of You that She shine on me",
    ],
    "51": [
        "Ask permission from Mommy",
        "To give you a present",
        "Of the Princess Soloina",
        "To enchant, to enchant.",
        "",
        "I give you this present",
        "Now I will tell you",
        "That the Princess Soloina",
        "Has joy, has joy.",
        "",
        "Inside this garden",
        "Now I will show you",
        "A little flower",
        "How She shines and makes shine.",
        "",
        "The brilliance of this flower",
        "Now I will show you,",
        "The Princess Soloina",
        "To enchant, to enchant.",
    ],
    "52": [
        "I received, I received,",
        "I received with joy",
        "From whom I received",
        "Was the Ever-Virgin Mary.",
        "",
        "You must not give advice",
        "To who does not want to listen,",
        "I give you this instruction",
        "Leave it as it is.",
        "",
        "The earth trembles, the earth trembles,",
        "The earth trembles and the sea moans.",
        "All that exists in it",
        "Has all to rock.",
    ],
}

EN_TITLES = {
    "1": "Divine Eternal Father",
    "2": "God, Where Are You",
    "3": "From the Sun, Your Light Is Born",
    "4": "Of Whom Christ Was Born",
    "5": "It Is Six O'Clock",
    "6": "Most Holy Lady Mother",
    "7": "I Have Delight",
    "8": "Blessed Be",
    "9": "Let Us Love",
    "10": "Let Us Have Love",
    "11": "Who Gave Us This Joy",
    "12": "Most Holy Lady Mother",
    "13": "Let Us Give Praise",
    "14": "Let Us Love",
    "15": "Our Father Is Divine",
    "16": "Our Father Was Who Sent",
    "17": "From the Astral",
    "18": "This Song",
    "19": "I Am Here",
    "20": "Our Mestre",
    "21": "Let Us Work",
    "22": "The Reign",
    "23": "Our Mother",
    "24": "It Is I",
    "25": "Who Gives Us This Light",
    "26": "They Gave Me This Song",
    "27": "The Cross",
    "28": "Hymn",
    "29": "The Brilliance Shines",
    "30": "In the Infinite",
    "31": "The Mestre",
    "32": "We Are All Working",
    "33": "I Am on Earth",
    "34": "The Ever-Virgin Mary",
    "35": "Right Now",
    "36": "The Sea Rises",
    "37": "All Must Seek",
    "38": "The Divine Father Sent",
    "39": "It Is You",
    "40": "The Divine Mother",
    "41": "The Ever-Virgin Mary",
    "42": "You Are the Beacon",
    "43": "I Keep Following",
    "44": "My Father",
    "45": "Ask of You",
    "46": "I Give You",
    "47": "My Mother",
    "48": "Well Blessed Be",
    "49": "My Mother",
    "50": "You Are Divine",
    "51": "Ask Permission",
    "52": "I Received",
}

def main():
    src, out_path = sys.argv[1], sys.argv[2]
    doc = fitz.open(src)
    qa = []
    hymns, pre = extract(doc, qa)
    canonical = merge_hymns(hymns, qa)
    apply_pt_fix(canonical, qa)
    extract_end_mark(doc, END_MARK_PNG, qa)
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
