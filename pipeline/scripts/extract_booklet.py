#!/usr/bin/env python3
"""Extract hymn master data from the PDF exports of both booklet types.

Usage:
    python3 extract_booklet.py SINGERS_PDF MUSICIANS_PDF OUTPUT_JSON

SINGERS_PDF     the translated booklet (DE/EN + PT, alternating pages)
MUSICIANS_PDF   the musicians booklet (PT + chords, PDF exported from .pages)
OUTPUT_JSON     master data file (pipeline/data/<book>.master.json)

The PDFs are the extraction source because they carry the page structure;
the .pages bundles only store the text as one long string per text frame
(see iwa.py for the .pages text parser, used as a cross-check).

Master layout: the two books paginate hymns independently (a hymn may be one
spread in the singers book but two pages in the musicians book), so per-book
units are kept separately and never paired across books. Per-book title-page
display data (author lines, form lines) is preserved raw so the booklets can
be regenerated faithfully.
"""

import json
import re
import sys
import statistics

import fitz  # PyMuPDF

REPL = "\uFFFC"  # object replacement char (image anchor)

CHORD_LINE = re.compile(
    r"^\(?[A-G](?:#|b)?[A-Za-z0-9]*(?:\s*/\s*\(?[A-G](?:#|b)?[A-Za-z0-9]*)*"
    r"(?:\s*\(\s*or\s+[A-G](?:#|b)?[A-Za-z0-9]*\s*\))?$"
)
FORM_RE = re.compile(r"\((marcha|valsa|mazurka|Marsch|Walzer|Mazurka)\)",
                     re.IGNORECASE)
AUTHOR_RE = re.compile(r"^(?:of|gew)\.?\s+.*$", re.IGNORECASE)
NUM_RE = re.compile(r"^(\d{1,2})[.\s]+(.*)$")
CAPO_RE = re.compile(r"^CAPO\s+([IVX]+)\s*$", re.IGNORECASE)
FORM_PT = {"marcha": "marcha", "valsa": "valsa", "mazurka": "mazurka",
           "marsch": "marcha", "walzer": "valsa"}


def clean(t: str) -> str:
    return t.replace(REPL, "").replace("\t", " ").strip()


def canonical_author(raw):
    """'of. Pd Sebastiao   (marcha)' -> 'Pd Sebastiao' (None if empty)."""
    if not raw:
        return None
    a = re.sub(r"^(?:of|gew)\.?\s+", "", raw, flags=re.IGNORECASE)
    a = re.sub(r"\s*\((?:marcha|valsa|mazurka|Marsch|Walzer|Mazurka)\)\s*$",
               "", a, flags=re.IGNORECASE)
    a = re.sub(r"\s+", " ", a).strip()
    return a or None


# ---------------------------------------------------------------------------
# PDF line extraction
# ---------------------------------------------------------------------------

def page_lines(page, chord_mode: bool = False):
    """Return a list of lines {text, chord, h} for one PDF page.

    Blank lines (stanza breaks) are represented as {"text": "", "chord": None}.
    Leading/trailing blank lines are dropped. `h` is the max font size on the
    line (kept for diagnostics).
    """
    d = page.get_text("dict")
    rows = []
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            y = (l["bbox"][1] + l["bbox"][3]) / 2
            spans = [
                {
                    "x0": s["bbox"][0],
                    "text": s["text"],
                    "size": s["size"],
                    "bold": "Bold" in s["font"],
                    "italic": "Italic" in s["font"],
                }
                for s in l["spans"]
            ]
            if any(s["text"].strip() for s in spans):
                rows.append([y, spans])
    if not rows:
        return []
    rows.sort(key=lambda r: r[0])
    # merge rows that share a visual line
    merged = []
    for y, spans in rows:
        if merged and abs(y - merged[-1][0]) < 4:
            merged[-1][1].extend(spans)
        else:
            merged.append([y, spans])
    gaps = [merged[i + 1][0] - merged[i][0] for i in range(len(merged) - 1)]
    med_gap = statistics.median(gaps) if gaps else 18

    out = []
    prev_y = None
    for y, spans in merged:
        if prev_y is not None and (y - prev_y) > 1.7 * med_gap:
            out.append({"text": "", "chord": None, "h": 0, "y": None})
        prev_y = y
        spans.sort(key=lambda s: s["x0"])
        h = max(s["size"] for s in spans)
        if chord_mode:
            text, chord = split_chord(spans)
        else:
            text = clean("".join(s["text"] for s in spans))
            chord = None
        out.append({"text": text, "chord": chord, "h": h, "y": y})
    while out and not out[0]["text"]:
        out.pop(0)
    while out and not out[-1]["text"]:
        out.pop()
    return out


