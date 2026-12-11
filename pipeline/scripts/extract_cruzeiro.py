#!/usr/bin/env python3
"""Extract hymn master data from the Hymnarium Santo Cruzeiro source PDF.

Usage:
    python3 extract_cruzeiro.py SOURCE_PDF OUTPUT_JSON [--debug]

--debug prints a QA report and writes no output.

Source layout model (decoded by inspection of the full book):
  - Each page is one reading stream: left column top->bottom, then right
    column (split x ~ 300).
  - A hymn = header line ("N - TITLE", possibly wrapped into a continued
    all-caps line; unnumbered entries use "(Hino N) - ..." or a bare
    title), then meta lines (form, annotations, 11 pt prose notes), then
    the PT block and the DE block.
  - PT and DE are each a contiguous run of rows in STREAM ORDER, but they
    start at different stream points (a PT block may finish in the left
    column while its DE block already started at the top of the right
    column).  Rows are therefore language-classified: each lyric line
    joins the open hymn's PT or DE sequence.  A header starts a new
    hymn; the terminator line closes the current one.
  - Chords float on their own rows ABOVE the text line, same column.  A
    chord row's tokens are all chord symbols (strict case-sensitive
    pattern incl. C/Am, Fis-m, HØ, 3x).  A chord row binds to the next
    lyric row of the same column close enough to be in the same stanza.
  - Repeat bars: hand-drawn vertical lines left of the text
    (x ~ 40-70 in the left column, ~ 305-350 right); mapped onto the
    covered text lines of the block (PT or DE) they sit next to.
  - DE lines that are too wide wrap into continuation lines starting
    lowercase; those join the preceding DE line.  Remaining DE lines
    (e.g. VIVAS!) stay unpaired.

Output: the master schema of extract_booklet.py, extended with
  - hymn.number may be None; hymn.section: intro | main | diversoes
  - hymn.label (musicians title), singers.label_singers / label_de
  - singers unit "bars" (PT side) and "bars_de"; musicians unit "bars"
  - note_pt / note_de prose lines (singers render them per side)
"""
import json
import re
import sys
import statistics

import fitz  # PyMuPDF

# --------------------------------------------------------------- geometry
COL_SPLIT = 300.0
FOOTER_Y = 780.0
EDGE_L, EDGE_R = 57.0, 323.0      # column text left edges
EDGE_TOL = 14.0
PITCH = 17.5                       # 15 pt body rows
PITCH_DIV = 13.6                   # diversoes body rows
CHORD_BIND = 2.4                   # max gap (x pitch) to bind a chord row
STANZA_GAP = 1.7                   # stanza break = gap > x pitch
BAR_TOL = 3.0                      # bar->line mapping tolerance

TERMINATOR = "\u263c\u266b\u263c"
NUM_HDR = re.compile(r"^(\d{1,3})\s*[-\u2013\u2014]\s*(.+)$")
REF_HDR = re.compile(r"^\(Hino\s*(\d+)\)\s*[-\u2013\u2014]\s*(.*)$")
NOTE_HDR = re.compile(r"^\(HINO?\s*(\d+)", re.I)
FORM_RE = re.compile(r"Marcha|Marsch|Valsa|Walzer|Fogos|Feuerwerk"
                     r"|Feuewerk", re.I)

# chord tokens (strict, case-sensitive: lyric words never match; the
# at-edge / following-row tests below catch the rare lyric-word cases).
# German names appear as H/Hm/HØ and the -m minors Cis-m / Fis-m.
CHORD_TOK = re.compile(
    r"^(?:[A-G](?:#|b)?|Cis|Dis|Fis|Gis|Es|As|H[\u00d8\u00f8]|Hm?)"
    r"(?:maj7|min|m7|7|m|dim|-m)?"
    r"(?:/[A-G](?:#|b)?[A-Za-z0-9]*)?(?:/x)?$|^\d+x$")


def is_chord_tok(t):
    return bool(CHORD_TOK.match(t))


def is_chord_row(txt):
    toks = txt.split()
    return bool(toks) and all(is_chord_tok(t) for t in toks)

# ----------------------------------------------------- language classifier
PT_CHARS = re.compile(r"[\u00e7\u00e3\u00f5\u00e1\u00e9\u00ed\u00f3\u00fa"
                      r"\u00ea\u00e2\u00c7\u00c3\u00d5]")
PT_WORDS = {
    "nao", "meu", "meus", "minha", "minhas", "nossa", "nossas", "nosso",
    "nossos", "deus", "vos", "vossos", "vossas", "mae", "maes", "pai",
    "pais", "filho", "filhos", "filha", "filhas", "irmao", "irmaos",
    "irma", "irmas", "estrela", "estrelas", "caminho", "coracao",
    "coracoes", "luz", "mar", "terra", "ceu", "devo", "dai-me", "dai",
    "olhai", "perdoai", "botai", "tirai", "cantar", "cantei", "cantando",
    "cantos", "canticos", "venho", "vindo", "vem", "vive", "viver", "vivo",
    "vida", "vidas", "amor", "amem", "mundo", "mundos", "estou", "sinto",
    "senti", "sentir", "paz", "fria", "pilar", "estamos", "estao", "esta",
    "esse", "essa", "esses", "essas", "aquele", "aquela", "aqui", "alguem",
    "alguma", "alguns", "tambem", "sempre", "tudo", "todo", "todos",
    "toda", "todas", "mim", "posso", "poder", "poderoso", "forca", "pelo",
    "pela", "pelos", "pelas", "por", "para", "pra", "com", "sem", "sobre",
    # "e" also catches "É" (diacritic-stripped); "do" is the contraction
    # de+o; "em", "sou", "quem" have no German counterpart
    "e", "em", "do", "sou", "quem",
    "entre", "dentro", "fora", "baixo", "cima", "fim", "comeco", "comecar",
    "comecamos", "comeca", "comigo", "junto", "chamar", "chamei", "chama",
    "chamou", "chamado", "chamando", "pedir", "pido", "pedi", "pedimos",
    "pedindo", "pao", "sal", "sol", "lua", "senhor", "senhora", "povo",
    "reino", "espirito", "alma", "corpo", "sangue", "agua", "fogo",
    "vento", "anjo", "anjos", "gloria", "graca", "fe", "verdade", "morte",
    "saudade", "ilusao", "esperanca", "lembranca", "trilhar", "vamos",
    "santo", "santa", "santos", "santas", "divino", "divina", "divinos",
    "divinas", "eterno", "eterna", "eternos", "eternas", "eternamente",
    "mestre", "rainha", "rei", "trono", "coroa", "coroas", "flores",
    "flor", "campo", "campos", "montanha", "montanhas", "rio", "rios",
    "praia", "horizonte", "alvorada", "noite", "dia", "dias", "hora",
    "horas", "tempo", "vez", "vezes",
}


def _norm(t):
    import unicodedata
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t.rstrip(".!?,;:()")


