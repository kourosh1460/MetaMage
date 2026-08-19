"""Metadata removal for documents and text files.

Packages (.docx, .odt, ...) are unzipped, the identifying parts replaced, and
rezipped with fixed timestamps -- the document body is never re-rendered, so
layout and content survive untouched apart from the optional text sanitising.
"""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

OOXML = {".docx", ".docm", ".dotx", ".dotm",
         ".xlsx", ".xlsm", ".xltx", ".xltm",
         ".pptx", ".pptm", ".potx", ".ppsx"}
ODF = {".odt", ".ods", ".odp", ".odg"}
PDF = {".pdf"}
MARKUP = {".html", ".htm", ".xhtml", ".svg"}
RTF = {".rtf"}
PLAIN = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".log", ".json",
         ".xml", ".yml", ".yaml", ".srt", ".vtt", ".tex", ".ini"}

SUPPORTED = OOXML | ODF | PDF | MARKUP | RTF | PLAIN
#: formats whose text can be sanitised (PDF content streams are left alone)
TEXTUAL = OOXML | ODF | MARKUP | RTF | PLAIN


def _add(kinds: list[str], k: str) -> None:
    if k not in kinds:
        kinds.append(k)


# ------------------------------------------------------------ text markers

# Invisible characters: zero-width joiners, bidi controls, variation selectors
# and Unicode tag characters -- the carriers used to hide markers inside
# otherwise ordinary-looking text.
_INVISIBLE = (
    "­͏؜ᅟᅠ឴឵ㅤ﻿ﾠ"
    "᠋᠌᠍᠎"
    "​‌‍‎‏"
    "‪‫‬‭‮"
    "⁠⁡⁢⁣⁤"
    "⁦⁧⁨⁩⁪⁫⁬⁭⁮⁯"
)
_INVISIBLE_RE = re.compile(
    "[" + _INVISIBLE + "︀-️"
    "\U000e0000-\U000e007f\U0001d173-\U0001d17a]")
_ODD_SPACE_RE = re.compile(
    "[   -   　]")

_TYPO = {
    "‐": "-", "‑": "-", "‒": "-", "–": "-",
    "—": "-", "―": "-",
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"',
    "′": "'", "″": '"', "…": "...",
}
_TYPO_RE = re.compile("[" + "".join(_TYPO) + "]")

_NCR_RE = re.compile(r"&#(?:[xX]([0-9a-fA-F]+)|(\d+));")


def _is_invisible_cp(cp: int) -> bool:
    return bool(_INVISIBLE_RE.fullmatch(chr(cp)))


def _is_odd_space_cp(cp: int) -> bool:
    return bool(_ODD_SPACE_RE.fullmatch(chr(cp)))


def clean_text(s: str, opts: dict) -> tuple[str, int]:
    """Strip hidden markers / normalise punctuation. Returns (text, count)."""
    n = 0
    if opts.get("watermark"):
        s, k = _INVISIBLE_RE.subn("", s)
        n += k
        s, k = _ODD_SPACE_RE.subn(" ", s)
        n += k
    if opts.get("typography"):
        s, k = _TYPO_RE.subn(lambda m: _TYPO[m.group()], s)
        n += k
    return s, n


def _clean_entities(s: str, opts: dict) -> tuple[str, int]:
    """Same treatment for characters written as numeric character references."""
    if not (opts.get("watermark") or opts.get("typography")):
        return s, 0
    hits = 0

    def repl(m: re.Match) -> str:
        nonlocal hits
        try:
            cp = int(m.group(1), 16) if m.group(1) else int(m.group(2))
        except ValueError:
            return m.group(0)
        if cp > 0x10FFFF:
            return m.group(0)
        if opts.get("watermark"):
            if _is_invisible_cp(cp):
                hits += 1
                return ""
            if _is_odd_space_cp(cp):
                hits += 1
                return " "
        if opts.get("typography") and chr(cp) in _TYPO:
            hits += 1
            return _TYPO[chr(cp)]
        return m.group(0)

    return _NCR_RE.sub(repl, s), hits


_XML_TEXT_RE = re.compile(r">([^<]+)<")


def _clean_xml_text(s: str, opts: dict) -> tuple[str, int]:
    """Sanitise only the text between tags, never the markup itself."""
    if not (opts.get("watermark") or opts.get("typography")):
        return s, 0
    total = 0

    def repl(m: re.Match) -> str:
        nonlocal total
        txt, n = clean_text(m.group(1), opts)
        total += n
        return ">" + txt + "<"

    s = _XML_TEXT_RE.sub(repl, s)
    s, n = _clean_entities(s, opts)
    return s, total + n