# ---------------------------------------------------------------------------
# Repeat bars (vertical line left of a stanza: the marked lines are repeated)
# ---------------------------------------------------------------------------

def page_bars(page, x_max=52.0, min_h=8.0):
    """Vertical repeat bars on a page as [{x, y0, y1}].

    Bars are hand-drawn vector lines just left of the text (x < x_max);
    the author's x varies 38-50 pt from bar to bar.
    """
    bars = []
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.x - b.x) >= 1 or a.x >= x_max:
                continue
            y0, y1 = min(a.y, b.y), max(a.y, b.y)
            if y1 - y0 >= min_h:
                bars.append({"x": round(a.x, 1), "y0": y0, "y1": y1})
    return bars


def bars_for_lines(raw_bars, lines):
    """Map raw y-range bars onto line-index ranges of `lines`."""
    out = []
    for rb in raw_bars:
        idx = [i for i, l in enumerate(lines)
               if l.get("y") is not None
               and rb["y0"] - 2 <= l["y"] <= rb["y1"] + 2]
        if idx:
            out.append({"x": rb["x"], "start": min(idx), "end": max(idx)})
    return sorted(out, key=lambda b: (b["start"], b["x"]))


def top_offset(lines):
    """How far (in 18 pt steps) the page's first text line sits below the
    standard top (y=54). The author pushed some spreads down by hand."""
    for l in lines:
        if l["text"] and l.get("y") is not None:
            return max(0, int(round((l["y"] - 54.0) / 18.0)) * 18)
    return 0


def has_nested_bars(bars):
    """True when two bars with different x overlap on some line
    (a 'partial repeat inside a full repeat' — the renderer can only draw
    one bar per line and reports these)."""
    for i, a in enumerate(bars):
        for b in bars[i + 1:]:
            if a["x"] != b["x"] and a["start"] <= b["end"] and b["start"] <= a["end"]:
                return True
    return False


def has_merged_bars(bars):
    """True when two bars of the same column cover consecutive line ranges
    (e.g. lines 4-5 and 6-7). The originals show them as two bars with a
    small gap; the renderer draws one continuous bar per covered run."""
    by_x = {}
    for b in bars:
        by_x.setdefault(round(b["x"], 1), []).append(b)
    for group in by_x.values():
        flat = sorted(i for b in group for i in range(b["start"], b["end"] + 1))
        runs, cur = 0, None
        for i in flat:
            if cur is None or i > cur + 1:
                runs += 1
            cur = i
        if len(group) > runs:
            return True
    return False


PAREN_CHORD = re.compile(
    r"^\(\s*[A-G](?:#|b)?[A-Za-z0-9]*\s*\)\s+"
    r"[A-G](?:#|b)?[A-Za-z0-9]*(?:\s*/\s*[A-G](?:#|b)?[A-Za-z0-9]*)*"
    r"(\s*\(\s*or\s+[A-G](?:#|b)?[A-Za-z0-9]*\s*\))?$"
)


def is_chord_text(t):
    t = t.strip()
    return bool(t and (CHORD_LINE.match(t) or PAREN_CHORD.match(t)))


