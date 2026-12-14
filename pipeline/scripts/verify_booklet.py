#!/usr/bin/env python3
"""Standing verification suite: master JSON + rendered PDFs -> facts.

Usage:
    python3 verify_booklet.py MASTER_JSON [OUT_DIR] [--pages S:M]

Every check reads the RENDERED PDFs (never the renderer code):
  1. census            - page count per booklet (checked if --pages given)
  2. text identity     - every master line (both booklet sides) appears,
                         in order, on the hymn's pages
  3. chord bold        - (musicians) every master chord is present,
                         right-aligned, and BOLD on all of its spans
                         (the Pages font-steal census, 2026-12-14)
  4. EN/PT y-identity  - (singers) DE and PT y-lists per spread
  5. bar ink           - 864 dpi run-scan, outer x46-48 / inner x50-52,
                         expected ink from the master's bars (incl. the
                         fixed-book page-2 first-verse bar copy)
  6. end marks         - (book option "end_mark") count + centered
  7. title y           - (fixed books) first line of every hymn at 30.26
  8. bottom margin     - no text below y0 = 545

Line mapping is an ordered text walk (master line k is consumed by the
next rendered line whose left text equals it), so the suite is
independent of verse font size - it works for fixed and legacy books.
"""
import json
import re
import sys

import fitz
import importlib.util

_spec = importlib.util.spec_from_file_location(
    "rb", "pipeline/scripts/render_booklets.py")
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)

norm = lambda s: " ".join(s.split())


def page_lines(doc, pno):
    """[(y0, size, left_text, right_text, right_bold, left_bold)] y-sorted.

    The RIGHT (chord) part is the line's TRAILING run of bold spans
    with x0 >= 100 (chords are bold, right-aligned, and may themselves
    be split across spans). Everything else is LEFT text: long legacy
    lines cross x = 100 and even split mid-word across font sizes
    (the 16 pt last-char span of a 9 pt shrunk line). Chords often
    ride a separate tab-split line a few pt off (bold fonts change
    baseline), so right-only lines are kept."""
    out = []
    for b in doc[pno].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            spans = sorted((s for s in l["spans"] if s["text"].strip()),
                           key=lambda s: s["bbox"][0])
            if not spans:
                continue
            rspans = []
            for s in reversed(spans):
                if s["bbox"][0] >= 100 and "Bold" in s["font"]:
                    rspans.insert(0, s)
                else:
                    break
            lspans = spans[:len(spans) - len(rspans)]
            left = norm("".join(s["text"] for s in lspans))
            right = norm("".join(s["text"] for s in rspans))
            rbold = bool(rspans) and all("Bold" in s["font"] for s in rspans)
            lbold = any("Bold" in s["font"] for s in lspans)
            out.append((l["bbox"][1], max(s["size"] for s in spans),
                        left, right, rbold, lbold))
    out.sort()
    return out


def title_zone(doc, pno):
    """(title_text, is_title): the page's LEADING title block, or
    ('', False) for a page that does not start with a title.

    Title = the page's first line BOLD (left), possibly WRAPPED over
    up to 3 consecutive bold lines (legacy titles sit at 53–72 pt,
    fixed books at 30.3 pt — no absolute y works; the key line rides
    the last title line on the RIGHT and is excluded). Continuation
    pages start with a regular verse line."""
    # the first LEFT line (right-only key/chord lines may share its y)
    rows = page_lines(doc, pno)
    first = next((r for r in rows if r[2]), None)
    if first is None or not first[5]:
        return "", False
    ys = first[0]
    zone = [t for _y, t in sorted(
        ((r[0], r[2]) for r in rows
         if r[2] and r[5] and ys <= r[0] <= ys + 3 * 26),
        key=lambda p: p[0])]
    return norm(" ".join(zone)), True


def label_sets(master, name):
    """Per hymn (booklet order): the normalized title texts the renderer
    puts on the page(s) - the same construction render_booklets uses."""
    seq = master["book"].get("numbering") == "sequential"
    out = []
    for hidx, h in enumerate(master["hymns"], 1):
        if not h.get(name):
            out.append(None)
            continue
        if name == "singers":
            de = (h.get("label_de") or h.get("label_singers")
                  or (f"{h['number']} {h['title_de'] or h['title_pt']}"
                      if h.get("number") is not None else None))
            pt = (h.get("label_singers")
                  or (f"{h['number']} {h['title_pt']}"
                      if h.get("number") is not None else None))
            if seq:
                de = rb.renumber_label(de, hidx) if de else None
                pt = rb.renumber_label(pt, hidx) if pt else None
            labels = [de, pt]
        else:
            # mirrors render_booklets' hdr_specs: stored label keeps
            # its printed number (dot inserted on the first match);
            # hymns without a stored label get "N. TITLE"
            if seq:
                lab = rb.renumber_label(
                    h.get("label")
                    or (f"{h['number']}. {h['title_pt']}"
                        if h.get("number") is not None else None),
                    hidx, dotted=True)
            elif h.get("label"):
                lab = h["label"]
                if h.get("number") is not None:
                    lab = lab.replace(f"{h['number']} ",
                                      f"{h['number']}. ", 1)
            else:
                lab = (f"{h['number']}. {h['title_pt']}"
                       if h.get("number") is not None else None)
            labels = [lab]
        out.append({norm(t) for t in labels if t})
    return out