# ------------------------------------------------------------ OOXML

_CORE = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
    b'<cp:coreProperties'
    b' xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"'
    b' xmlns:dc="http://purl.org/dc/elements/1.1/"'
    b' xmlns:dcterms="http://purl.org/dc/terms/"'
    b' xmlns:dcmitype="http://purl.org/dc/dcmitype/"'
    b' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>')

_APP = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
    b'<Properties'
    b' xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"'
    b' xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"/>')

_CUSTOM = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
    b'<Properties'
    b' xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"'
    b' xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"/>')

_RSIDS_RE = re.compile(r"<w:rsids>.*?</w:rsids>", re.S)
_RSID_ATTR_RE = re.compile(r'\s+w:rsid[A-Za-z]*="[^"]*"')
_AUTHOR_RE = re.compile(r'(\s(?:w|w15|w16cid|cp):author=")[^"]*(")')
_INITIALS_RE = re.compile(r'(\s(?:w|w15):initials=")[^"]*(")')
_DATE_ATTR_RE = re.compile(r'\s(?:w|w15|w16du):date="[^"]*"')
_XL_AUTHOR_RE = re.compile(r"(<author>)[^<]+(</author>)")
_PPT_AUTHOR_RE = re.compile(r'((?:<p:cmAuthor|<p188:author)[^>]*\sname=")[^"]*(")')
_PPT_INIT_RE = re.compile(r'((?:<p:cmAuthor|<p188:author)[^>]*\sinitials=")[^"]*(")')
_DC_CREATOR_RE = re.compile(r"(<dc:creator>)[^<]+(</dc:creator>)")
_DC_DATE_RE = re.compile(r"(<dc:date>)[^<]+(</dc:date>)")
_META_WHO_RE = re.compile(r"(<meta:(?:initial-creator|printed-by)>)[^<]+(<)")
_REL_DROP_RE = re.compile(
    r'<Relationship\b[^>]*Type="[^"]*/(?:thumbnail|people)"[^>]*/>')
# Word declares an Override for people.xml; dropping the part without the
# declaration leaves an invalid package, so both go together.
_OVERRIDE_DROP_RE = re.compile(
    r'<Override [^>]*PartName="/(?:docProps/thumbnail[^"]*|word/people[.]xml)"[^>]*/>')


def _detect_core(data: bytes, kinds: list[str]) -> None:
    s = data.decode("utf-8", "replace")
    if re.search(r"<dc:creator>\s*\S", s) or re.search(r"<cp:lastModifiedBy>\s*\S", s):
        _add(kinds, "Author")
    if re.search(r"<dcterms:(created|modified)[^>]*>\s*\S", s):
        _add(kinds, "Timestamps")
    if re.search(r"<cp:revision>\s*\S", s):
        _add(kinds, "Revision")
    if re.search(r"<(dc:title|dc:subject|dc:description|cp:keywords"
                 r"|cp:category|cp:contentStatus)>\s*\S", s):
        _add(kinds, "Properties")


def _detect_app(data: bytes, kinds: list[str]) -> None:
    s = data.decode("utf-8", "replace")
    if re.search(r"<(Company|Manager)>\s*\S", s):
        _add(kinds, "Company")
    if re.search(r"<(Application|AppVersion|Template)>\s*\S", s):
        _add(kinds, "Editor")
    if re.search(r"<(TotalTime|LastPrinted)>\s*\S", s):
        _add(kinds, "Edit time")


def _scrub_xml(data: bytes, opts: dict, kinds: list[str]) -> tuple[bytes, int, bool]:
    s = data.decode("utf-8", "replace")
    before = s

    if _RSIDS_RE.search(s) or _RSID_ATTR_RE.search(s):
        _add(kinds, "Revision IDs")
        s = _RSIDS_RE.sub("", s)
        s = _RSID_ATTR_RE.sub("", s)
    if (_AUTHOR_RE.search(s) or _XL_AUTHOR_RE.search(s)
            or _PPT_AUTHOR_RE.search(s) or _DC_CREATOR_RE.search(s)
            or _META_WHO_RE.search(s)):
        _add(kinds, "Author")
    s = _AUTHOR_RE.sub(r"\1Author\2", s)
    s = _INITIALS_RE.sub(r"\1A\2", s)
    s = _XL_AUTHOR_RE.sub(r"\1Author\2", s)
    s = _PPT_AUTHOR_RE.sub(r"\1Author\2", s)
    s = _PPT_INIT_RE.sub(r"\1A\2", s)
    s = _DC_CREATOR_RE.sub(r"\1Author\2", s)
    s = _META_WHO_RE.sub(r"\1Author\2", s)
    if _DATE_ATTR_RE.search(s) or _DC_DATE_RE.search(s):
        _add(kinds, "Timestamps")
    s = _DATE_ATTR_RE.sub("", s)
    s = _DC_DATE_RE.sub(r"\1\2", s)

    s, marks = _clean_xml_text(s, opts)
    return s.encode("utf-8"), marks, s != before