def split_chord(spans):
    """Split a musicians-book line into (lyric, chord).

    Chord = the trailing run of bold spans that reads as chords,
    e.g. 'Am / E / Am', 'G / D', 'C (or D)'. A parenthesized first chord
    prints as a regular '(' span followed by bold 'Dm) Am' — the '(' is
    regular weight in the originals and is merged back into the chord.
    """
    i = len(spans) - 1
    # skip trailing whitespace-only spans (any style)
    while i >= 0 and not spans[i]["text"].strip():
        i -= 1
    # tight: trailing bold spans that individually read as chord tokens
    j = i
    cand = []
    while j >= 0:
        s = spans[j]
        t = s["text"].strip()
        if s["bold"] and (t == "" or t == "/" or t.startswith("(or")
                          or CHORD_LINE.match(t)):
            cand.insert(0, t)
            j -= 1
        else:
            break
    cand_text = " ".join(c for c in cand if c)
    if is_chord_text(cand_text):
        # the chord run starts at j+1; everything before it is the lyric
        lyric = clean("".join(s["text"] for s in spans[:j + 1]))
        return lyric, cand_text
    # parenthesized first chord: a regular '(' span, then a bold run like
    # 'Dm) Am' (the '(' is regular weight in the originals)
    if i >= 0:
        k = i
        loose = []
        while k >= 0:
            t = spans[k]["text"].strip()
            if not t:
                k -= 1
                continue
            if not spans[k]["bold"]:
                break
            loose.insert(0, t)
            k -= 1
        if (loose and k >= 0 and not spans[k]["bold"]
                and spans[k]["text"].strip() == "("
                and is_chord_text("(" + " ".join(loose))):
            lyric = clean("".join(s["text"] for s in spans[:k]))
            return lyric, "(" + " ".join(loose)
    return clean("".join(s["text"] for s in spans)), None


# ---------------------------------------------------------------------------
# Index + title-page parsing
# ---------------------------------------------------------------------------

def strip_key(title: str) -> str:
    """Remove a trailing key like 'Cm' or 'C (or D)' from an index title."""
    title = re.sub(r"\s*[A-G](?:#|b)?[A-Za-z0-9]*\s*\(or [^)]*\)\s*$", "", title)
    parts = title.rsplit(" ", 1)
    if len(parts) == 2 and CHORD_LINE.match(parts[1]):
        title = parts[0]
    return title.strip()


def find_index(doc):
    """Find the index page(s) and return ({number: title_pt}, first_page)."""
    index = {}
    last_idx_page = -1
    for i in range(min(8, len(doc))):
        lines = page_lines(doc[i])
        hits = []
        for l in lines:
            if not l["text"]:
                continue
            m = NUM_RE.match(l["text"])
            if m and m.group(2) and m.group(2)[0].isupper():
                hits.append(m)
        if len(hits) >= 8:
            # a (possibly multi-page) index page
            last_idx_page = i
            for m in hits:
                index[int(m.group(1))] = strip_key(clean(m.group(2)))
        elif last_idx_page != -1:
            break
    return index, last_idx_page


def is_title_cont(t):
    """A line that looks like a wrapped ALL-CAPS title continuation."""
    alpha = [c for c in t if c.isalpha()]
    return bool(alpha) and all(c.isupper() for c in alpha) and len(t) <= 60


def is_meta(t):
    return bool(FORM_RE.search(t) or AUTHOR_RE.match(t))


def meta_within(lines, n=2):
    """True if a meta line occurs within the first n lines (blanks ignored)."""
    for l in lines[:n]:
        t = l["text"]
        if is_meta(t):
            return True
        if t:
            return False
    return False