def hymn_pages(doc, lsets):
    """hymn index -> (title_page, [all pages]) 0-based.

    A page belongs to the next (in booklet order) hymn whose title is a
    PREFIX of the page's title zone (fixed books wrap long titles, so
    the rendered first line is only the first fragment). Headerless
    pages (continuations, section/TOC/front pages) stay with the
    current hymn until a later title appears. Works with de==pt
    labels, renumbering and section-page parity flips alike."""
    hp, current, start = {}, -1, None
    for pno in range(len(doc)):
        zone, bold = title_zone(doc, pno)
        if not zone or not bold:
            continue
        for hi in range(current + 1, len(lsets)):
            if lsets[hi] and any(zone == lab or zone.startswith(lab)
                                  or lab.startswith(zone)
                                  for lab in lsets[hi]):
                if current >= 0:
                    hp[current] = (start, list(range(start, pno)))
                current, start = hi, pno
                break
    if current >= 0:
        last = len(doc)
        while last > start and not page_lines(doc, last - 1):
            last -= 1
        hp[current] = (start, list(range(start, last)))
    return hp


def walk(master_lines, pages, doc):
    """Ordered master -> rendered line walk.

    ymap[line_idx] = (page, y0, right_text, right_bold) for every
    consumed non-blank master line; returns (ymap, want, got)."""
    rendered = []
    for p in pages:
        for row in page_lines(doc, p):
            rendered.append((p, *row))
    ymap, k = {}, 0
    for p, y0, _size, left, right, rbold, _lbold in rendered:
        while k < len(master_lines) and not master_lines[k]:
            k += 1
        if k >= len(master_lines):
            break
        if left == norm(master_lines[k]):
            ymap[k] = (p, y0, right, rbold)
            k += 1
    want = sum(1 for t in master_lines if t)
    got = sum(1 for t in master_lines[:k] if t)
    return ymap, want, got


def ink_at(doc, pno, x0, x1, ymid):
    pm = doc[pno].get_pixmap(matrix=fitz.Matrix(12, 12),
                             clip=fitz.Rect(x0, ymid - 1, x1, ymid + 1))
    dark = sum(1 for i in range(0, len(pm.samples), 3)
               if pm.samples[i] < 128)
    return dark > 30


