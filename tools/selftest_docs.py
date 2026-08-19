"""Round-trip test for the document scrubber.

Builds documents carrying author names, company details, revision ids,
timestamps, thumbnails and hidden Unicode markers, cleans them, then asserts
the payloads are gone and the visible content survived.
"""

from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import scrub_doc  # noqa: E402

WHO = "Jane Q. Doe"
CO = "ACME Holdings Ltd"
BODY = "Hello world, this is the visible sentence."
HIDDEN = "".join(chr(c) for c in (0x200B, 0x200D, 0xFEFF, 0x2060, 0xE0041))
MARKS = HIDDEN + chr(0x00A0)
BOM = chr(0xFEFF)


def docx(path: Path) -> None:
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Default Extension="jpeg" ContentType="image/jpeg"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
          '<Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>'
          '<Override PartName="/word/people.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail" Target="docProps/thumbnail.jpeg"/>'
            '</Relationships>')
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"'
            ' xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/"'
            ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>Quarterly plan</dc:title><dc:creator>' + WHO + '</dc:creator>'
            '<cp:lastModifiedBy>' + WHO + '</cp:lastModifiedBy><cp:revision>7</cp:revision>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-04T09:12:00Z</dcterms:created>'
            '<dcterms:modified xsi:type="dcterms:W3CDTF">2026-02-11T18:30:00Z</dcterms:modified>'
            '<cp:keywords>internal, draft</cp:keywords></cp:coreProperties>')
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           '<Application>Microsoft Office Word</Application><Company>' + CO + '</Company>'
           '<Manager>' + WHO + '</Manager><TotalTime>412</TotalTime><AppVersion>16.0000</AppVersion>'
           '<Template>Normal.dotm</Template></Properties>')
    custom = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"'
              ' xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
              '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="ClientCode">'
              '<vt:lpwstr>NDA-4417</vt:lpwstr></property></Properties>')
    settings = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:proofState w:spelling="clean"/>'
                '<w:rsids><w:rsidRoot w:val="00A21C3F"/><w:rsid w:val="00A21C3F"/>'
                '<w:rsid w:val="00B54E22"/></w:rsids></w:settings>')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:body><w:p w:rsidR="00A21C3F" w:rsidRDefault="00B54E22">'
           '<w:r><w:t xml:space="preserve">' + BODY + MARKS + '</w:t></w:r>'
           '<w:ins w:id="1" w:author="' + WHO + '" w:date="2026-02-11T18:22:00Z">'
           '<w:r><w:t> Inserted phrase.</w:t></w:r></w:ins>'
           '</w:p></w:body></w:document>')

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/settings.xml", settings)
        z.writestr("word/people.xml",
                   '<w15:people xmlns:w15="x"><w15:person w15:author="'
                   + WHO + '"/></w15:people>')
        z.writestr("docProps/core.xml", core)
        z.writestr("docProps/app.xml", app)
        z.writestr("docProps/custom.xml", custom)
        z.writestr("docProps/thumbnail.jpeg", b"\xff\xd8\xff\xe0fake-thumb\xff\xd9")


def odt(path: Path) -> None:
    meta = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
            ' xmlns:dc="http://purl.org/dc/elements/1.1/"'
            ' xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0">'
            '<office:meta><meta:initial-creator>' + WHO + '</meta:initial-creator>'
            '<dc:creator>' + WHO + '</dc:creator>'
            '<meta:creation-date>2026-01-04T09:12:00</meta:creation-date>'
            '<meta:generator>LibreOffice/24.2</meta:generator>'
            '<meta:editing-cycles>19</meta:editing-cycles>'
            '<meta:user-defined meta:name="Client">' + CO + '</meta:user-defined>'
            '</office:meta></office:document-meta>')
    content = ('<?xml version="1.0" encoding="UTF-8"?>'
               '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
               ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
               '<office:body><office:text><text:p>' + BODY + MARKS + '</text:p>'
               '</office:text></office:body></office:document-content>')
    manifest = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
                '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                '<manifest:file-entry manifest:full-path="Thumbnails/thumbnail.png" manifest:media-type="image/png"/>'
                '</manifest:manifest>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, "application/vnd.oasis.opendocument.text")
        z.writestr("META-INF/manifest.xml", manifest)
        z.writestr("meta.xml", meta)
        z.writestr("content.xml", content)
        z.writestr("Thumbnails/thumbnail.png", b"\x89PNG\r\n\x1a\nfake")


def pdf(path: Path) -> None:
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.add_metadata({"/Author": WHO, "/Creator": "Word", "/Producer": CO,
                    "/Title": "Quarterly plan", "/Keywords": "internal"})
    with open(path, "wb") as fh:
        w.write(fh)


def plain(path: Path) -> None:
    body = BOM + BODY + MARKS + "\nSecond line" + MARKS + "\n"
    path.write_bytes(body.encode("utf-8"))