def split_title_page(lines):
    """lines[0] = numbered title line.

    Returns (title, author_raw, form_raw, form_word, body_lines, title_size,
    author_form_together) where body_lines keeps stanza structure but drops
    the author line, a standalone form line and leading blanks.
    - title_size: rendered title font size (the author used 18 pt and 16 pt
      titles manually; keep it verbatim).
    - form_raw: the form token as printed, incl. parens and original spacing
      ("(Marsch)", "( marcha )", ...); form_word: the bare word ("Marsch").
    - author_form_together: the form token sits on the author line
      (right-aligned) instead of its own line — a manual choice in the
      originals, kept verbatim.
    """
    title_size = lines[0]["h"]
    title = clean(NUM_RE.match(lines[0]["text"]).group(2))
    body = list(lines[1:])
    while body and is_title_cont(body[0]["text"]) and meta_within(body[1:3]):
        title += " " + body[0]["text"]
        body = body[1:]
    author = None
    form_raw = None
    form_word = None
    author_form_together = False
    for l in body[:3]:
        t = l["text"]
        fm = FORM_RE.search(t)
        if fm and form_raw is None:
            form_raw = fm.group(0).strip()
            form_word = fm.group(1)
            if author is None and AUTHOR_RE.match(t):
                author = t
                author_form_together = True
        if author is None and AUTHOR_RE.match(t):
            author = t
    out = []
    done_author = False
    done_formline = False
    for l in body:
        t = l["text"]
        if not done_author and author is not None and t == author:
            done_author = True
            continue
        if (not done_formline and form_raw is not None
                and re.fullmatch(r"\s*" + re.escape(form_raw) + r"\s*", t,
                                 re.IGNORECASE)):
            done_formline = True
            continue
        out.append(l)
    while out and not out[0]["text"]:
        out.pop(0)
    return title, author, form_raw, form_word, out, title_size, \
        author_form_together


# ---------------------------------------------------------------------------
# Book extractors
# ---------------------------------------------------------------------------

def extract_singers(doc):
    index, idx_page = find_index(doc)
    hymns = {}
    current = None
    for i in range(idx_page + 1, len(doc)):
        lines = page_lines(doc[i])
        if not lines:
            continue
        m = NUM_RE.match(lines[0]["text"])
        # PT title page: same number as the hymn we just opened (DE title page)
        if (m and current is not None and "_pending_de" in current
                and int(m.group(1)) == current["number"]):
            (_t, author_pt, form_pt_raw, form_pt_word, pl, title_pt_size,
             _together) = split_title_page(lines)
            current["author_pt"] = author_pt
            current["form_pt_raw"] = form_pt_raw
            current["form_pt"] = form_pt_word
            current["title_pt_size"] = title_pt_size
            unit = {"de": current.pop("_pending_de"),
                    "pt": [l["text"] for l in pl]}
            bars = bars_for_lines(page_bars(doc[i]), pl)
            if bars:
                unit["bars"] = bars
            off = top_offset(lines)
            if off:
                unit["top_offset"] = off
            if current.pop("_pending_de_offset", 0) != off:
                current.setdefault("_issues", []).append(
                    "DE/PT top offset mismatch")
            current["units"].append(unit)
            continue
        if m and int(m.group(1)) in index:
            num = int(m.group(1))
            (title, author_de, form_de_raw, form_de_word, body,
             title_de_size, _together) = split_title_page(lines)
            current = {"number": num, "title_de": title,
                       "form_de_raw": form_de_raw, "form_de": form_de_word,
                       "author_de": author_de, "title_de_size": title_de_size,
                       "form_pt": None, "form_pt_raw": None,
                       "author_pt": None, "title_pt_size": None, "units": []}
            hymns[num] = current
            current["_pending_de"] = [l["text"] for l in body]
            current["_pending_de_offset"] = top_offset(lines)
            continue
        if current is None:
            continue
        last = current["units"][-1]
        if "pt" not in last:
            last["pt"] = [l["text"] for l in lines]
            bars = bars_for_lines(page_bars(doc[i]), lines)
            if bars:
                last["bars"] = bars
            off = top_offset(lines)
            if off:
                last["top_offset"] = off
        else:
            unit = {"de": [l["text"] for l in lines]}
            off = top_offset(lines)
            if off:
                unit["top_offset"] = off
            current["units"].append(unit)
    for h in hymns.values():
        if "_pending_de" in h:
            h["units"].append({"de": h.pop("_pending_de"), "pt": None})
    return hymns, index


def _unit(lines, raw_bars, off=0):
    """A musicians unit: the page's lines plus its repeat bars."""
    unit = {"lines": [{"text": l["text"], "chord": l["chord"], "h": l["h"]}
                      for l in lines]}
    bars = bars_for_lines(raw_bars, lines)
    if bars:
        unit["bars"] = bars
    if off:
        unit["top_offset"] = off
    return unit


