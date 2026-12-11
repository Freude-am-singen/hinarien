#!/usr/bin/env python3
"""Extract the Sammelmappe2 source (Ausgewählte Hymnen) into a master JSON.

Usage:
    python3 extract_sammelmappe.py SOURCE_PDF OUT_MASTER_JSON

Source model (all 9 pages verified by manual page dumps, 2026-12-11):
- 12 pages; p1–2 and p12 blank; one hymn per page, one reading stream.
- Header row (y≈32.5, x≈41.6): "N. TITLE" with the key right of the same
  line (or a separate span at the same y, x>190).
- Author row (y≈47–49, centered, x>60): the composer name, printed BARE
  (no "of." / "ofertado") → kept as a plain name line, not a dedication
  (user rule 2026-12-11); hymn 17's carries "(Am capo 2)" → capo 2.
  Hymn 53 has no author row.
- Lyric rows (x≈40–49): the chord rides the right of the same row
  (x≥199) or a separate span at the same y; a left-aligned lone chord
  row (hymn 17 "D7/Gm") binds to the END of the previous lyric line
  (user decision 2026-12-11).
- Stanza break: the y-gap between two consecutive lyric rows exceeds
  1.6× the median pitch (16.3 pt here; breaks are 28.5–48.9 pt).
- "♥" rows are decorative, ignored.
- Hymn 53 has no per-line chords; key Gm in the header only.
- Repeat bars: hand-drawn vertical lines left of the lyrics (x ≈ 29–42,
  text starts at x ≈ 41) on 8 of the 9 hymns (none on 53). A bar's y
  range is matched against the lyric line tops (BAR_TOL = 3 pt) and
  recorded as `bars` (PT/input side only — the DE side is unaffected,
  same as the originals). Hymns 18 and 33 print *two* bars per group
  (an inner bar whose y range sits inside the outer's): the outer is
  `bars`, the inner `bars_in` — the renderer draws the outer as a
  paragraph left border (or a matching anchored image on the closing
  line of a gapped pair) and the inner as a 2 pt anchored image
  (KNOWLEDGE.md §3; adjacent same-column bars render with a 5 pt
  gap, user 2026-12-11).

German text: the source carries no DE. `DE_TEXT` below is the M3-pass
translation (line-for-line: PT wording first, singability second,
refrains translate to identical repeated lines, sacred names kept,
DE lines within ~40 % of the PT length), entered 2026-12-11;
`DE_TITLES` carries the German hymn titles. Both follow the same
workflow: drafted by the agent, approved by the user, baked into
these tables — the renderer never guesses a title or a line
(AGENTS.md rule 2026-12-11).
Glossary: "hei de + infinitive" (recurs often in this hymn tradition,
e.g. "hei de vencer") is the futuro de certeza → a firm will, "will ich
siegen", never a weak "muss".

`MANUAL_HYMNS`: hymns added by hand (no source PDF page), merged into
the booklet at their `after` position (user-supplied, 2026-12-11).
"""

import json
import re
import sys

import fitz

# a chord: A-G (+#/b) (m/M7/7/dim/aug), optionally "/"-chained
_CH = r"[A-G](?:#|b)?(?:m|M7|7|dim|aug)?"
CHORD_RE = re.compile(rf"^(?:{_CH})(?:\s*/\s*{_CH})*$")

HEADER_RE = re.compile(r"^(\d+[a-z]?)\.\s+(.*)$")
CAPO_RE = re.compile(r"\(([A-G](?:#|b)?(?:m)?)\s+capo\s+(\d+)\)")


def page_rows(doc, pno):
    """All text rows of a page as (y, x, text) sorted by y, x."""
    rows = []
    for b in doc[pno].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(sp["text"] for sp in l["spans"]).strip()
            # decorative hearts: "♥" or the Wingdings private-use glyph
            if t and t not in "♥\uf052" and not set(t) <= set("♥\uf052"):
                rows.append((l["bbox"][1], l["bbox"][0], t))
    rows.sort()
    return rows


def split_trailing_chord(t):
    """Split 'lyric      Chord' into (lyric, chord) if a chord tails the
    row (inline pattern); else (t, None).  The leftmost whitespace run
    before a full chord-to-end suffix is the split point, so '... G / D'
    keeps the whole 'G / D' (a greedy prefix would peel off just 'D')."""
    m = re.search(rf"\s+({_CH}(?:\s*/\s*{_CH})*)\s*$", t)
    if m and m.start() > 0:
        return t[:m.start()].strip(), m.group(1)
    return t, None