def _words(txt):
    """Tokens of the line, skipping hyphen-break fragments: a token
    directly after a standalone "-" is the tail of a wrapped word
    ("reconhece - er"), not a word of its own, and must not count as
    marker evidence (its "er" is not the German pronoun)."""
    toks = re.split(r"\s+", txt)
    return [tok for i, tok in enumerate(toks)
            if not (i > 0 and toks[i - 1] == "-")]


def pt_word_hits(txt):
    """PT marker words found in the line (compared without diacritics)."""
    return [tok for tok in _words(txt) if _norm(tok) in PT_WORDS]


def is_pt(txt):
    """Classify a lyric line: Portuguese if it carries PT diacritics or
    a PT marker word (compared without diacritics); otherwise German."""
    if PT_CHARS.search(txt):
        return True
    return bool(pt_word_hits(txt))


DE_CHARS = re.compile(r"[\u00e4\u00f6\u00fc\u00df\u00c4\u00d6\u00dc\u1e9e]")
# German marker words (normalized: lowercase, no diacritics).  None of
# these are Portuguese words, so they cannot false-positive on PT lines.
DE_WORDS = {
    # function words ("das" is NOT here: it is the PT contraction do+as;
    # "ist" is safe — PT uses "e/está")
    "der", "die", "den", "dem", "des", "und", "zu", "zur", "zum",
    "im", "in", "von", "fur", "mit", "nicht", "ein", "eine", "einen",
    "einer", "einem", "eines", "auch", "noch", "mehr", "sehr", "wenn",
    "dass", "denn", "wo", "wann", "hier", "dort", "alle", "alles",
    "immer", "allein", "zusammen", "schon", "ist",
    # pronouns ("das" and "uns" are NOT here: both exist as PT words)
    "ich", "du", "er", "sie", "es", "wir", "ihr", "euch", "dir", "sich",
    "mich", "mir", "dich", "mein", "meine", "meinen", "meiner", "meinem",
    "dein", "deine", "deinen", "deiner", "unser", "unsere", "unseren",
    "euer", "eure", "euren", "eurer", "ihrer", "sein", "seine", "seinen",
    "seiner", "seinem", "dieser", "diese", "dieses", "diesem", "diesen",
    "jener", "jene", "jenes", "man",
    # verbs
    "haben", "hat", "habe", "sind", "ist", "war", "waren", "wird",
    "werde",
    "werden", "wurde", "kann", "konnen", "soll", "sollte", "muss",
    "mussen", "will", "willst", "wollen", "darf", "durfen", "mag",
    "geben", "gebt", "gibt", "sagen", "sagt", "kommen", "komme", "kommt",
    "kommet", "gehen", "gehet", "stehen", "steht", "stehet", "ruhet",
    "ruhen", "leben", "lebe", "lebt", "lieben", "liebt", "liebe", "fleh",
    "flehe", "flehet", "flehen", "bitten", "bitte", "bittet", "loben",
    "lobe", "lobet", "preisen", "preise", "preiset", "beten", "bete",
    "betet", "singen", "singe", "singt", "wachen", "wache", "wachet",
    "segne", "segnet", "schenke", "schenkt", "vergebt", "vergebung",
    "verzeih", "verzeiht", "lasst", "lasse", "macht", "mache", "brenne",
    "brennt", "weinen", "weine", "hoffen", "hoffe", "danken", "danke",
    "dankt", "furcht", "furchtlos", "fuerchten", "traute", "trau",
    # religious / hymn vocabulary
    "gott", "gottes", "gottlich", "gottliche", "herr", "herrgott",
    "himmel", "himmlisch", "himmlische", "himmlischen", "erde", "mond",
    "mondes", "sonne", "stern", "sterne", "licht", "lichtes", "meer",
    "meere", "wind", "land", "landes", "herz", "herzen", "mutter",
    "vater", "kind", "kinder", "kindes", "ewig", "ewige", "ewigen",
    "ewigkeit", "selig", "selige", "seliger", "heilig", "heilige",
    "heiligen", "heil", "trost", "kraft", "frieden", "fried", "dank",
    "nacht", "tag", "tage", "zeit", "stunde", "gnade", "freude", "froh",
    "frohe", "hymne", "hymnen", "welt", "klein", "kleiner", "kleine",
    "grosse", "grosser", "weiss", "gold", "silber", "feuer", "blume",
    "blumen", "baum", "baume", "berg", "berge", "feld", "felder", "weg",
    "wege", "tochter", "sohn", "sohne", "bruder", "brudern", "schwester",
    "schwestern", "geschwister", "familie", "haus", "engel", "engelein",
    "geist", "geiste", "kreuz", "kruzifix", "rose", "rosenkranz",
    "advent", "ostern", "weihnachten", "fasten", "pfingsten",
    "karfreitag", "hoffnung", "glube", "wunder", "zeichen", "brot",
    "wein", "taufe", "heiland", "retter", "fursprecher", "fursprache",
    "patron", "patrone", "segen", "seligkeit", "ruhe", "schone",
    "schonen", "hold", "holde", "zart", "zartesten", "edel", "edle",
    "hehre", "ehren", "ehrlich", "treu", "treue", "treuen", "stetig",
    "still", "stille", "sanft", "sanfte", "milde", "gute", "guten",
    "dunkel", "dunstern", "schatten", "flamme", "flammen", "kerze",
    "kranz", "pfahlen", "zigeuner", "konig", "konigin", "entzuickt",
    "verziertes", "bild", "passierend", "entzuckt",
    # translation-specific vocabulary (not PT words, appear only in the
    # DE block: hymn 4/39/95 first lines)
    "famos", "freies", "erhebe", "zentrum",
}


def de_evidence(txt):
    """The German markers found in a line (umlauts/ß and DE words)."""
    out = []
    if DE_CHARS.search(txt):
        out.append("umlaut")
    for tok in _words(txt):
        if _norm(tok) in DE_WORDS:
            out.append(_norm(tok))
    return out


def is_de(txt):
    """Classify a lyric line as German: umlauts/ß, or a German marker
    word (compared without diacritics)."""
    return bool(de_evidence(txt))


def de_strong(txt):
    """Strong German evidence: umlauts/ß, or a marker that can never be
    a Portuguese word.  ("der" is the one DE_WORDS entry that is also
    a PT verb form of "dar" — "Me der licença eu voltar" — and counts
    as weak evidence only.)"""
    return any(w != "der" for w in de_evidence(txt))


# ------------------------------------------------------------------ rows
def page_rows(doc, pno):
    """All text rows of a page, merged per visual line, in stream order
    (left column top->bottom, then right column).  Row = dict with y,
    col, x, text, size."""
    d = doc[pno].get_text("dict")
    cols = {"L": [], "R": []}
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            y = (l["bbox"][1] + l["bbox"][3]) / 2
            if y >= FOOTER_Y:
                continue
            x0 = min(s["bbox"][0] for s in spans)
            txt = "".join(s["text"] for s in l["spans"]).strip()
            size = max(s["size"] for s in spans)
            cols["L" if x0 < COL_SPLIT else "R"].append((y, x0, txt, size))
    rows = []
    for col, rws in cols.items():
        rws.sort()
        for y, x0, txt, size in rws:
            if rows and rows[-1]["col"] == col and abs(rows[-1]["y"] - y) < 4:
                r = rows[-1]
                r["text"] = (r["text"] + " " + txt).strip()
                r["size"] = max(r["size"], size)
            else:
                rows.append({"y": y, "col": col, "x": x0, "text": txt,
                             "size": size})
    return rows