def extract_musicians(doc):
    index, idx_page = find_index(doc)
    hymns = {}
    current = None
    title_pages = []  # (page_index, number)
    blank_pages = []  # page indices
    for i in range(idx_page + 1, len(doc)):
        lines = page_lines(doc[i], chord_mode=True)
        if not lines:
            if current is not None:
                blank_pages.append(i)
            continue
        m = NUM_RE.match(lines[0]["text"])
        if m is not None and int(m.group(1)) in index:
            num = int(m.group(1))
            # key: bold trailing chord, else a plain trailing chord token
            first = lines[0]
            key = first["chord"]
            if key is None:
                # plain trailing chord token, decided against the index
                # title: "ALEGRIA VERDADEIRA D" -> key D, but
                # "O CAMINHO, A VERDADE E A" (wrapped title) -> no key
                raw = re.sub(r"\s+", " ",
                             NUM_RE.match(first["text"]).group(2))
                tno = raw.upper()
                want = re.sub(r"\s+", " ", (index.get(num) or "").upper())
                if want and tno.startswith(want + " "):
                    # slice the original (un-uppercased) tail as the key
                    cand = raw[len(want):].strip()
                    if is_chord_text(cand):
                        key = cand
                        first = dict(first, text=re.sub(
                            r"\s*" + re.escape(cand) + r"\s*$", "",
                            first["text"]).strip())
                        lines = [first] + lines[1:]
            # key on its own line below the title (a long-title quirk)
            if key is None:
                for l in lines[1:3]:
                    if not l["text"] and l["chord"] and is_chord_text(l["chord"]):
                        key = l["chord"]
                        lines = [x for x in lines if x is not l]
                        break
            # key riding the wrapped continuation line of the title
            if key is None and len(lines) > 1 and lines[1]["chord"] \
                    and is_title_cont(lines[1]["text"]):
                key = lines[1]["chord"]
            (title, author_raw, form_raw, form_word, body, title_size,
             author_form_together) = split_title_page(lines)
            capo = None
            for l in body[:3]:
                cm = CAPO_RE.match(l["text"])
                if cm:
                    capo = cm.group(1).upper()
                    body = [x for x in body if x is not l]
                    break
            while body and not body[0]["text"]:
                body.pop(0)
            current = {"title": title, "key": key, "capo": capo,
                       "form": FORM_PT.get((form_word or "").lower()),
                       "form_raw": form_raw,
                       "author_raw": author_raw, "title_size": title_size,
                       "author_form_together": author_form_together,
                       "units": []}
            hymns[num] = current
            title_pages.append((i, num))
            current["units"].append(
                _unit(body, page_bars(doc[i]), top_offset(lines)))
            continue
        if current is not None:
            current["units"].append(
                _unit(lines, page_bars(doc[i]), top_offset(lines)))

    # blank pages that sit between two hymns (end-of-book blanks are ignored)
    blank_after = {}
    for bp in blank_pages:
        prev = [n for (p, n) in title_pages if p < bp]
        nxt = [n for (p, n) in title_pages if p > bp]
        if prev and nxt:
            blank_after[prev[-1]] = blank_after.get(prev[-1], 0) + 1
    return hymns, index, blank_after


# ---------------------------------------------------------------------------
# Master assembly
# ---------------------------------------------------------------------------