def html(path: Path) -> None:
    path.write_text(
        "<!doctype html><html><head>"
        '<meta charset="utf-8">'
        '<meta name="author" content="' + WHO + '">'
        '<meta name="generator" content="SomeEditor 4.2">'
        '<meta name="dc.creator" content="' + WHO + '">'
        "<title>Page</title></head><body>"
        "<!-- built by " + WHO + " on 2026-02-11 -->"
        "<p>" + BODY + MARKS + "</p></body></html>", encoding="utf-8")


def rtf(path: Path) -> None:
    path.write_text(
        "{\\rtf1\\ansi"
        "{\\info{\\author " + WHO + "}{\\company " + CO + "}{\\creatim\\yr2026}}"
        "{\\*\\generator Riched20 10.0.19041}"
        "\\pard " + BODY + "\\par}", encoding="cp1252")


def svg(path: Path) -> None:
    path.write_text(
        '<?xml version="1.0"?>'
        '<svg xmlns="http://www.w3.org/2000/svg"'
        ' xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"'
        ' xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.0.dtd"'
        ' width="100" height="100" inkscape:version="1.3">'
        "<metadata><rdf>" + WHO + "</rdf></metadata>"
        '<sodipodi:namedview inkscape:current-layer="layer1"/>'
        "<!-- author " + WHO + " -->"
        '<rect width="100" height="100" fill="#007AFF"/></svg>', encoding="utf-8")


def zip_text(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        return "\n".join(z.read(n).decode("utf-8", "replace")
                         for n in z.namelist() if n.endswith((".xml", ".rels")))


def main(root: Path) -> int:
    if root.exists():
        shutil.rmtree(root)
    src, out = root / "src", root / "out"
    src.mkdir(parents=True)
    out.mkdir(parents=True)

    docx(src / "report.docx")
    odt(src / "notes.odt")
    pdf(src / "brief.pdf")
    plain(src / "draft.txt")
    plain(src / "draft.md")
    html(src / "page.html")
    rtf(src / "letter.rtf")
    svg(src / "logo.svg")

    opts = {"watermark": True, "typography": False}
    fails = []

    for f in sorted(src.iterdir()):
        dst = out / f.name
        res = scrub_doc.scrub_file(f, dst, opts)
        tag = f.name

        if not res["ok"]:
            fails.append(tag + ": " + res["error"])
            continue
        if not res["verified"]:
            fails.append(tag + ": verify failed")

        if f.suffix in (".docx", ".odt"):
            blob = zip_text(dst)
            names = zipfile.ZipFile(dst).namelist()
            if WHO in blob:
                fails.append(tag + ": author survived")
            if CO in blob:
                fails.append(tag + ": company survived")
            if "<w:rsids>" in blob or "w:rsidR=" in blob:
                fails.append(tag + ": revision ids survived")
            if "NDA-4417" in blob:
                fails.append(tag + ": custom property survived")
            if "2026-01-04" in blob or "2026-02-11" in blob:
                fails.append(tag + ": timestamp survived")
            if any(n.lower().startswith(("docprops/thumbnail", "thumbnails/")) for n in names):
                fails.append(tag + ": thumbnail survived")
            if "word/people.xml" in names:
                fails.append(tag + ": people part survived")
            if "/word/people.xml" in blob or "/docProps/thumbnail" in blob:
                fails.append(tag + ": content-type override left dangling")
            if BODY not in blob:
                fails.append(tag + ": body text lost")
            if any(c in blob for c in HIDDEN):
                fails.append(tag + ": hidden markers survived")
            with zipfile.ZipFile(dst) as z:
                if any(i.date_time[:3] != (1980, 1, 1) for i in z.infolist()):
                    fails.append(tag + ": zip timestamps survived")
        elif f.suffix == ".pdf":
            from pypdf import PdfReader

            r = PdfReader(str(dst))
            md = r.metadata or {}
            if any(str(v).strip() for v in md.values()):
                fails.append(tag + ": info dict survived " + str(dict(md)))
            if len(r.pages) != 1:
                fails.append(tag + ": page lost")
        else:
            enc = "cp1252" if f.suffix == ".rtf" else "utf-8"
            text = dst.read_text(encoding=enc)
            if dst.read_bytes().startswith(b"\xef\xbb\xbf"):
                fails.append(tag + ": BOM survived")
            if WHO in text:
                fails.append(tag + ": author survived")
            if f.suffix == ".rtf" and CO in text:
                fails.append(tag + ": company survived")
            if any(c in text for c in HIDDEN):
                fails.append(tag + ": hidden markers survived")
            if f.suffix != ".svg" and BODY not in text:
                fails.append(tag + ": body text lost")

        print("  %-14s kinds=%-58s marks=%-3d verified=%s"
              % (tag, ",".join(res["kinds"]) or "-", res["marks"], res["verified"]))

    print()
    if fails:
        for f in fails:
            print("FAIL  " + f)
        return 1
    print("PASS  all documents cleaned")
    return 0


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("_selftest_docs")
    sys.exit(main(target))
