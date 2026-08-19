# MetaMage

A small Windows app that erases metadata from images, documents and text.
Drag files in, get clean copies out. iOS-styled interface, light and dark.

<p align="center">
  <img src="docs/light.png" width="45%" alt="MetaMage, light">
  <img src="docs/dark.png" width="45%" alt="MetaMage, dark">
</p>

## What it removes

**Images** - EXIF (camera make/model, serial numbers, timestamps, lens data),
GPS coordinates, XMP, IPTC, Photoshop resource blocks, JPEG comments, embedded
thumbnails and vendor trailers appended after the image data. Colour
information (ICC profiles, gamma, chromaticity) is kept, so cleaned files still
look right.

**Documents** - author and last-modified-by names, company and manager,
revision counts and editing time, created/modified timestamps, custom document
properties, tracked-change and comment authors, Word revision-save ids (rsids),
the template and application that produced the file, embedded preview
thumbnails, and the zip entry timestamps inside the package. Comment and
tracked-change authors are renamed to `Author` rather than deleted, so the
markup itself still works.

**PDF** - the document info dictionary (author, creator, producer, title,
keywords) and XMP metadata streams, at document and page level.

**Text and markup** - byte-order marks, HTML `author` / `generator` / `dc.*`
meta tags, HTML comments, Office document-property blocks, SVG `<metadata>` and
Inkscape/Sodipodi editor state, and the RTF `\info`, `\generator`, `\company`
and `\userprops` groups.

### Hidden text markers

An optional switch, on by default for text-bearing files. It removes invisible
characters that survive copy-paste and can carry identifying markers:
zero-width space / joiner / non-joiner, word joiner, bidi overrides, Mongolian
and Hangul filler characters, variation selectors, musical format controls, and
the Unicode tag block (U+E0000-E007F) - both as literal characters and as
numeric character references such as `&#8203;`. Unusual spacing (non-breaking,
en/em/thin/hair spaces, ideographic space) is normalised to a plain space.

A second switch, off by default, normalises typography: curly quotes, en and em
dashes, primes and ellipses become plain ASCII. It changes visible text, which
is why it is opt-in.

Only the text between tags is touched - markup, attributes and formatting are
never rewritten.

## How it removes it

| Format | Method | Content |
| --- | --- | --- |
| JPEG | segment rewrite - APPn/COM markers dropped, entropy data copied verbatim | bit-identical |
| PNG | chunk rewrite - text/eXIf/tIME dropped, APNG frames kept | bit-identical |
| WebP | RIFF chunk rewrite - EXIF/XMP chunks dropped, VP8X flags fixed | bit-identical |
| TIFF, GIF, BMP | Pillow re-encode with all tags dropped | re-encoded |
| DOCX, XLSX, PPTX | zip rewrite - property parts blanked, ids and authors scrubbed | not re-rendered |
| ODT, ODS, ODP | zip rewrite - `meta.xml` blanked, thumbnails dropped | not re-rendered |
| PDF | pypdf clone with info dict and XMP removed | pages untouched |
| HTML, SVG, RTF, TXT | targeted text rewrite | text only |

Nothing is ever written over an original. Cleaned copies land in a `Cleaned`
subfolder next to the source, or in a folder you choose. Every output file is
re-opened and checked for identifying data before it is reported as clean.

Supported: `.jpg` `.jpeg` `.jpe` `.jfif` `.png` `.webp` `.tif` `.tiff` `.bmp`
`.gif` `.docx` `.docm` `.dotx` `.dotm` `.xlsx` `.xlsm` `.xltx` `.xltm` `.pptx`
`.pptm` `.potx` `.ppsx` `.odt` `.ods` `.odp` `.odg` `.pdf` `.rtf` `.html`
`.htm` `.xhtml` `.svg` `.txt` `.md` `.markdown` `.rst` `.csv` `.tsv` `.log`
`.json` `.xml` `.yml` `.yaml` `.srt` `.vtt` `.tex` `.ini`

## Install

Download `MetaMage-Setup.exe` from the releases page and run it. It installs to
`%LOCALAPPDATA%\Programs\MetaMage`, needs no administrator rights, and adds a
Start Menu entry (plus an optional desktop shortcut). Uninstall from
Settings > Apps like any other program.

<p align="center"><img src="docs/installer.png" width="45%" alt="Installer"></p>

Silent install:

```bash
MetaMage-Setup.exe --silent
```

Add `--no-desktop` to skip the desktop shortcut.

## Build from source

```bash
pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File build.ps1
```

Produces `dist\MetaMage-Setup.exe`. The unpacked app lands in
`build\dist\MetaMage`.

## Layout

```
app/metamage.py       UI
app/scrub.py          image metadata removal
app/scrub_doc.py      document and text metadata removal
app/theme.py          palette + stylesheet
installer/setup.py    installer and uninstaller logic
tools/make_icon.py    generates the icon
tools/selftest.py     image round-trip test
tools/selftest_docs.py document round-trip test
build.ps1             builds everything
```

## Test

```bash
python tools/selftest.py ./_selftest
```

```bash
python tools/selftest_docs.py ./_selftest_docs
```

The first builds sample images carrying EXIF, GPS, XMP, PNG text chunks and GIF
comments, cleans them, then asserts the payload strings are gone and the
decoded pixels are unchanged. The second builds a DOCX, ODT, PDF, HTML, RTF,
SVG and plain text files carrying author names, company details, revision ids,
timestamps, thumbnails and hidden Unicode markers, and asserts every payload is
gone while the visible sentence survives.