def main():
    raw = sys.argv[1:]
    args, opts, i = [], {}, 0
    while i < len(raw):
        a = raw[i]
        if a.startswith("--"):
            if "=" in a:
                opts[a.split("=", 1)[0]] = a.split("=", 1)[1]
            elif i + 1 < len(raw):
                opts[a] = raw[i + 1]
                i += 1
            else:
                opts[a] = ""
        else:
            args.append(a)
        i += 1
    if len(args) < 1:
        print(__doc__)
        sys.exit(1)
    master = json.load(open(args[0]))
    out = args[1] if len(args) > 1 else "pipeline/out"
    book = master["book"]
    fixed = book.get("typography") == "fixed"
    fails = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    docs, hps = {}, {}
    for name in ("singers", "musicians"):
        p = f"{out}/{book['id']}_{name}.pdf"
        try:
            with open(p, "rb"):
                pass
            docs[name] = fitz.open(p)
        except OSError:
            print(f"-- {name}: no PDF at {p} (skipped)")
            continue
        hps[name] = hymn_pages(docs[name], label_sets(master, name))
        thresh = 2 if name == "singers" else 1
        multi = [str(master["hymns"][i]["number"])
                 for i, pg in sorted(hps[name].items())
                 if len(pg[1]) > thresh]
        missing = [master["hymns"][i]["number"] for i
                   in range(len(master["hymns"]))
                   if master["hymns"][i].get(name) and i not in hps[name]]
        print(f"== {name}: {len(docs[name])} pp, {len(hps[name])} hymns, "
              f"multi-page {multi}"
              + (f", MISSING {missing}" if missing else ""))
        check(not missing, f"{name}: hymns without a title page {missing}")
    if "--pages" in opts:
        ws, wm = opts["--pages"].split(":")
        if "singers" in docs:
            check(len(docs["singers"]) == int(ws),
                  f"singers census {len(docs['singers'])} != {ws}")
        if "musicians" in docs:
            check(len(docs["musicians"]) == int(wm),
                  f"musicians census {len(docs['musicians'])} != {wm}")

    sides = 0
    # ---- 2. text identity + 3. chord bold (musicians) ----
    chord_total, chord_bad = 0, []
    for hi, h in enumerate(master["hymns"]):
        n = h["number"]
        if "singers" in docs and h.get("singers") and hi in hps["singers"]:
            u = h["singers"]["units"][0]
            pgs = hps["singers"][hi][1]
            for key in ("de", "pt"):
                # both sides walk the hymn's full page run: the walk
                # consumes each side's lines from its own pages and
                # skips the other side's text (no parity assumption)
                ymap, want, got = walk(u[key], pgs, docs["singers"])
                check(got == want and len(ymap) == want,
                      f"singers {n} {key}: {got}/{want} lines")
                sides += 1
        if ("musicians" in docs and h.get("musicians")
                and hi in hps["musicians"]):
            u = h["musicians"]["units"][0]
            lines = [l["text"] for l in u["lines"]]
            chords = [l["chord"] for l in u["lines"]]
            pgs = hps["musicians"][hi][1]
            ymap, want, got = walk(lines, pgs, docs["musicians"])
            check(got == want and len(ymap) == want,
                  f"musicians {n}: {got}/{want} lines")
            for i in range(len(lines)):
                if not chords[i]:
                    continue
                chord_total += 1
                if i not in ymap:
                    continue
                p, y0, right, rbold = ymap[i]
                if right and norm(right) == norm(chords[i]):
                    bold_ok = rbold
                else:
                    # tab-split chord: a right-only line within 8 pt
                    # (fixed shrink lines sit up to ~3.2 pt off, legacy
                    # 9 pt lines up to ~6.4 pt; the text-equality
                    # below keeps the window safe)
                    cand = [row for row in page_lines(docs["musicians"], p)
                            if not row[2] and row[3] and abs(row[0] - y0) <= 8.0]
                    cand = [c for c in cand if norm(c[3]) == norm(chords[i])]
                    if cand:
                        right, bold_ok = cand[0][3], cand[0][4]
                    else:
                        right = right or "?"
                        bold_ok = False
                if norm(right) != norm(chords[i]):
                    chord_bad.append(f"musicians {n} L{i+1}: {right!r} "
                                     f"!= {chords[i]!r}")
                elif not bold_ok:
                    chord_bad.append(f"musicians {n} L{i+1}: {chords[i]!r} "
                                     f"NOT BOLD (p{p+1})")
    print(f"text identity: {sides} singer sides checked "
          f"({'PASS' if not any('singers' in f for f in fails) else 'FAIL'})")
    print(f"chords: {chord_total} master chords, {len(chord_bad)} bad "
          f"(missing or not bold)")
    for x in chord_bad[:12]:
        print("   ", x)
    check(not chord_bad, "chord bold census")

    # ---- 4. EN/PT y-identity (singers spreads) ----
    # Fixed books only: the line-for-line spread alignment is a house
    # rule for them. Legacy reproductions (fluente M1, test-caminho)
    # may flow the two languages at different y's (e.g. fluente hymn
    # 50: the DE title wraps, the PT does not; test-caminho hymn 24
    # the same) - text identity above still covers them.
    if "singers" in docs and fixed:
        bady = 0
        for hi, h in enumerate(master["hymns"]):
            n = h["number"]
            if hi not in hps["singers"]:
                continue
            pgs = hps["singers"][hi][1]
            for i in range(0, len(pgs) - 1, 2):
                # each page's leading bold title block is excluded:
                # continuation spreads may carry the title on one side
                # only (legacy fluente hymn 50) while the verse region
                # must face across
                def verse_ys(p):
                    # exclude the leading BOLD title block only (it may
                    # exist on one side of a continuation spread);
                    # everything else must face across
                    rows = page_lines(docs["singers"], p)
                    first = next((r for r in rows if r[2]), None)
                    if first is not None and first[5]:
                        yL = first[0]
                        rows = [r for r in rows
                                if not (r[5] and yL - 1 <= r[0]
                                        <= yL + 78)]
                    return [round(r[0], 1) for r in rows if r[2]]

                ye, yp = verse_ys(pgs[i]), verse_ys(pgs[i + 1])
                if ye != yp:
                    bady += 1
                    print(f"  y-mismatch hymn {n} p{pgs[i]+1}/p{pgs[i+1]+1}")
        check(bady == 0, f"EN/PT y mismatches: {bady}")
        print(f"EN/PT y-identity: {'PASS' if bady == 0 else 'FAIL'}")

    # ---- 5. bar ink (864 dpi, master bars, PT side only) ----
    for name in ("singers", "musicians"):
        if name not in docs:
            continue
        total, badbars = 0, []
        for hi, h in enumerate(master["hymns"]):
            n = h["number"]
            if hi not in hps[name] or not h.get(name):
                continue
            u = h[name]["units"][0]
            su = (h.get("singers") or {}).get("units") or [{}]
            su = su[0]
            bars = u.get("bars", su.get("bars")) or []
            binn = u.get("bars_in", su.get("bars_in")) or []
            if not bars and not binn:
                continue
            pgs = hps[name][hi][1]
            full = (u["pt"] if name == "singers"
                    else [l["text"] for l in u["lines"]])
            # the walk finds each PT line on its actual page (no parity
            # assumption - section pages can flip the side)
            ymap, _w, _g = walk(full, pgs, docs[name])
            pages = list(dict.fromkeys(p for p, *_ in ymap.values()))
            if fixed and len(pages) > 1:
                va = min(i for i in ymap if ymap[i][0] == pages[1])
                bars = bars + rb._copy_first_verse_bars(
                    bars, full, va, len(full))
                binn = binn + rb._copy_first_verse_bars(
                    binn, full, va, len(full))
            for i in range(len(full)):
                if not full[i] or i not in ymap:
                    continue
                p, y0, _r, _rb = ymap[i]
                in_o = any(b["start"] <= i <= b["end"] for b in bars)
                in_i = any(b["start"] <= i <= b["end"] for b in binn)
                if fixed:
                    # strict two columns: outer 46-48, inner 50-52
                    total += 2
                    for x0, x1, want in ((46, 48, in_o), (50, 52, in_i)):
                        if ink_at(docs[name], p, x0, x1, y0 + 8) != want:
                            badbars.append(
                                f"{name} hymn {n} p{p+1} line{i+1} "
                                f"x{x0}-{x1} want={want}")
                else:
                    # legacy sources draw bars at their own x (cruzeiro
                    # hymn 36: 49.6/50.0 — not the standard columns):
                    # one sample over the whole bar band. The 5 pt
                    # range-end gap (adjacent ranges) swallows a y0+8
                    # sample on the ~10 pt pitch, so a line that CLOSES
                    # a gapped range samples near the line top instead.
                    total += 1
                    want = in_o or in_i
                    gap_end = (
                        any(b["end"] == i and any(o["start"] == i + 1
                                                  for o in bars)
                            for b in bars)
                        or any(b["end"] == i and any(o["start"] == i + 1
                                                     for o in binn)
                               for b in binn))
                    if ink_at(docs[name], p, 44, 54,
                               y0 + (2 if gap_end else 8)) != want:
                        badbars.append(
                            f"{name} hymn {n} p{p+1} line{i+1} "
                            f"band44-54 want={want}")
        print(f"bar ink ({name}): {total} line-samples, "
              f"{len(badbars)} failures")
        for b in badbars[:12]:
            print("  ", b)
        check(not badbars, "bar ink failures")

    # ---- 6. end marks ----
    if book.get("end_mark"):
        nn = len(master["hymns"])
        for name in ("singers", "musicians"):
            if name not in docs:
                continue
            want = 2 * nn if name == "singers" else nn
            marks, worst = 0, 0.0
            for pno in range(1, len(docs[name])):
                for img in docs[name][pno].get_image_info():
                    bb = img["bbox"]
                    if 10 < bb[2] - bb[0] < 25:
                        marks += 1
                        worst = max(worst,
                                    abs((bb[0] + bb[2]) / 2 - 210.0))
            print(f"end marks {name}: {marks} (want {want}), worst "
                  f"off-center {worst:.2f} pt")
            check(marks == want and worst < 1.0, f"end marks {name}")

    # ---- 7. title y (fixed books) ----
    if fixed:
        for name in ("singers", "musicians"):
            if name not in docs:
                continue
            ty = [round(page_lines(docs[name], hp[0])[0][0], 2)
                  for hp in hps[name].values()
                  if page_lines(docs[name], hp[0])]
            bad = sorted({y for y in ty if abs(y - 30.26) >= 0.5})
            check(not bad, f"{name} title y's {bad[:5]}")
            print(f"{name} title y's: "
                  f"{'ok (30.26)' if not bad else 'BAD ' + str(bad[:5])}")

    # ---- 8. bottom margin ----
    for name in ("singers", "musicians"):
        if name not in docs:
            continue
        mb = max(l[0] for pno in range(1, len(docs[name]))
                 for l in page_lines(docs[name], pno))
        check(mb < 545, f"{name} text at y={mb:.1f}")
        print(f"{name}: max text y0 {mb:.1f}")

    print()
    if fails:
        print("FAILURES:")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("ALL CHECKS PASS")


if __name__ == "__main__":
    main()