def at_edge(row):
    edge = EDGE_L if row["col"] == "L" else EDGE_R
    return row["x"] <= edge + EDGE_TOL


def is_meta_size(size):
    """A meta-zone line is smaller than lyric size (11-13 pt), or a
    16 pt subtitle (MARCHINHA).  Lyric sizes are exactly 15.0 (13.6 in
    the diversoes)."""
    return size < 14.5 or 15.5 <= size < 17.5

# ------------------------------------------------------------- headers
def split_annotation(inner):
    """Split a "(...)" header annotation into (pt, de) parts.
    'de pé/Im Stehen' -> ('de pé', 'Im Stehen');
    '2x' / '3x' -> kept whole on both sides;
    '3x port., 1x dt.' -> PT-only performance direction, dropped for
    the singers titles (None, whole)."""
    inner = inner.strip()
    if re.fullmatch(r"\d+x", inner):
        return inner, inner
    if "port." in inner:
        return None, inner
    m = re.match(r"^([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ' -]*?)/([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ' .,]*)$",
                 inner)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return inner, inner


def parse_header(txt):
    """Header row -> (number, ref, base_title, annotation_raw)."""
    num = ref = None
    rest = txt.strip()
    m = REF_HDR.match(txt)
    if m:
        ref = int(m.group(1))
        rest = m.group(2).strip()
    else:
        m = NUM_HDR.match(txt)
        if m:
            num = int(m.group(1))
            rest = m.group(2).strip()
    ann = None
    m = re.search(r"\(([^()]*)\)\s*$", rest)
    if m and not FORM_RE.search(m.group(1)):
        ann = m.group(1)
        rest = rest[:m.start()].strip()
    return num, ref, rest, ann


def _strip_quotes(t):
    return (t or "").strip().strip("\u201c\u201d\u201e\"'")


def make_hymn(num, ref, base, ann):
    base = _strip_quotes(base)
    h = {"number": num, "ref": ref, "title_pt": base or None,
         "title_de": None,
         "form": None, "form_raw": None, "author": None,
         "key": None, "capo": None,
         "label": None, "label_de": None, "note_pt": None,
         "note_de": None,
         "section": None,
         "phase": None,                 # "pt" | "de": the single
                                        # PT->DE switch point, per hymn
         "subtitle_pt": [], "subtitle_de": [],
         "pt_raw": [], "de_raw": [],    # lyric rows
         "meta": []}
    ann_pt = ann_de = None
    if ann:
        ann_pt, ann_de = split_annotation(ann)
    if num:
        h["label"] = f"{num} {base}"
        h["label_singers"] = (f"{num} {base}" +
                              (f" ({ann_pt})" if ann_pt else "")).strip()
    elif ref:
        h["label"] = (f"{base} (Hino {ref})" if base
                      else f"(Hino {ref})")
        h["label_singers"] = h["label"]
    else:
        h["label"] = base or ""
        h["label_singers"] = ((base + (f" ({ann})" if ann else "")).strip()
                              or "")
    # DE titles do not exist in the source; the renderer falls back to
    # the PT title on the DE page (flagged in the findings report).
    return h

