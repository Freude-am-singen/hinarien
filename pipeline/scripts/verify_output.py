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
    for _, spans in groups:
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
            out.append(txt)
    return [norm(t) for t in out]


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
        gl = page_lines(gen_path, k)
        ol = page_lines(orig_path, k + offset)
        gl = [l for l in gl if l]
        ol = [l for l in ol if l]
        if gl == ol:
            continue
        diffs += 1
        print(f"\n=== page {k+1} (original page {k+1+offset}): "
              f"{len(gl)} vs {len(ol)} non-blank lines")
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
