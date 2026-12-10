#!/usr/bin/env python3
"""Verify regenerated booklets against the originals (text diff per page).

Usage:
    python3 verify_output.py GENERATED_PDF ORIGINAL_PDF OFFSET [LIMIT]

The generated PDF contains only the hymn pages (no cover/TOC), so page k of
the generated file is compared to page k+OFFSET of the original.
  Fluente Luz Universal:  singers OFFSET=5,  musicians OFFSET=3

Lines are compared whitespace-collapsed; differences are reported with
context. A page count summary is printed first.
"""

import re
import sys

import fitz


def norm(line):
    return re.sub(r"\s+", " ", line).strip()


def page_lines(path, pno):
    """Visual lines of a page: spans merged by y, joined in x order.

    A lyric and its chord (or a title and its key) may be emitted as two
    PDF lines a few points apart vertically; grouping by y and then joining
    the combined spans in x order matches how a human reads the page.
    Returns [(line_center_y, text), ...]; the y (line center, as in the
    extractor) is used to map repeat bars onto line indices.
    """
    d = fitz.open(path)[pno].get_text("dict")
    rows = []  # [y_center, [span, ...]]
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            y = (l["bbox"][1] + l["bbox"][3]) / 2
            if any(s["text"].strip() for s in l["spans"]):
                rows.append([y, list(l["spans"])])
    rows.sort(key=lambda r: r[0])
    groups = []  # visual lines: combined span lists
    for y, spans in rows:
        if groups and y - groups[-1][0] < 6:
            groups[-1][1].extend(spans)
        else:
            groups.append([y, spans])
    out = []
    for y, spans in groups:
        spans.sort(key=lambda s: s["bbox"][0])
        txt, prev_x1, size = "", None, 16
        for s in spans:
            t = s["text"]
            if not t.strip():
                txt += t
                prev_x1 = s["bbox"][2]
                continue
            # join with a space only across a real visual gap (spans split
            # mid-word must not gain a space)
            if prev_x1 is not None and s["bbox"][0] - prev_x1 > size * 0.25:
                txt += " "
            txt += t
            prev_x1 = s["bbox"][2]
            size = s["size"]
        if txt.strip():
            out.append((y, norm(txt)))
    return out


def page_bars(path, pno):
    """Vertical repeat bars: sorted [(x, y0, y1)]."""
    bars = []
    for d in fitz.open(path)[pno].get_drawings():
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.x - b.x) >= 1 or a.x >= 52:
                continue
            if max(a.y, b.y) - min(a.y, b.y) >= 8:
                bars.append((round(a.x), round(min(a.y, b.y)),
                             round(max(a.y, b.y))))
    return sorted(bars)


def bar_spans(lines, bars):
    """Bars as [(start_line, end_line), ...].

    The originals were laid out by hand, so the same stanza sits at a
    different absolute y per page; comparing which LINES a bar covers is
    the meaningful check (the line texts are already verified 1:1).
    """
    ys = [y for y, _ in lines]
    spans = []
    for _x, y0, y1 in bars:
        idx = [i for i, y in enumerate(ys) if y0 - 2 <= y <= y1 + 2]
        runs = []
        for i in idx:
            if runs and i == runs[-1][1] + 1:
                runs[-1][1] = i
            else:
                runs.append([i, i])
        spans.extend(tuple(r) for r in runs)
    return sorted(spans)


def bar_diff(gl, ol):
    """Compare bars by the line index ranges they cover."""
    if gl != ol:
        return f"repeat bars cover lines {gl} vs {ol}"
    return None


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    gen_path, orig_path = sys.argv[1], sys.argv[2]
    offset = int(sys.argv[3])
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 5

    gen = fitz.open(gen_path)
    orig = fitz.open(orig_path)
    print(f"generated: {len(gen)} pages, original: {len(orig)} pages "
          f"(offset {offset})")
    diffs = 0
    for k in range(len(gen)):
        gl = [(y, t) for y, t in page_lines(gen_path, k) if t]
        ol = [(y, t) for y, t in page_lines(orig_path, k + offset) if t]
        gl = [t for _y, t in gl]
        ol = [t for _y, t in ol]
        bdiff = bar_diff(bar_spans(page_lines(gen_path, k),
                                   page_bars(gen_path, k)),
                         bar_spans(page_lines(orig_path, k + offset),
                                   page_bars(orig_path, k + offset)))
        if gl == ol and bdiff is None:
            continue
        diffs += 1
        print(f"\n=== page {k+1} (original page {k+1+offset}): "
              f"{len(gl)} vs {len(ol)} non-blank lines")
        if bdiff:
            print(f"  {bdiff}")
        shown = 0
        for i in range(max(len(gl), len(ol))):
            g = gl[i] if i < len(gl) else "<missing>"
            o = ol[i] if i < len(ol) else "<missing>"
            if g != o:
                print(f"  gen: {g[:70]!r}")
                print(f"  orig: {o[:70]!r}")
                shown += 1
            if shown >= limit:
                print("  ... (more diffs on this page)")
                break
    print(f"\n{diffs} of {len(gen)} pages differ")


if __name__ == "__main__":
    main()
