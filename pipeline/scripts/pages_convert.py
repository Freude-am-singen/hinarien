#!/usr/bin/env python3
"""Convert .docx files to .pages and .pdf using Pages 15+ via AppleScript.

Usage:
    python3 pages_convert.py DOCX [DOCX ...]

For each DOCX, writes <name>.pages and <name>.pdf next to it.

Requires the current Pages (bundle id com.apple.Pages). Export to the
modern .pages container uses the AppleScript constant "Pages 09" (the
sdef enumerator); "as Pages" fails with -1728 on Pages 15.
"""

import os
import shutil
import subprocess
import sys
import tempfile

APP_ID = "com.apple.Pages"
# Pages is sandboxed and only has access to approved locations; the
# per-user opencode temp dir is pre-approved on this machine.
STAGE_DIR = ("/private/var/folders/bz/cq1mxqzn5239cq9c70rnyc8c0000gn/"
             "T/opencode/pages_convert")


def ensure_pages_running():
    subprocess.run(["open", "-b", APP_ID], check=False)


def convert(docx_path):
    base = docx_path[:-5] if docx_path.lower().endswith(".docx") else docx_path
    pages_out = base + ".pages"
    pdf_out = base + ".pdf"
    os.makedirs(STAGE_DIR, exist_ok=True)
    staged = os.path.join(STAGE_DIR, os.path.basename(docx_path))
    shutil.copy(docx_path, staged)
    s_pages = os.path.join(STAGE_DIR, os.path.basename(pages_out))
    s_pdf = os.path.join(STAGE_DIR, os.path.basename(pdf_out))
    script = f'''
with timeout of 300 seconds
    tell application id "{APP_ID}"
        set theDoc to open (POSIX file "{staged}")
        delay 3
        export theDoc to (POSIX file "{s_pages}") as Pages 09
        export theDoc to (POSIX file "{s_pdf}") as PDF
        close theDoc saving no
    end tell
end timeout
return "ok"
'''
    r = subprocess.run(["osascript", "-e", script],
                       capture_output=True, text=True, timeout=360)
    if r.returncode != 0:
        print(f"FAIL {docx_path}: {r.stderr.strip()}", file=sys.stderr)
        return False
    shutil.move(s_pages, pages_out)
    shutil.move(s_pdf, pdf_out)
    print(f"ok   {docx_path} -> {pages_out}, {pdf_out}")
    return True


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    ensure_pages_running()
    import time
    time.sleep(6)
    ok = True
    for docx in sys.argv[1:]:
        if not os.path.isfile(docx):
            print(f"missing: {docx}", file=sys.stderr)
            ok = False
            continue
        ok = convert(docx) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