# ---------------------------------------------------------------- extract
def extract(doc):
    """Walk pages 3..N in stream order and build (hymns, sections, qa)."""
    qa = []
    hymns = []
    sections = []
    cur = None
    section = "intro"
    in_meta = False
    title_open = False          # a wrapped title line may still follow
    last_any = {"L": None, "R": None}  # last row (any kind) per column:
                                       # (page, y)
    prev_lyr = {"pt": None, "de": None}  # last lyric (page, col, y)
    stanza_flag = {"L": False, "R": False}
    pend = {"L": [], "R": []}       # unbound chord rows per column
    breaks = {"pt": set(), "de": set()}
    wraps = {"pt": set(), "de": set()}

    def reset_state():
        nonlocal cur, in_meta, title_open
        if cur is not None:
            for lang in ("pt", "de"):
                cur.setdefault(lang + "_breaks", set(breaks[lang]))
                cur.setdefault(lang + "_wraps", set(wraps[lang]))
        cur, in_meta, title_open = None, False, False
        for k in last_any:
            last_any[k] = None
        for k in stanza_flag:
            stanza_flag[k] = False
        for k in prev_lyr:
            prev_lyr[k] = None
        breaks["pt"].clear()
        breaks["de"].clear()
        wraps["pt"].clear()
        wraps["de"].clear()
        for c in pend:
            pend[c] = []

    def start_hymn(t, pno, size):
        nonlocal section, in_meta, title_open, cur
        reset_state()          # close the previous hymn, clear shared state
        num, ref, base, ann = parse_header(t)
        h = make_hymn(num, ref, base, ann)
        if num is not None and section == "intro":
            section = "main"
        h["section"] = section
        hymns.append(h)
        cur = h
        in_meta = True
        title_open = bool(base and any(c.isupper() for c in base)
                          and base == base.upper())
        h["title_size"] = size
        return h

    def add_meta(t, row, pno):
        if NOTE_HDR.match(t):
            cur["ref"] = int(NOTE_HDR.match(t).group(1))
            cur.setdefault("meta", []).append((t, None, "note_hdr"))
            if cur["number"] is None and cur.get("title_pt"):
                # the ref line arrives below the title (intro samples,
                # OFERECIMENTO): fold "(Hino N)" into the labels
                ann2 = parse_header(t)[3] if REF_HDR.match(t) else None
                ap, _ad = split_annotation(ann2) if ann2 else (None, None)
                base_lbl = cur["label"] or cur["title_pt"]
                prev_s = cur.get("label_singers") or ""
                extra = (prev_s[len(base_lbl):]
                         if prev_s.startswith(base_lbl) else "")
                cur["label"] = base_lbl + f" (Hino {cur['ref']})"
                cur["label_singers"] = (
                    base_lbl + f" (Hino {cur['ref']})" + extra
                    + (f" ({ap})" if ap else "")).strip()
            return
        if row["size"] < 12.2:
            # prose note (11-12 pt): a "(" starts a new note (classify
            # it); a line without "(" is the wrapped tail of the
            # previous note.  (Diversões lyrics are 12.48 pt — clear of
            # this threshold.)
            lang = None
            if not t.startswith("("):
                for prev in reversed(cur.get("meta", [])):
                    if prev[2] == "note":
                        lang = prev[1]
                        break
            if lang is None:
                lang = "de" if (is_de(t) and not is_pt(t)) else "pt"
            key = "note_pt" if lang == "pt" else "note_de"
            cur[key] = (cur[key] + " " + t).strip() if cur[key] else t
            cur.setdefault("meta", []).append((t, lang, "note"))
            return
        if row["size"] >= 15.5 and (
                not FORM_RE.search(t)
                or t.startswith(("\u201c", '"'))):
            # a 16 pt subtitle line (MARCHINHA): all-caps -> PT, a
            # German marker -> DE  (form lines stay form, even at 16
            # pt; a quoted line is a DE rendering, “Kleiner Marsch”)
            t2 = re.sub(r"\s*\(\d+x\)$", "", t).strip()
            quoted = t.startswith(("\u201c", '"'))
            is_sub_pt = (not quoted
                         and (t2 == t2.upper() or not is_de(t)))
            key = "subtitle_pt" if is_sub_pt else "subtitle_de"
            cur.setdefault(key, []).append(t)
            cur.setdefault("meta", []).append(
                (t, "pt" if is_sub_pt else "de", "subtitle"))
            return
        cur.setdefault("meta", []).append((t, None, "meta"))
        if re.fullmatch(r"de p[ée]/Im Stehen", t, re.I):
            # a standalone performance annotation (OFERECIMENTO): fold
            # the PT part into the singers label like a header ann
            cur["ann_extra"] = t
            return
        if FORM_RE.search(t) and not cur.get("form_raw"):
            cur["form_raw"] = t
        elif cur.get("form_raw"):
            cur["form_raw"] += " " + t

    for pno in range(2, len(doc)):
        rows = page_rows(doc, pno)
        big = [r for r in rows if r["size"] >= 20]
        if big:                      # a section title page (p141, p159)
            reset_state()
            lines = [r["text"] for r in big]
            txt = " ".join(lines).upper()
            if "DIVERS" in txt:
                section = "diversoes"
            elif "HINOS NOVOS" in txt or "CRUZEIRINHO" in txt:
                section = "hinos_novos"
            else:
                section = "section"
                qa.append(f"p{pno + 1}: unknown section title page: "
                          f"{lines[0]}")
            sections.append({"id": section, "lines": lines})
            qa.append(f"p{pno + 1}: section title page: {lines[0]}")
            continue
        for idx, row in enumerate(rows):
            t, size = row["text"], row["size"]
            col = row["col"]
            p = PITCH_DIV if size < 14.5 else PITCH
            # a row glued with the terminator glyph (hymn 41 prints
            # "Geschwistern  VIVAS!  ☼♫☼" on one physical line): split it
            if TERMINATOR in t:
                t2 = t.replace(TERMINATOR, " ").strip()
                t2 = re.sub(r"VIVAS!?\s*$", "", t2, flags=re.I).strip()
                if t2:
                    row["text"] = t2
                    t = t2
                else:
                    reset_state()
                    continue
            if t == TERMINATOR:
                reset_state()
                continue
            # -- a numbered or referenced header line
            if at_edge(row) and (NUM_HDR.match(t) or REF_HDR.match(t)) \
                    and size >= 13.5:
                is_ref = REF_HDR.match(t) is not None
                if (cur is not None and is_ref and in_meta
                        and not cur["pt_raw"] and not cur["de_raw"]):
                    # the intro samples put the "(Hino N) - ..." line
                    # BELOW the title: merge it into the open hymn
                    add_meta(t, row, pno)
                    _, _, _, ann2 = parse_header(t)
                    if ann2:
                        ap, _ad = split_annotation(ann2)
                        base = cur["title_pt"] or ""
                        cur["label"] = f"{base} (Hino {cur['ref']})"
                        cur["label_singers"] = (
                            f"{base} (Hino {cur['ref']})"
                            + (f" ({ap})" if ap else "")).strip()
                    continue
                if cur is not None:
                    qa.append(f"p{pno + 1}: header while hymn open "
                              f"({cur['number']}): {t[:40]!r}")
                start_hymn(t, pno, size)
                continue
            # -- a wrapped all-caps title continuation ("ME GUIA (2x)";
            # a repetition marker may carry a lowercase x).  A trailing
            # parenthetical annotation is allowed in normal case
            # ("FIRMADO (de pé/Im Stehen)", hymn 45) and is folded into
            # the label annotation instead of the title.
            # a trailing parenthetical is an annotation ("ME GUIA (2x)",
            # "FIRMADO (de pé/Im Stehen)"), not part of the title
            t3, ann_tail = t, None
            m3 = re.match(r"^(.*?)\s*\(([^()]*)\)$", t)
            if m3 and m3.group(1):
                t3, ann_tail = m3.group(1).strip(), m3.group(2)
            # the continuation must carry the header's size (a smaller
            # all-caps line is a 16 pt subtitle, e.g. MARCHINHA's
            # "HINO INSTRUMENTAL (3x)")
            if cur is not None and title_open and at_edge(row) \
                    and size >= cur.get("title_size", size) - 1 \
                    and size >= 14 and not NUM_HDR.match(t) \
                    and not REF_HDR.match(t) \
                    and not FORM_RE.search(t) \
                    and not t.startswith("(") \
                    and not is_chord_row(t) \
                    and t3 and t3 == t3.upper() \
                    and any(c.isupper() for c in t3):
                cur["title_pt"] = (cur["title_pt"] + " " + t3).strip()
                if cur["number"] is not None:
                    cur["label"] = f"{cur['number']} {cur['title_pt']}"
                    cur["label_singers"] = cur["label"]
                elif cur.get("ref"):
                    base = cur["title_pt"]
                    cur["label"] = (f"{base} (Hino {cur['ref']})"
                                    if base else f"(Hino {cur['ref']})")
                    cur["label_singers"] = cur["label"]
                if ann_tail:
                    # header-embedded annotation: the PT part rides the
                    # singers label only (like main-header anns)
                    cur["ann_extra"] = ann_tail
                title_open = False
                continue
            title_open = False
            # -- a bare title (unnumbered entry, hymn closed)
            if cur is None and at_edge(row) and size >= 14.5 \
                    and not is_chord_row(t):
                start_hymn(t, pno, size)
                continue
            # -- a standalone repetition direction in the meta zone
            # ("(2x)", diversoes 3): a title annotation, not a lyric
            if cur is not None and in_meta and re.fullmatch(r"\(\d+x\)", t):
                cur["ann_standalone"] = t
                cur.setdefault("meta", []).append((t, None, "ann"))
                continue
            # -- a meta-zone line (before the first lyric of the hymn);
            # small form lines may be indented (diversões "Valsa")
            if cur is not None and in_meta and not is_chord_row(t) \
                    and (size < 12.2
                         or (at_edge(row) and is_meta_size(size))):
                add_meta(t, row, pno)
                continue
            # -- a small prose line once the lyrics have started: a
            # performance note (hymn 17's PAI-NOSSO / AVE-MARIA block)
            if cur is not None and not in_meta and at_edge(row) \
                    and size < 12.2 and not is_chord_row(t):
                add_meta(t, row, pno)
                continue
            # -- a chord row
            if is_chord_row(t):
                if cur is not None and in_meta:
                    in_meta = False
                chord = True
                if at_edge(row) and len(t.split()) == 1:
                    # a single token at the column edge: a chord only if
                    # the next same-column row is a lyric line
                    nxt = next((r for r in rows[idx + 1:]
                                if r["col"] == col), None)
                    chord = (nxt is not None and not is_chord_row(nxt["text"])
                             and not NUM_HDR.match(nxt["text"])
                             and not REF_HDR.match(nxt["text"])
                             and nxt["text"] != TERMINATOR
                             and nxt["size"] >= 12.0)
                if chord:
                    pend[col].append(row)
                    row["page"] = pno + 1
                    pa = last_any[col]
                    if pa is not None and pa[0] == pno \
                            and row["y"] - pa[1] > STANZA_GAP * p:
                        stanza_flag[col] = True
                    last_any[col] = (pno, row["y"], None)
                    continue
            # -- a lyric line
            if cur is None:
                qa.append(f"p{pno + 1}: orphan lyric (no open hymn): "
                          f"{t[:40]!r}")
                last_any[col] = (pno, row["y"], None)
                continue
            if in_meta:
                in_meta = False
            # language phase: within one hymn the PT block comes first in
            # stream order, then the single PT->DE switch.  Markers are
            # only the tie-break (a PT line without diacritics/marker
            # words stays PT; the switch is taken on a clearly German
            # line).
            if cur["phase"] is None:
                if is_pt(t):
                    cur["phase"] = "pt"
                elif is_de(t):
                    cur["phase"] = "de"
                else:
                    cur["phase"] = "pt"
                    qa.append(f"p{pno + 1}: first lyric ambiguous "
                              f"(defaulted to PT): {t[:40]!r}")
            elif cur["phase"] == "pt":
                # switch on a German line.  PT marker words block the
                # switch unless the German evidence is strong (a PT word
                # inside a German line: "Cantar ist mir erschienen");
                # PT diacritics block it unless the evidence is strong
                # too (a PT name inside a German line: "Begê werde ich
                # rufen" must switch).  "der" is the one DE word that is
                # also PT ("Me der licença eu voltar" — "der" = dar, ç in
                # licença — must stay PT): it counts as weak evidence.
                if is_de(t) \
                        and (not pt_word_hits(t) or de_strong(t)) \
                        and (not PT_CHARS.search(t) or de_strong(t)):
                    cur["phase"] = "de"
                elif not is_pt(t) and not is_de(t):
                    # a line with no language evidence at a block
                    # boundary (top of a column, or a stanza-sized gap
                    # from the previous PT lyric), followed by a German
                    # line: the DE block's first line is often the
                    # German title line, which carries no marker word
                    # ("Schaute auf das Firmament", "Wasserblume",
                    # "Beharrlichkeit, Beharrlichkeit").
                    # a line that repeats an earlier PT line is a PT
                    # refrain (hymn 6 closes on "Equiôr Equiôr Equiôr",
                    # the opening line) — it stays PT even though the
                    # DE block starts on the very next line
                    prev_pt = {_norm(r["text"]) for r in cur["pt_raw"]}
                    at_bound = (pl is None or pl[1] != col
                                 or (pl[0] == pno
                                     and row["y"] - pl[2] > 2.5 * p)) \
                        and _norm(t) not in prev_pt
                    if at_bound:
                        nxt = next((r for r in rows[idx + 1:]
                                    if r["col"] == col
                                    and not is_chord_row(r["text"])
                                    and not NUM_HDR.match(r["text"])
                                    and not REF_HDR.match(r["text"])
                                    and r["text"] != TERMINATOR), None)
                        if nxt is not None and is_de(nxt["text"]):
                            cur["phase"] = "de"
                            qa.append(f"p{pno + 1}: DE block start by "
                                      f"lookahead (next line German): "
                                      f"{t[:40]!r}")
            else:
                # a PT diacritic inside a clearly German line is usually
                # a PT interjection kept verbatim (Begê, Paxá) — only
                # warn when the line has no German evidence at all
                if PT_CHARS.search(t) and not de_evidence(t):
                    qa.append(f"p{pno + 1}: PT diacritics after the "
                              f"PT->DE switch (check!): {t[:40]!r}")
            lang = cur["phase"]
            pos = len(cur[lang + "_raw"])
            bound = [c for c in pend[col]
                     if 0 < row["y"] - c["y"] <= CHORD_BIND * p]
            bound.sort(key=lambda r: (r["y"], r["x"]))
            pend[col] = [c for c in pend[col] if c not in bound]
            row["chords"] = [c["text"] for c in bound]
            # a stanza break is the big gap before the first physical line
            # of the new stanza (flagged on the chord row); a wrap is the
            # previous same-language line living in the other column
            if stanza_flag[col] and pos > 0:
                breaks[lang].add(pos)
            stanza_flag[col] = False
            # a line with no chord row above it and a big gap from the
            # previous same-language line: a chordless stanza break
            # (hymn 17's a cappella prayer) or a VIVAS! closer.
            # On a hymn that prints chords, a 2-pitch gap is just a
            # missing chord slot ("A Luz", hymn 30) — a real gap there
            # spans three rows.
            if not bound:
                pa = last_any[col]
                if pa is not None and pa[0] == pno and pa[2] == lang:
                    chorded = any(x.get("chords")
                                  for x in cur["pt_raw"] + cur["de_raw"])
                    need = 2.5 * p if chorded else STANZA_GAP * p
                    if row["y"] - pa[1] > need:
                        breaks[lang].add(pos)
            pl = prev_lyr[lang]
            if pl is not None and pl[0] == pno and pl[1] != col:
                wraps[lang].add(pos)
            prev_lyr[lang] = (pno, col, row["y"])
            row["page"] = pno + 1
            row["hymn"] = cur
            cur[lang + "_raw"].append(row)
            last_any[col] = (pno, row["y"], lang)
        # end of page: report unbound chords
        for c in pend:
            for r in pend[c]:
                qa.append(f"p{pno + 1}: unbound chord row {r['text']!r} "
                          f"(col {c})")
            pend[c] = []
    if cur is not None:
        qa.append(f"last hymn never closed: "
                  f"{cur['number']} {cur.get('title_pt')!r}")
    return hymns, sections, qa