def _write_zip(dst: Path, entries: list[tuple[zipfile.ZipInfo, bytes]]) -> None:
    """Rezip with a fixed timestamp so creation times leak nothing."""
    tmp = dst.with_suffix(dst.suffix + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for it, data in entries:
            zi = zipfile.ZipInfo(it.filename, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = it.compress_type
            zi.external_attr = it.external_attr
            zi.create_system = 0
            z.writestr(zi, data)
    os.replace(tmp, dst)


def _ooxml(src: Path, dst: Path, opts: dict) -> tuple[list[str], int, int]:
    kinds: list[str] = []
    marks = dropped = 0
    entries: list[tuple[zipfile.ZipInfo, bytes]] = []

    with zipfile.ZipFile(src) as zin:
        for it in zin.infolist():
            if it.is_dir():
                continue
            low = it.filename.lower()
            data = zin.read(it.filename)

            if low.startswith("docprops/thumbnail"):
                _add(kinds, "Thumbnail")
                dropped += 1
                continue
            if low == "word/people.xml":
                _add(kinds, "Author")
                dropped += 1
                continue

            if low == "[content_types].xml":
                text = data.decode("utf-8", "replace")
                data = _OVERRIDE_DROP_RE.sub("", text).encode("utf-8")
            elif low == "docprops/core.xml":
                _detect_core(data, kinds)
                data = _CORE
                dropped += 1
            elif low == "docprops/app.xml":
                _detect_app(data, kinds)
                data = _APP
                dropped += 1
            elif low == "docprops/custom.xml":
                _add(kinds, "Custom properties")
                data = _CUSTOM
                dropped += 1
            elif low.endswith(".rels"):
                text = data.decode("utf-8", "replace")
                text, n = _REL_DROP_RE.subn("", text)
                dropped += n
                data = text.encode("utf-8")
            elif low.endswith(".xml"):
                data, n, changed = _scrub_xml(data, opts, kinds)
                marks += n
                if changed and not n:
                    dropped += 1
            entries.append((it, data))

    _write_zip(dst, entries)
    return kinds, marks, dropped


# ------------------------------------------------------------ ODF

_ODF_META = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<office:document-meta'
    b' xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
    b' xmlns:dc="http://purl.org/dc/elements/1.1/"'
    b' xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"'
    b' office:version="1.3"><office:meta/></office:document-meta>')

_MANIFEST_THUMB_RE = re.compile(
    r'<manifest:file-entry[^>]*manifest:full-path="Thumbnails/[^"]*"[^>]*/>')


def _odf(src: Path, dst: Path, opts: dict) -> tuple[list[str], int, int]:
    kinds: list[str] = []
    marks = dropped = 0
    entries: list[tuple[zipfile.ZipInfo, bytes]] = []

    with zipfile.ZipFile(src) as zin:
        for it in zin.infolist():
            if it.is_dir():
                continue
            low = it.filename.lower()
            data = zin.read(it.filename)

            if low.startswith("thumbnails/"):
                _add(kinds, "Thumbnail")
                dropped += 1
                continue
            if low == "meta.xml":
                s = data.decode("utf-8", "replace")
                if re.search(r"<(dc:creator|meta:initial-creator)>\s*\S", s):
                    _add(kinds, "Author")
                if re.search(r"<(dc:date|meta:creation-date)>\s*\S", s):
                    _add(kinds, "Timestamps")
                if re.search(r"<meta:(generator|editing-cycles|editing-duration)>\s*\S", s):
                    _add(kinds, "Editor")
                if "<meta:user-defined" in s:
                    _add(kinds, "Custom properties")
                data = _ODF_META
                dropped += 1
            elif low == "meta-inf/manifest.xml":
                text, n = _MANIFEST_THUMB_RE.subn("", data.decode("utf-8", "replace"))
                dropped += n
                data = text.encode("utf-8")
            elif low.endswith(".xml"):
                data, n, _changed = _scrub_xml(data, opts, kinds)
                marks += n
            entries.append((it, data))

    _write_zip(dst, entries)
    return kinds, marks, dropped


# ------------------------------------------------------------ PDF


def _pdf(src: Path, dst: Path, _opts: dict) -> tuple[list[str], int, int]:
    from pypdf import PdfReader, PdfWriter

    kinds: list[str] = []
    dropped = 0

    reader = PdfReader(str(src))
    md = reader.metadata or {}
    live = [v for v in md.values() if str(v).strip()]
    if live:
        _add(kinds, "Document info")
        dropped += len(live)
    try:
        if reader.xmp_metadata is not None:
            _add(kinds, "XMP")
            dropped += 1
    except Exception:                                       # noqa: BLE001
        pass

    writer = PdfWriter(clone_from=str(src))
    root = writer.root_object
    if "/Metadata" in root:
        del root["/Metadata"]
        _add(kinds, "XMP")
    for key in ("/PieceInfo", "/LastModified"):
        if key in root:
            del root[key]
            dropped += 1
    for page in writer.pages:
        for key in ("/Metadata", "/PieceInfo", "/LastModified"):
            if key in page:
                del page[key]
                _add(kinds, "Page info")
                dropped += 1

    try:
        writer.metadata = None
    except Exception:                                       # noqa: BLE001
        pass

    tmp = dst.with_suffix(dst.suffix + ".part")
    with open(tmp, "wb") as fh:
        writer.write(fh)
    os.replace(tmp, dst)
    return kinds, 0, dropped


# ------------------------------------------------------------ text / markup

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_HTML_META_RE = re.compile(
    r'<meta\b[^>]*\bname\s*=\s*["\']?'
    r'(?:author|generator|creator|publisher|copyright|owner|company|'
    r'application-name|template|revised|date|last-modified|progid|originator|'
    r'dc\.[\w.-]*|dcterms\.[\w.-]*)'
    r'["\'\s][^>]*>', re.I)
_OFFICE_BLOCK_RE = re.compile(
    r"<(o:DocumentProperties|o:OfficeDocumentSettings|w:WordDocument)\b.*?</\1>",
    re.S | re.I)
_SVG_META_RE = re.compile(r"<metadata\b.*?</metadata>", re.S | re.I)
_SVG_NAMEDVIEW_RE = re.compile(r"<sodipodi:namedview\b[^>]*/>", re.S | re.I)
_SVG_NS_ATTR_RE = re.compile(
    r'\s(?:xmlns:)?(?:inkscape|sodipodi)[\w:.-]*="[^"]*"')


def _markup(text: str, opts: dict, kinds: list[str]) -> tuple[str, int, int]:
    dropped = 0
    for rx, kind in ((_HTML_META_RE, "Meta tags"),
                     (_OFFICE_BLOCK_RE, "Office data"),
                     (_SVG_META_RE, "Embedded metadata"),
                     (_SVG_NAMEDVIEW_RE, "Editor state"),
                     (_HTML_COMMENT_RE, "Comments")):
        text, n = rx.subn("", text)
        if n:
            _add(kinds, kind)
            dropped += n
    text, n = _SVG_NS_ATTR_RE.subn("", text)
    if n:
        _add(kinds, "Editor state")
        dropped += n
    text, marks = _clean_xml_text(text, opts)
    return text, marks, dropped


def _rtf_drop_group(text: str, marker: str) -> tuple[str, int]:
    """Remove balanced RTF destination groups such as {\\info ...}."""
    out: list[str] = []
    hits, i = 0, 0
    while True:
        j = text.find(marker, i)
        if j == -1:
            out.append(text[i:])
            return "".join(out), hits
        start = text.rfind("{", i, j + 1)
        if start == -1 or text[start + 1:j].strip():
            out.append(text[i:j + len(marker)])
            i = j + len(marker)
            continue
        depth, k = 0, start
        while k < len(text):
            ch = text[k]
            if ch == "{" and text[k - 1:k] != "\\":
                depth += 1
            elif ch == "}" and text[k - 1:k] != "\\":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        out.append(text[i:start])
        hits += 1
        i = k + 1


def _rtf(text: str, opts: dict, kinds: list[str]) -> tuple[str, int, int]:
    dropped = 0
    for marker, kind in ((r"\info", "Document info"),
                         (r"\*\generator", "Editor"),
                         (r"\*\company", "Company"),
                         (r"\*\userprops", "Custom properties")):
        text, n = _rtf_drop_group(text, marker)
        if n:
            _add(kinds, kind)
            dropped += n
    text, marks = clean_text(text, opts)
    return text, marks, dropped


def _decode(raw: bytes) -> tuple[str, str, bool]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace"), "utf-8", True
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace"), "utf-16", False
    try:
        return raw.decode("utf-8"), "utf-8", False
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace"), "cp1252", False


def _text_file(src: Path, dst: Path, opts: dict) -> tuple[list[str], int, int]:
    kinds: list[str] = []
    raw = src.read_bytes()
    text, enc, bom = _decode(raw)
    dropped = 0
    if bom:
        _add(kinds, "Byte-order mark")
        dropped += 1

    ext = src.suffix.lower()
    if ext in MARKUP:
        text, marks, n = _markup(text, opts, kinds)
        dropped += n
    elif ext in RTF:
        text, marks, n = _rtf(text, opts, kinds)
        dropped += n
    elif ext == ".xml":
        text, marks = _clean_xml_text(text, opts)
    else:
        text, marks = clean_text(text, opts)

    tmp = dst.with_suffix(dst.suffix + ".part")
    tmp.write_bytes(text.encode(enc, "replace"))
    os.replace(tmp, dst)
    return kinds, marks, dropped


# ------------------------------------------------------------ verify


def _verify_zip(path: Path, opts: dict) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                low = name.lower()
                if low.startswith(("docprops/thumbnail", "thumbnails/")):
                    return False
                if low == "word/people.xml":
                    return False
                if not low.endswith((".xml", ".rels")):
                    continue
                if z.getinfo(name).file_size > 16 * 1024 * 1024:
                    continue
                s = z.read(name).decode("utf-8", "replace")
                if re.search(r"<cp:lastModifiedBy>\s*[^<\s]", s):
                    return False
                if re.search(r"<dc:creator>(?!Author<)\s*[^<\s]", s):
                    return False
                if "<w:rsids>" in s or _RSID_ATTR_RE.search(s):
                    return False
                if re.search(r'\bauthor="(?!Author")[^"]+', s):
                    return False
                if opts.get("watermark") and _INVISIBLE_RE.search(s):
                    return False
    except Exception:                                       # noqa: BLE001
        return False
    return True


def _verify_pdf(path: Path) -> bool:
    try:
        from pypdf import PdfReader

        r = PdfReader(str(path))
        md = r.metadata or {}
        if any(str(v).strip() for v in md.values()):
            return False
        if "/Metadata" in r.trailer["/Root"]:
            return False
    except Exception:                                       # noqa: BLE001
        return False
    return True


def _verify_text(path: Path, opts: dict) -> bool:
    try:
        raw = path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            return False
        text, _enc, _bom = _decode(raw)
        if opts.get("watermark") and _INVISIBLE_RE.search(text):
            return False
        if path.suffix.lower() in MARKUP and _HTML_META_RE.search(text):
            return False
    except Exception:                                       # noqa: BLE001
        return False
    return True


# ------------------------------------------------------------ public


def scrub_file(src: Path, dst: Path, opts: dict | None = None) -> dict:
    """Write a metadata-free copy of a document. Never touches *src*."""
    opts = opts or {}
    src, dst = Path(src), Path(dst)
    res = {"ok": False, "kinds": [], "dropped": 0, "gps": False, "marks": 0,
           "lossless": True, "saved": 0, "out": str(dst), "error": "",
           "tags": 0, "unit": "items", "verified": False}
    try:
        ext = src.suffix.lower()
        dst.parent.mkdir(parents=True, exist_ok=True)
        before = src.stat().st_size

        if ext in OOXML:
            kinds, marks, dropped = _ooxml(src, dst, opts)
            good = _verify_zip(dst, opts)
        elif ext in ODF:
            kinds, marks, dropped = _odf(src, dst, opts)
            good = _verify_zip(dst, opts)
        elif ext in PDF:
            kinds, marks, dropped = _pdf(src, dst, opts)
            good = _verify_pdf(dst)
        else:
            kinds, marks, dropped = _text_file(src, dst, opts)
            good = _verify_text(dst, opts)

        if marks:
            _add(kinds, "Hidden markers")
        res.update(ok=True, kinds=kinds, marks=marks, dropped=dropped,
                   tags=dropped, verified=good,
                   saved=max(0, before - dst.stat().st_size))
    except Exception as exc:                                # noqa: BLE001
        res["error"] = f"{type(exc).__name__}: {exc}"
    return res