def build_master(singers, musicians, blank_after, index_pt):
    hymns = []
    issues = []
    all_nums = sorted(set(singers) | set(musicians) | set(index_pt))
    for n in all_nums:
        s = singers.get(n)
        m = musicians.get(n)
        h = {
            "number": n,
            "title_pt": index_pt.get(n),
            "title_de": s["title_de"] if s else None,
            "form": (FORM_PT.get((s["form_de"] or "").lower())
                     if s and s.get("form_de") else
                     (m["form"] if m else None)),
            "author": None,
            "key": m["key"] if m else None,
            "capo": m["capo"] if m else None,
            "singers": None,
            "musicians": None,
        }
        if s:
            h["singers"] = {
                "form_de": s["form_de"],
                "form_de_raw": s.get("form_de_raw"),
                "form_pt": s["form_pt"],
                "form_pt_raw": s.get("form_pt_raw"),
                "author_de": s["author_de"],
                "author_pt": s["author_pt"],
                "title_de_size": s.get("title_de_size"),
                "title_pt_size": s.get("title_pt_size"),
                "units": s["units"],
            }
            for ui, u in enumerate(s["units"]):
                de_nb = [l for l in (u["de"] or []) if l]
                pt_nb = [l for l in (u["pt"] or []) if l]
                if u["pt"] is None:
                    issues.append(f"hymn {n} unit {ui+1}: DE page without PT page")
                elif len(de_nb) != len(pt_nb):
                    issues.append(f"hymn {n} singers unit {ui+1}: DE/PT line "
                                  f"mismatch ({len(de_nb)} vs {len(pt_nb)})")
                if u.get("bars") and has_nested_bars(u["bars"]):
                    issues.append(
                        f"hymn {n} singers unit {ui+1}: nested repeat bars "
                        f"(only the outer bar is rendered)")
                if u.get("bars") and has_merged_bars(u["bars"]):
                    issues.append(
                        f"hymn {n} singers unit {ui+1}: adjacent repeat bars "
                        f"merge into one")
            for iss in s.get("_issues", []):
                issues.append(f"hymn {n} singers: {iss}")
        if m:
            h["musicians"] = {
                "form": m["form"],
                "form_raw": m.get("form_raw"),
                "author": m["author_raw"],
                "author_form_together": m.get("author_form_together", False),
                "title_size": m.get("title_size"),
                "units": m["units"],
                "blank_after": blank_after.get(n, 0),
            }
            for ui, u in enumerate(m["units"]):
                if u.get("bars") and has_nested_bars(u["bars"]):
                    issues.append(
                        f"hymn {n} musicians unit {ui+1}: nested repeat bars "
                        f"(only the outer bar is rendered)")
                if u.get("bars") and has_merged_bars(u["bars"]):
                    issues.append(
                        f"hymn {n} musicians unit {ui+1}: adjacent repeat "
                        f"bars merge into one")
        h["author"] = (canonical_author(m["author_raw"]) if m else None
                       or (canonical_author(s.get("author_pt"))
                           or canonical_author(s.get("author_de")) if s else None))
        if not s:
            issues.append(f"hymn {n}: no translation (musicians-only)")
        if not m:
            issues.append(f"hymn {n}: no chords (singers-only)")
        hymns.append(h)
    return hymns, issues


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)
    singers_path, musicians_path, out_path = sys.argv[1:4]

    sdoc = fitz.open(singers_path)
    mdoc = fitz.open(musicians_path)

    singers, index_s = extract_singers(sdoc)
    musicians, index_m, blank_after = extract_musicians(mdoc)

    # PT titles: musicians index is the more complete one (single-line titles)
    index_pt = {**index_s, **index_m}

    hymns, issues = build_master(singers, musicians, blank_after, index_pt)

    book = {
        "book": {
            "id": "fluente-luz-universal",
            "title": "Fluente Luz Universal",
            "pair": ["pt", "de"],
            "singers_pdf": singers_path,
            "musicians_pdf": musicians_path,
        },
        "hymns": hymns,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(book, f, ensure_ascii=False, indent=2)

    print(f"singers hymns: {len(singers)}, musicians hymns: {len(musicians)}, "
          f"master hymns: {len(hymns)}")
    print(f"units per book: singers={sum(len(h['units']) for h in singers.values())}, "
          f"musicians={sum(len(h['units']) for h in musicians.values())}")
    print(f"blank pages between hymns: {blank_after}")
    if issues:
        print(f"\n{len(issues)} issues to review:")
        for i in issues:
            print("  -", i)
    else:
        print("no issues")


if __name__ == "__main__":
    main()