CHORD_X = 190.0   # rows at/after this x are the chord column


def merge_rows(rows, y_tol=2.0):
    """Merge raw PDF rows into logical lines: rows closer than y_tol are
    one line; the left part (x < CHORD_X) is text, the right part is the
    chord.  The PDF splits chords across line objects (e.g. 'Am /' +
    'E' at the same y), so raw rows are not reliable lyric lines."""
    out = []
    for y, x, t in rows:
        if out and y - out[-1][0] <= y_tol:
            out[-1][1].append((x, t))
        else:
            out.append([y, [(x, t)]])
    lines = []
    for y, parts in out:
        parts.sort()
        text = " ".join(t for x, t in parts if x < CHORD_X).strip()
        chord = " ".join(t for x, t in parts if x >= CHORD_X).strip()
        # a chord can also ride inline at the end of the text part
        text_c, inline = split_trailing_chord(text)
        if inline:
            chord = (chord + " " + inline).strip()
        if text_c or chord:
            lines.append({"y": y, "text": text_c, "chord": chord or None})
    return lines


BAR_TOL = 3.0    # bar->line mapping tolerance (line tops vs bar y range)


def page_bars(doc, pno):
    """Hand-drawn vertical repeat bars of one page: vertical strokes
    left of the lyrics (x < 60), height >= 5 pt, all of them (outer and
    inner columns; the caller splits them by y containment)."""
    found = []
    for dr in doc[pno].get_drawings():
        for it in dr["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.x - b.x) < 1 and abs(a.y - b.y) >= 5 and a.x < 60:
                found.append({"x": round(a.x, 1),
                              "y0": min(a.y, b.y), "y1": max(a.y, b.y)})
    found.sort(key=lambda b: (b["y0"], b["y0"] - b["y1"]))
    return found


def extract_hymn(rows, bars=None, qa=None):
    """One source page (rows sorted by y) -> hymn dict skeleton.
    `bars`: the page's repeat bars (page_bars, outer + inner); mapped
    onto the pt line indices (including blank stanza lines); the inner
    ones (y range inside another bar's) go to `bars_in`."""
    lines = merge_rows(rows)
    # header: first line; the key is the right part of the same line
    h0 = lines[0]
    m = HEADER_RE.match(h0["text"])
    assert m, f"bad header: {h0['text']!r}"
    number = m.group(1)
    number = int(number) if number.isdigit() else number
    key = h0["chord"] if h0["chord"] and CHORD_RE.fullmatch(h0["chord"]) \
        else None
    title = m.group(2)
    # author line: the next line, hugging the header (y < 55 — hymn 53's
    # first lyric "Senhor," sits at y ≈ 61 and must not be eaten); a
    # chord-shaped line (a stray key) is skipped
    author = capo = None
    i = 1
    if i < len(lines) and lines[i]["y"] < 55 \
            and not CHORD_RE.fullmatch(lines[i]["text"]):
        mc = CAPO_RE.search(lines[i]["text"])
        if mc:
            capo = mc.group(2)
            author = lines[i]["text"][:mc.start()].strip() or None
        else:
            author = lines[i]["text"]
        i += 1
    # lyrics; a lone-chord line (in either column) binds to the previous
    # line's end (user decision 2026-12-11, hymn 17 "D7/Gm")
    lyrics = []
    for l in lines[i:]:
        # a line that is only a chord (in either column)
        lone = (l["chord"] and not l["text"]) \
            or (l["text"] and CHORD_RE.fullmatch(l["text"]))
        if lone:
            assert lyrics, f"lone chord before any line: {l!r}"
            c = l["chord"] or l["text"]
            lyrics[-1]["chord"] = ((lyrics[-1]["chord"] or "") + " "
                                   + c).strip()
            continue
        lyrics.append(l)
    # stanza breaks from y-gaps
    gaps = [b["y"] - a["y"] for a, b in zip(lyrics, lyrics[1:])]
    gaps.sort()
    pitch = gaps[len(gaps) // 2] if gaps else 16.0
    pt, pt_y, prev_y = [], [], None
    for l in lyrics:
        if prev_y is not None and l["y"] - prev_y > 1.6 * pitch:
            pt.append("")
            pt_y.append(pt_y[-1])
        pt.append(l["text"])
        pt_y.append(l["y"])
        prev_y = l["y"]
    # bars -> pt line indices (line tops inside the bar's y range).
    # A bar whose y range sits inside another bar's is the INNER column
    # (the source prints two bars per group: the outer spans the whole
    # group, the inner spans a 2-line sub-group) -> `bars_in`; the rest
    # are outer -> `bars`. The renderer draws the outer as the table's
    # column-A border and the inner as the column-B border.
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
            target = in_bars if inner else out_bars
            if hits:
                target.append({"x": b["x"], "start": min(hits),
                               "end": max(hits)})
            elif qa is not None:
                qa.append(f"hymn {number}: "
                          f"{'inner ' if inner else ''}bar at x{b['x']} "
                          f"(y {b['y0']:.0f}–{b['y1']:.0f}) covers no lines")
        # adjacent outer bars render with a 5 pt gap (user 2026-12-11)
        for a, b in zip(out_bars, out_bars[1:]):
            if b["start"] <= a["end"] + 1:
                qa.append(f"hymn {number}: adjacent outer bars "
                          f"lines {a['start']}–{a['end']} + "
                          f"{b['start']}–{b['end']} render with a "
                          f"5 pt gap (BAR_GAP)")
    return {
        "number": number, "title_pt": title, "key": key,
        "author": author, "capo": capo, "pt": pt,
        "chords": [l["chord"] for l in lyrics],
        "pt_flat": [l["text"] for l in lyrics],
        "bars": out_bars,
        "bars_in": in_bars,
    }


# Hymns added by hand (no source PDF page). `after` = the source number
# the hymn follows in booklet order. Transcribed from a user screenshot
# 2026-12-11: "10. Excelência", Pad. Alfredo (bare name), form Marcha,
# no key printed, chords riding the verse lines.
MANUAL_HYMNS = [
    {
        "after": 33,
        "number": 10,
        "title_pt": "EXCELÊNCIA",
        "title_de": "EXZELLENZ",
        "key": None,
        "author": "Pad. Alfredo",
        "capo": None,
        "form": "marcha", "form_raw": "Marcha",
        # mirrored on the DE page (as a translation: "Marsch") so the
        # spread keeps its line-for-line alignment
        "form_de": "marcha", "form_de_raw": "Marsch",
        "pt_flat": [
            "Meu São João, meu São João",
            "Vossa excelência e Jesus Cristo Redentor",
            "São quem me ensinam nesta escola do amor",
            "A Virgem Mãe e o nosso Mestre ensinador",
            "Santo Cruzeiro, Santa Doutrina",
            "O Santo Daime, esta luz que nos ensina",
            "Para sempre só nos resta agradecer",
            "Para sempre com amor hei de vencer",
        ],
        "chords": [
            "C / Am", "A7 / Dm", "Bm7(B5) / E", "Dm / E / Am",
            "C / Am", "A7 / Dm", "Bm7(B5) / E", "Dm / E / Am",
        ],
        # stanza break after line 4 (as in the screenshot)
        "breaks": (4,),
        # repeat bars: one down the left margin of each 4-line stanza
        # (screenshot 2026-12-11); line indices of `pt` (4 = the blank)
        "bars": [{"x": None, "start": 0, "end": 3},
                 {"x": None, "start": 5, "end": 8}],
    },
]


def merge_manual(hymns):
    """Insert MANUAL_HYMNS after their `after` source number, building
    `pt` (stanza breaks from `breaks`) into the same shape
    `extract_hymn` returns."""
    for m in MANUAL_HYMNS:
        after = m.pop("after")
        pos = next((i for i, h in enumerate(hymns)
                    if h["number"] == after), None)
        assert pos is not None, f"manual hymn {m['number']}: " \
                                f"anchor {after} not found"
        flat, breaks = m.pop("pt_flat"), set(m.pop("breaks", ()))
        pt = []
        for i, t in enumerate(flat):
            if i in breaks:
                pt.append("")
            pt.append(t)
        m["pt"] = pt
        m["pt_flat"] = flat
        hymns.insert(pos + 1, m)
    return hymns


def make_master(hymns, de_text):
    out = {"book": {
        "id": "ausgewaelte-hymnen",
        "title": "Ausgewählte Hymnen",
        "pair": ["pt", "de"],
        "author_right": True,
        "typography": "fixed",
        # titles numbered from 1 in booklet order (user 2026-12-11);
        # the source numbers are kept only as internal ids
        "numbering": "sequential",
        # TOC spread, singers booklet only (user 2026-12-11)
        "toc": True,
        # cover: the artwork is never stretched or cropped; it is centered
        # vertically and horizontally on the page (user rule 2026-12-11)
        "front_image": {"file": "pipeline/data/sources/ausgew.png",
                        "align": "center"},
        # source p1–2 are empty pages before the first hymn; p12 is the
        # one empty page after the last — blank pages are kept (user
        # rule 2026-12-11), they serve the DE/PT alignment
        "front_blanks": 2,
        "back_blanks": 1,
        "source": "pipeline/data/sources/Sammelmappe2.pdf",
    }, "hymns": []}
    for h in hymns:
        de = de_text[str(h["number"])]
        assert len(de) == len(h["pt"]), (
            f"line count mismatch {h['number']}: "
            f"pt={len(h['pt'])} de={len(de)}")
        pt = h["pt"]
        # musicians lines: pt_flat texts + chords, with a blank line at
        # every PT stanza break (the grid is the PT's)
        hms_lines, ci = [], 0
        for t in pt:
            if not t:
                hms_lines.append({"text": "", "chord": None, "h": None})
                continue
            hms_lines.append({"text": h["pt_flat"][ci],
                              "chord": h["chords"][ci], "h": None})
            ci += 1
        # The source prints the composer's name BARE (no "of." / "ofertado")
        # → it is a name line, not a dedication (user rule 2026-12-11:
        # dedicate only when the source says so). DE side carries the same
        # bare name (a proper noun). A book-level author (e.g. Cruzeiro's
        # hymnal author) is NOT a per-hymn dedication.
        # repeat bars: the source's (input-language) marks ride the PT
        # side — the PT page of the singers spread and the musicians
        # page; the DE page is unaffected (bars/bars_de, README §2).
        # `bars` = outer column, `bars_in` = inner column (both only on
        # the PT side).
        s_unit = {"de": de, "pt": pt}
        m_unit = {"lines": hms_lines}
        if h.get("bars"):
            s_unit["bars"] = h["bars"]
            m_unit["bars"] = h["bars"]
        if h.get("bars_in"):
            s_unit["bars_in"] = h["bars_in"]
            m_unit["bars_in"] = h["bars_in"]
        # DE titles: manual hymns carry their own; the rest come from
        # DE_TITLES (drafted + user-approved, 2026-12-11)
        tde = h.get("title_de") or DE_TITLES.get(str(h["number"]))
        out["hymns"].append({
            "number": h["number"], "ref": None,
            "title_pt": h["title_pt"], "title_de": tde,
            "form": h.get("form"), "form_raw": h.get("form_raw"),
            "author": h["author"],
            "key": h["key"], "capo": h["capo"],
            "label": f"{h['number']} {h['title_pt']}",
            "label_singers": f"{h['number']} {h['title_pt']}",
            "label_de": (f"{h['number']} {tde}" if tde else None),
            "note_pt": None, "note_de": None,
            "section": None, "phase": None,
            "subtitle_pt": [], "subtitle_de": [],
            "pt_raw": h["pt_flat"], "de_raw": [], "meta": [],
            "singers": {
                "form_de": h.get("form_de"),
                "form_de_raw": h.get("form_de_raw"),
                "form_pt": h.get("form"), "form_pt_raw": h.get("form_raw"),
                "author_de": h["author"],
                "author_pt": h["author"],
                "title_de_size": None, "title_pt_size": None,
                "units": [s_unit],
            },
            "musicians": {
                "form": h.get("form"), "form_raw": h.get("form_raw"),
                "author": h["author"],
                "title_size": None, "author_form_together": False,
                "units": [m_unit],
                "blank_after": 0,
            },
        })
    return out


# M3 pass — German, line-for-line (see module docstring for the rules)
DE_TEXT = {
    "17": [
        "Himmel und Erde, preist den Herrn",
        "Lobt und erhebt ihn in alle Ewigkeit",
        "",
        "Sonne und Mond, preist den Herrn",
        "Lobt und erhebt ihn in alle Ewigkeit",
        "",
        "Ihr Sterne des Himmels, preist den Herrn",
        "Lobt und erhebt ihn in alle Ewigkeit",
        "",
        "Kälte und Wärme, preist den Herrn",
        "Lobt und erhebt ihn in alle Ewigkeit",
        "",
        "Licht und Finsternis, preist den Herrn",
        "Lobt und erhebt ihn in alle Ewigkeit",
    ],
    "18": [
        "Mutter bist du, Natur",
        "Vater, der uns beschützt",
        "",
        "O großer König",
        "Der in meinem Herzen lebt",
        "",
        "Gottes Worte",
        "Hör ich hier in dieser Versammlung",
        "",
        "Sie sind die Lehren",
        "Des alten Juramidam",
    ],
    "10": [
        "Mein São João, mein São João",
        "Ihre Exzellenz und Jesus Christus Erlöser",
        "Ihr, die mich lehren in der Schule der Liebe",
        "Die Jungfrau Mutter und unser Meister der Lehre",
        "",
        "Santo Cruzeiro, Heilige Lehre",
        "Der Santo Daime, dieses Licht, das uns lehrt",
        "Für immer bleibt uns nur, zu danken",
        "Für immer, mit Liebe, will ich siegen",
    ],
    "33": [
        "Im unendlichen Raum",
        "Wo Gottes Gegenwart vibriert",
        "Und der göttlichen Wesen",
        "Die all ihre Welten bewohnen",
        "",
        "Grün, Blau und Weiß",
        "König Jagube und Mutter Königin",
        "Im Glanz dieser Wälder",
        "Der gute Meister Jesus Christus lehrt",
    ],
    "49": [
        "Die göttliche Liebe",
        "Die der Meister uns geschenkt",
        "Von unserer Königin Mutter",
        "Und unseres Schöpfer Vaters",
        "",
        "Diese göttliche Liebe",
        "Müssen wir weihen",
        "Die die Liebe Jesu Christi ist",
        "Er sandte den Meister, uns sie zu geben",
        "",
        "Die göttliche Liebe",
        "Meißeln wir ins Herz",
        "Dieses Licht, das der Meister gibt",
        "Ist für all seine Brüder",
        "",
        "Die göttliche Liebe",
        "Von unserer Schöpfer Mutter",
        "Ist die Nahrung des Geistes",
        "Und der leidenden Materie",
    ],
    "59": [
        "Gottes Engel schützt uns",
        "Mit seinem heiligen blauen Mantel",
        "",
        "Von Ost nach West, von Nord nach Süd",
        "Es lebe der blaue Stern",
        "",
        "Der die Sterne des Himmels strahlen lässt",
        "Des Erzengels Rafael",
        "",
        "Dieser Globus dreht sich vollendet",
        "Mit vielfältigen Farbmustern",
        "",
        "Gott ist in allem, ist Frucht und Blüte",
        "Hoch meinem Schöpfer",
        "",
        "Der mit voller Kraft sprossen lässt",
        "Das Leben des Liebekönigs",
    ],
    "62": [
        "Von der Erde zum Astral",
        "Greifen die Feinde an",
        "Im Schwert des heiligen Michael",
        "Sich alle verwandeln",
        "",
        "Die Sterne am Himmel",
        "Scheinen für alle, die lieben",
        "In den Wäldern meines Vaters",
        "Fließt das Wasser, blüht die Blume",
        "",
        "Die Heilungen stehen offen",
        "Für alle guten Herzen",
        "Wer empfängt, hat es verdient",
        "Sagt Dank und vergisst nie",
    ],
    "69": [
        "O König der Haine, König der Wälder",
        "Herr des Lichts, das hier erscheint",
        "Dir widme ich all mein Lob",
        "O König der Liebe, o göttlicher König",
        "",
        "Seht die Herrlichkeit des Santo Daime",
        "Die Einheit aller im Lied der Wahrheit",
        "Er ist der Herr der Schöpfung",
        "In jedem demütigen Herzen",
        "",
        "So anmutige Lotusblume",
        "Du, kostbarste Blume dieser Erde",
        "Du strahlende Ausstrahlung",
        "Der Großen Königin Erleuchtung",
    ],
    "20b": [
        "O Mond, ich danke dir",
        "Für diesen schaffenden Mondglanz",
        "",
        "Als Dank schenk ich dir",
        "Dieses Lied mit Liebe",
        "",
        "Du und meine goldne Sonne",
        "Die den Himmel verschönert",
        "",
        "Die uns diesen Trost schenken",
        "Hier, süß wie Honig",
        "",
        "Lang lebe Sonne und Mond",
        "Und den Sternen auch",
        "",
        "Die Erde, der Wald und das Meer",
        "Der Wind und alles Jenseits",
    ],
    "53": [
        "Herr,",
        "Mache mich zu einem Werkzeug deines Friedens",
        "",
        "Wo Hass ist, bringe ich Liebe",
        "Wo Kränkung ist, bringe ich Vergebung",
        "Wo Zwietracht ist, bringe ich Eintracht",
        "Wo Zweifel ist, bringe ich Glauben",
        "",
        "Wo Irrtum ist, bringe ich Wahrheit",
        "Wo Verzweiflung ist, bringe ich Hoffnung",
        "Wo Trauer ist, bringe ich Freude",
        "Wo Finsternis ist, bringe ich Licht",
        "",
        "Meister, lass mich mehr suchen",
        "Trösten statt getröstet zu sein",
        "Verstehen statt verstanden zu sein",
        "Lieben statt geliebt zu sein",
        "Denn indem man gibt, empfängt man",
        "Und wer vergibt, der wird verziehen",
        "Und wer stirbt, der lebt",
        "Zum ewigen Leben",
    ],
}

# German hymn TITLES — the source carries no DE titles (the booklets used
# to print the PT title on the DE page). Same draft -> user-approval ->
# bake workflow as DE_TEXT (AGENTS.md rule 2026-12-11): drafted 2026-12-11
# against the approved DE verses above, user approved with two
# corrections: LOBSANG (not Canticule) and Michael (not Miguel).
# EXZELLENZ (10) is the user's own and lives in MANUAL_HYMNS; it is
# listed here too, as the single table of the book's DE titles.
DE_TITLES = {
    "17": "LOBSANG DES PROPHETEN DANIEL",
    "18": "DER GROSSE KÖNIG",            # verse 1: "O großer König …"
    "33": "IM UNENDLICHEN RAUM",         # verse 1: "Im unendlichen Raum …"
    "10": "EXZELLENZ",
    "49": "DIE GÖTTLICHE LIEBE",         # every stanza opens with it
    "59": "DER ENGEL GOTTES",
    "62": "DAS SCHWERT DES HEILIGEN MICHAEL",
    "69": "DER WALDKÖNIG",               # verses: "König der Haine, König der Wälder"
    "20b": "OH! MOND",                   # verse 1: "O Mond, ich danke dir"
    "53": "GEBET DES HEILIGEN FRANZISKUS",
}


def main():
    src, out = sys.argv[1], sys.argv[2]
    doc = fitz.open(src)
    hymns, notes = [], []
    for pno in range(len(doc)):
        rows = page_rows(doc, pno)
        if not rows:
            continue
        if not HEADER_RE.match(rows[0][2]):
            notes.append(f"p{pno + 1}: unhandled page, first row "
                         f"{rows[0][2]!r}")
            continue
        hymns.append(extract_hymn(rows, page_bars(doc, pno), notes))
    hymns = merge_manual(hymns)
    master = make_master(hymns, DE_TEXT)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(master, f, ensure_ascii=False, indent=1)
    print(f"wrote {out}")
    for h in hymns:
        n_blank = h["pt"].count("")
        n_chord = sum(1 for c in h["chords"] if c)
        n_bars = len(h.get("bars") or [])
        print(f"  {h['number']:>3} {h['title_pt'][:30]:30} "
              f"key={str(h['key']):4} capo={str(h['capo']):3} "
              f"author={h['author']!r:20} lines={len(h['pt_flat']):2} "
              f"stanzas={n_blank + 1} chords={n_chord:2} "
              f"bars={n_bars}")
    for n in notes:
        print("QA:", n)


if __name__ == "__main__":
    main()
