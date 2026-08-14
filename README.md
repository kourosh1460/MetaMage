# MetaMage

A small Windows app that erases metadata from images. Drag files in, get clean
copies out. iOS-styled interface, light and dark.

<p align="center">
  <img src="docs/light.png" width="45%" alt="MetaMage, light">
  <img src="docs/dark.png" width="45%" alt="MetaMage, dark">
</p>

## What it removes

EXIF (camera make/model, serial numbers, timestamps, lens data), GPS
coordinates, XMP, IPTC, Photoshop resource blocks, JPEG comments, embedded
thumbnails, and vendor trailers appended after the image data.

Colour information (ICC profiles, gamma, chromaticity) is kept, so cleaned files
still look right.

## How it removes it

| Format | Method | Pixels |
| --- | --- | --- |
| JPEG | segment rewrite — APPn/COM markers dropped, entropy data copied verbatim | bit-identical |
| PNG | chunk rewrite — text/eXIf/tIME dropped, APNG frames kept | bit-identical |
| WebP | RIFF chunk rewrite — EXIF/XMP chunks dropped, VP8X flags fixed | bit-identical |
| TIFF, GIF, BMP | Pillow re-encode with all tags dropped | re-encoded |

Nothing is ever written over an original. Cleaned copies land in a `Cleaned`
subfolder next to the source, or in a folder you choose. Every output file is
re-opened and checked for identifying tags before it is reported as clean.

Supported: `.jpg` `.jpeg` `.jpe` `.jfif` `.png` `.webp` `.tif` `.tiff` `.bmp` `.gif`

## Install

Download `MetaMage-Setup.exe` from the releases page and run it. It installs to
`%LOCALAPPDATA%\Programs\MetaMage`, needs no administrator rights, and adds a
Start Menu entry (plus an optional desktop shortcut). Uninstall from
Settings › Apps like any other program.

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
app/metamage.py     UI
app/scrub.py        metadata removal
app/theme.py        palette + stylesheet
installer/setup.py  installer and uninstaller logic
tools/make_icon.py  generates the icon
tools/selftest.py   round-trip metadata test
build.ps1           builds everything
```

## Test

```bash
python tools/selftest.py ./_selftest
```

Builds sample images carrying EXIF, GPS, XMP, PNG text chunks and GIF comments,
cleans them, then asserts the payload strings are gone and the decoded pixels
are unchanged.