# ----------------------------------------------------------------- bars
def page_bars(doc, pno):
    """Hand-drawn vertical repeat-bar lines of one page (the terminator
    glyphs' verticals sit at x > 350 and are excluded by the bands)."""
    out = []
    for dr in doc[pno].get_drawings():
        for it in dr["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.x - b.x) < 1 and abs(a.y - b.y) >= 8:
                x = a.x
                col = "L" if x < COL_SPLIT else "R"
                if (col == "L" and 35 <= x <= 105) or \
                        (col == "R" and 300 <= x <= 350):
                    out.append({"x": round(x, 1),
                                "y0": min(a.y, b.y), "y1": max(a.y, b.y),
                                "col": col})
    return out


# --------------------------------------------------------------- pairing
# Curated DE line fixes, keyed (section, number).  Each entry was
# verified against the page dump before being listed here; the pairer
# reports (QA) when an expected line is not found.
#
# DE_WRAP_MERGE: a German line that was too long for the column and was
# printed as two physical lines, the second in its own chord slot — it
# is one logical line and must join the first (hymn 11 p15
# "In dieser Welt geben mir nur / Undankbarkeit zurück").
DE_WRAP_MERGE = {
    ("main", 11): ["Undankbarkeit zurück"],
    ("main", 15): ["Geschwistern"],
    ("main", 16): ["Jungfrau"],
    ("main", 22): ["Geschwistern", "Geschwistern"],
    ("main", 33): ["Na Endlich!"],
    ("main", 41): ["Geschwistern", "Geschwistern", "Geschwistern"],
    ("main", 46): ["Um mir zu zeigen"],
    ("main", 51): ["Im ganzen Herzen", "Göttliche Mutter", "Schöpfer König"],
    ("main", 52): ["Blumen"],
    ("main", 65): ["Wald"],
    ("main", 66): ["Robe"],
    ("main", 67): ["Materie"],
    ("main", 68): ["Erde"],
    ("main", 82): ["Mutter"],
    ("main", 84): ["Der schalt"],
    ("main", 85): ["Geschwister singen"],
    ("main", 87): ["Meine Geschwister"],
    ("main", 91): ["Mutter"],
    ("main", 97): ["Stelle sich vor"],
    ("main", 110): ["Gottes"],
    ("hinos_novos", 118): ["Schwestern sein"],
    ("hinos_novos", 121): ["Schwestern"],
    ("diversoes", 1): ["Pfählen"],
}
# NO_MERGE: a line the no-chord-above rule fuses into the previous line
# but which is a full line of its own (the translator printed it in the
# empty chord slot): hymn 73 p88 "Wenn sie zu mir sprechen", hymn 82
# p102 "Wenn Gott und die" (whose wrap tail "Mutter" still merges).
DE_NO_MERGE = {
    ("main", 73): {"Wenn sie zu mir sprechen"},
    ("main", 82): {"Wenn Gott und die Jungfrau"},
}
# DE_OFFSET: the DE section starts translating at PT group N — PT
# groups before it have no DE partner (as printed): hymn 3 (the DE
# section translates only the two middle lines; the refrain before
# and its reprint after are not translated).  Where the DE section
# also ends before the PT section, the extra trailing PT groups
# simply stay empty.
DE_OFFSET = {("main", 3): 2}
# DE_REPRINT_MOVE: the DE column starts by reprinting the refrain
# (PT text) before the translated lines — those reprints are DE-side
# lines and are moved from the tail of pt_raw to the head of de_raw
# (hymn 6: "Equiôr Equiôr Equiôr" opens the R column above the
# translations, p9).  Value = number of rows to move.
DE_REPRINT_MOVE = {("main", 6): 1}
# DE_GAP_AFTER: the DE condenses two PT lines into one — a gap (empty
# DE cell) is inserted after the given DE line so the rest re-aligns:
# hymn 76 tail ("E para os outros / Que não estou vendo" -> "Und für
# die anderen die ich nicht sehe").
DE_GAP_AFTER = {("main", 76): "Und für die anderen die ich nicht sehe"}
# The printed DE-only closing line (the PT section has no VIVAS!):
# verified against p33 (hymn 29) and p15 (hymn 11) — the source prints
# it.  It stays an unpaired trailing DE line.
DE_VIVAS_TAIL = re.compile(r"^VIVAS!?\.?$", re.I)


def _make_groups(rows, tag, lang, qa, no_merge=frozenset()):
    """Group raw lyric rows into printed lines.

    A continuation row joins the preceding group when it starts
    lowercase, or when it sits at the column edge with no chord row
    bound above it (the typesetter prints a long line's second physical
    row in the empty chord slot: "Herzens", "A Luz", "geschickt").
    Right-aligned closers (VIVAS!) are not at the edge and stay alone.
    Group = [first_raw_index, first_row, text, rows, chords_concat]
    """
    # the no-chord-above rule only means "continuation" where the hymn
    # prints chords at all (a chordless hymn like 17 has an empty chord
    # slot on every line — there every line is a new line)
    has_chords = any(r.get("chords") for r in rows)
    groups = []
    prev_lang_row = None
    for i, r in enumerate(rows):
        t = r["text"]
        cont = False
        if i > 0 and t not in no_merge:
            if t and t[0].islower():
                cont = True
            elif (has_chords and not r.get("chords") and at_edge(r)
                  and not re.match(r"^VIVAS!?$", t, re.I)
                  # ...and the gap from the previous same-language line is
                  # at most one missing chord slot (a real stanza gap is
                  # three rows on a chorded page)
                  and not (prev_lang_row is not None
                           and prev_lang_row["page"] == r["page"]
                           and r["y"] - prev_lang_row["y"] > 2.5 * PITCH)):
                cont = True
                qa.append(f"hymn {tag}: {lang} continuation merged: "
                          f"{t[:40]!r}")
        if cont and groups:
            g = groups[-1]
            groups[-1] = [g[0], g[1], g[2] + " " + t, g[3] + [r],
                          g[4] + r.get("chords", [])]
        else:
            groups.append([i, r, t, [r], list(r.get("chords", []))])
        prev_lang_row = r
    return groups


def pair_hymn(h, bars_by_page, qa):
    """Build the final line lists, pair PT/DE, map bars.  Fills h."""
    tag = f"{h['number'] or h.get('ref') or h.get('title_pt')}"
    pt_rows = h.get("pt_raw", [])
    de_rows = h.get("de_raw", [])
    pt_brk, pt_wrap = h.get("pt_breaks", set()), h.get("pt_wraps", set())
    de_brk, de_wrap = h.get("de_breaks", set()), h.get("de_wraps", set())

    key = (h["section"], h["number"])
    shift = DE_REPRINT_MOVE.get(key, 0)
    if shift:
        moved = pt_rows[-shift:]
        if any(r["col"] != "R" for r in moved):
            qa.append(f"hymn {tag}: curated reprint move not in the "
                      f"R column (check!)")
        pt_rows = pt_rows[:-shift]
        de_rows = moved + de_rows
        de_brk = {i + shift for i in de_brk}
        de_wrap = {i + shift for i in de_wrap}
        qa.append(f"hymn {tag}: {shift} refrain reprint line(s) moved "
                  f"to the DE side (as printed)")
    pt_groups = _make_groups(pt_rows, tag, "pt", qa)
    de_groups = _make_groups(de_rows, tag, "de", qa,
                             DE_NO_MERGE.get(key, frozenset()))

    # apply the curated DE wrap-tail merges (each list entry is one
    # occurrence; an already-merged line is accepted silently)
    for cont_text in DE_WRAP_MERGE.get(key, []):
        gi = next((j for j in range(1, len(de_groups))
                   if de_groups[j][2] == cont_text), None)
        if gi is not None:
            prev, g = de_groups[gi - 1], de_groups[gi]
            de_groups[gi - 1] = [prev[0], prev[1], prev[2] + " " + g[2],
                                 prev[3] + g[3], prev[4] + g[4]]
            del de_groups[gi]
            qa.append(f"hymn {tag}: DE wrap line merged: {g[2][:40]!r}")
        elif not any(gr[2].endswith(" " + cont_text) for gr in de_groups):
            qa.append(f"hymn {tag}: curated DE merge not found: "
                      f"{cont_text!r}")

    # group-level break/wrap sets (a break is "before" a group only at
    # its first raw row)
    pt_brk_g = {i for i, g in enumerate(pt_groups) if g[0] in pt_brk}
    de_brk_g = {i for i, g in enumerate(de_groups) if g[0] in de_brk}
    pt_wrap_g = {i for i, g in enumerate(pt_groups) if g[0] in pt_wrap}
    de_wrap_g = {i for i, g in enumerate(de_groups) if g[0] in de_wrap}

    # In this book the DE section is the PT lines translated 1:1 in
    # order; the typesetter wraps long DE lines (curated above) and
    # breaks the DE stanzas at other places than the PT stanzas.  So
    # the DE content sequence is zipped against the PT content
    # sequence and the booklet's stanza grid is the PT's.  A positional
    # pairing is kept only as a fallback.
    offset = DE_OFFSET.get(key, 0)
    de_seq = list(de_groups)
    gap_text = DE_GAP_AFTER.get(key)
    if gap_text is not None:
        gi = next((j for j, g in enumerate(de_seq) if g[2] == gap_text),
                  None)
        if gi is None:
            qa.append(f"hymn {tag}: curated DE gap line not found: "
                      f"{gap_text!r}")
        else:
            de_seq.insert(gi + 1, None)
            qa.append(f"hymn {tag}: DE gap after {gap_text[:40]!r} "
                      f"(PT lines condensed)")
    if offset:
        qa.append(f"hymn {tag}: DE starts at PT line {offset} (as "
                  f"printed)")
    n_pt, n_de = len(pt_groups), len(de_seq)
    need = n_pt - offset            # DE slots (one per PT line, from
                                    # the offset on)
    # zippable: DE fills the slots exactly (the common case, gaps
    # included), or has exactly one unpaired printed DE-only closer
    # (VIVAS!), or — curated offset only — is a prefix window of the
    # slots (hymn 3: the DE section ends before the PT refrain is
    # reprinted; hymn 6: it starts after two PT refrain lines)
    zipped = (
        n_de == need
        or (n_de == need + 1 and bool(de_seq)
            and DE_VIVAS_TAIL.match(de_seq[-1][2]))
        or (bool(offset) and n_de <= need)
    )

    if zipped:
        pairs = []
        for i, pg in enumerate(pt_groups):
            di = i - offset
            dg = de_seq[di] if 0 <= di < n_de else None
            pairs.append((pg, dg))
        for dg in de_seq[need:]:
            if dg is not None:
                pairs.append((None, dg))
                qa.append(f"hymn {tag}: unpaired DE line {dg[2][:50]!r}")
        if offset:
            k = (n_pt - n_de) if n_de < need else 0
            if k:
                qa.append(f"hymn {tag}: {k} PT line(s) without a DE "
                          f"partner (as printed)")
        # the booklet's stanza grid is the PT's: a break row is blank
        # on both sides, DE takes no break of its own
        pt_final_brk = set(pt_brk_g)
        de_final_brk = set(pt_final_brk)
        pt_lines, de_lines, pt_chords = [], [], []
        pt_pos, de_pos = {}, {}     # id(raw row) -> final line index
        for i, (pg, dg) in enumerate(pairs):
            if pg is not None and i in pt_final_brk:
                pt_lines.append("")
                pt_chords.append([])
                de_lines.append("")
            if pg is not None:
                pt_lines.append(pg[2])
                pt_chords.append(pg[4])
                for r in pg[3]:
                    pt_pos[id(r)] = len(pt_lines) - 1
            else:                      # a DE-only trailing line (VIVAS!)
                pt_lines.append("")
                pt_chords.append([])
            if dg is not None:
                de_lines.append(dg[2])
                for r in dg[3]:
                    de_pos[id(r)] = len(de_lines) - 1
            else:
                de_lines.append("")
    else:
        # fallback: positional pairing
        qa.append(f"hymn {tag}: DE is not a 1:1 translation sequence "
                  f"(pt {n_pt} vs de {n_de}) — positional pairing")
        n = max(n_pt, n_de)
        pairs = [(pt_groups[i] if i < n_pt else None,
                  de_groups[i] if i < n_de else None)
                 for i in range(n)]
        for g in de_groups[n_pt:]:
            qa.append(f"hymn {tag}: unpaired DE line {g[2][:50]!r}")
        for g in pt_groups[n_de:]:
            qa.append(f"hymn {tag}: unpaired PT line {g[2][:50]!r}")
        # resolve cross-column wrap ambiguities via the paired other side
        pt_final_brk = set(pt_brk_g)
        de_final_brk = set()
        for i, (pg, dg) in enumerate(pairs):
            if i in pt_wrap_g:
                if dg is not None and i in de_brk_g:
                    pt_final_brk.add(i)
                else:
                    qa.append(f"hymn {tag}: PT column wrap without a "
                              f"visible stanza break at PT line {i}")
            if pg is not None and i in pt_brk_g and dg is not None:
                de_final_brk.add(i)
            if dg is not None and i in de_brk_g:
                de_final_brk.add(i)
            if i in de_wrap_g:
                if pg is not None and i in pt_brk_g:
                    de_final_brk.add(i)
                else:
                    qa.append(f"hymn {tag}: DE column wrap without a "
                              f"visible stanza break at DE line {i}")
        pt_lines, de_lines, pt_chords = [], [], []
        pt_pos, de_pos = {}, {}
        for i, (pg, dg) in enumerate(pairs):
            if pg is not None:
                if i in pt_final_brk:
                    pt_lines.append("")
                    pt_chords.append([])
                pt_lines.append(pg[2])
                pt_chords.append(pg[4])
                for r in pg[3]:
                    pt_pos[id(r)] = len(pt_lines) - 1
            if dg is not None:
                if i in de_final_brk:
                    de_lines.append("")
                de_lines.append(dg[2])
                for r in dg[3]:
                    de_pos[id(r)] = len(de_lines) - 1

    # bars (continuation rows map to their group's final position)
    pages = sorted({r["page"] - 1 for r in pt_rows + de_rows})
    bars_pt, bars_de, bars_extra = [], [], []
    for pno in pages:
        for bar in bars_by_page.get(pno, []):
            cov_pt = [r for r in pt_rows
                      if r["page"] - 1 == pno and r["col"] == bar["col"]
                      and bar["y0"] - BAR_TOL <= r["y"] <= bar["y1"] + BAR_TOL]
            cov_de = [r for r in de_rows
                      if r["page"] - 1 == pno and r["col"] == bar["col"]
                      and bar["y0"] - BAR_TOL <= r["y"] <= bar["y1"] + BAR_TOL]
            target = None
            if cov_pt and not cov_de:
                idxs = [pt_pos[id(r)] for r in cov_pt if id(r) in pt_pos]
                target = ("pt", idxs)
            elif cov_de and not cov_pt:
                idxs = [de_pos[id(r)] for r in cov_de if id(r) in de_pos]
                target = ("de", idxs)
            elif cov_pt and cov_de:
                qa.append(f"hymn {tag}: bar covers PT and DE rows "
                          f"({bar['x']} {bar['y0']:.0f}-{bar['y1']:.0f})")
                idxs = [pt_pos[id(r)] for r in cov_pt if id(r) in pt_pos]
                target = ("pt", idxs)
            if not target or not target[1]:
                continue
            lang, idxs = target
            entry = {"x": bar["x"], "start": min(idxs), "end": max(idxs)}
            outer = (bar["col"] == "L" and bar["x"] < 56) or \
                    (bar["col"] == "R" and bar["x"] < 325)
            if lang == "pt":
                (bars_pt if outer else bars_extra).append(entry)
            else:
                (bars_de if outer else bars_extra).append(entry)
    h["pt_lines"], h["de_lines"], h["pt_chords"] = (
        pt_lines, de_lines, pt_chords)
    h["bars_pt"], h["bars_de"] = bars_pt, bars_de
    h["bars_extra"] = bars_extra
    return {
        "tag": tag,
        "pt": len(pt_lines) - pt_lines.count(""),
        "de": len(de_lines) - de_lines.count(""),
        "pt_breaks": len(pt_final_brk),
        "de_breaks": len(de_final_brk),
        "pairs": len(pairs),
        "bars_pt": len(bars_pt),
        "bars_de": len(bars_de),
    }

# -------------------------------------------------------------- master
# The source has NO per-hymn author: Mestre Raimundo Irineu Serra is the
# author of the whole hymnal, not a dedication to each hymn (user rule
# 2026-12-11 — the 10 pt line is a dedication only when the source
# prints "of." / "ofertado" / similar). He is therefore NOT rendered on
# the hymn pages.


def finalize_hymn(h):
    """Fold the 16 pt subtitle lines (MARCHINHA) and a standalone
    repetition direction ("(2x)") into the labels and the DE title;
    quote-stripped."""
    sub_pt = [_strip_quotes(t) for t in h.pop("subtitle_pt", [])]
    sub_de = [_strip_quotes(t) for t in h.pop("subtitle_de", [])]
    if sub_pt:
        lbl = " \u2013 ".join([h.get("title_pt") or ""] + sub_pt).strip()
        h["label"] = lbl
        h["label_singers"] = lbl
    if sub_de:
        h["title_de"] = sub_de[0]
        h["label_de"] = " \u2013 ".join(sub_de)
    h.setdefault("title_de", None)
    h.setdefault("label_de", None)
    ann = h.pop("ann_standalone", None)
    if ann:
        for k in ("label", "label_singers", "label_de"):
            if h.get(k):
                h[k] = f"{h[k]} {ann}"
    ann_extra = h.pop("ann_extra", None)
    if ann_extra:
        # a title-continuation annotation ("de pé/Im Stehen", hymn 45):
        # only the PT part joins the singers label, like header anns
        ann_pt, _ann_de = split_annotation(ann_extra)
        if ann_pt:
            h["label_singers"] = (
                f"{h.get('label_singers') or ''} ({ann_pt})").strip()


def build_master(hymns, sections):
    out_hymns = []
    for h in hymns:
        finalize_hymn(h)
        pt_lines = h["pt_lines"]
        de_lines = h["de_lines"]
        # always one unit: an instrument-only entry (MARCHINHA) renders
        # as a title-only spread
        singers_units = [{
            "de": de_lines,
            "pt": pt_lines,
            "bars": h["bars_pt"],
            "bars_de": h["bars_de"],
        }]
        musicians_units = [{
            "lines": [
                {"text": t,
                 "chord": " ".join(ch) if ch else None,
                 "chord_h": None}
                for t, ch in zip(pt_lines, h.get("pt_chords", []))
            ],
            "bars": h["bars_pt"],
        }]
        h_out = {
            "number": h["number"],
            "section": h["section"],
            "title_pt": h["title_pt"],
            "title_de": h.get("title_de"),   # the source has no DE titles
            "form": None,
            "author": None,
            "key": None,
            "capo": None,
            "label": h["label"],
            "label_singers": h["label_singers"],
            "label_de": h.get("label_de"),
            "note_pt": h.get("note_pt"),
            "note_de": h.get("note_de"),
            "singers": {
                "form_de": None,
                "form_de_raw": h.get("form_raw"),
                "form_pt": None,
                "form_pt_raw": h.get("form_raw"),
                # no per-hymn dedication — the hymnal author is book-level
                "author_de": None,
                "author_pt": None,
                "units": singers_units,
            },
            "musicians": {
                "form": None,
                "form_raw": h.get("form_raw"),
                "author": None,
                "units": musicians_units,
            },
        }
        out_hymns.append(h_out)
    return {
        "book": {
            "id": "santo-cruzeiro",
            "title": "Hinário Santo Cruzeiro",
            "pair": ["pt", "de"],
            "author_right": True,
            "front_title": "Hinário Santo Cruzeiro",
            "back_blanks": 1,
            "source": "pipeline/data/sources/"
                      "Hymnarium_Mestre Irineu_Cruzeiro_Deutsch_PT.pdf",
            "sections": sections,
        },
        "hymns": out_hymns,
    }


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    src, out = sys.argv[1], sys.argv[2]
    debug = "--debug" in sys.argv
    doc = fitz.open(src)
    hymns, sections, qa = extract(doc)
    bars_by_page = {pno: page_bars(doc, pno)
                    for pno in range(2, len(doc))}
    stats = []
    for h in hymns:
        stats.append(pair_hymn(h, bars_by_page, qa))
    print(f"hymns: {len(hymns)}   sections: {len(sections)}")
    print(f"{'#':>4} {'sec':9} {'pt':>3} {'de':>3} {'brk':>3} {'bar':>3}  "
          f"title / form")
    for st, h in zip(stats, hymns):
        print(f"{str(h['number'] or h.get('ref') or '-'):>4} "
              f"{h['section'][:9]:9} {st['pt']:>3} {st['de']:>3} "
              f"{st['pt_breaks']:>3} {st['bars_pt']:>3}  "
              f"{(h.get('title_pt') or '')[:28]:28} "
              f"{(h.get('form_raw') or '')[:20]}")
    print(f"\nQA ({len(qa)} notes):")
    for q in qa:
        print("  -", q)
    if not debug:
        master = build_master(hymns, sections)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(master, f, ensure_ascii=False, indent=1)
        print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
