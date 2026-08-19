"""Metadata removal core.

JPEG / PNG / WebP are scrubbed at the byte level: the pixel payload is never
re-encoded, so cleaning is bit-exact lossless. Everything else falls back to a
Pillow re-encode with all metadata dropped.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

import scrub_doc

IMAGES = {
    ".jpg", ".jpeg", ".jpe", ".jfif",
    ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif",
}
DOCS = scrub_doc.SUPPORTED
TEXTUAL = scrub_doc.TEXTUAL
PLAIN_TEXT = scrub_doc.PLAIN | scrub_doc.MARKUP
SUPPORTED = IMAGES | DOCS

# ---------------------------------------------------------------- JPEG


def _jpeg(data: bytes) -> tuple[bytes, list[str], int]:
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")

    out = bytearray(b"\xff\xd8")
    kinds: list[str] = []
    dropped = 0
    i, n = 2, len(data)

    while i < n:
        if data[i] != 0xFF:
            raise ValueError("bad marker")
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1

        if marker == 0xD9:                      # EOI
            out += b"\xff\xd9"
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            out += bytes((0xFF, marker))
            continue

        if i + 2 > n:
            break
        seglen = struct.unpack(">H", data[i:i + 2])[0]
        seg = data[i:i + seglen]
        i += seglen

        if marker == 0xDA:                      # SOS -> entropy data to EOI
            out += bytes((0xFF, marker)) + seg
            end = data.find(b"\xff\xd9", i)
            out += data[i:end + 2] if end != -1 else data[i:]
            break

        keep = True
        if 0xE0 <= marker <= 0xEF or marker == 0xFE:
            keep = False
            body = seg[2:]
            if marker == 0xE0 and body[:5] == b"JFIF\x00":
                keep = True                     # density, harmless
            elif marker == 0xE2 and body[:12] == b"ICC_PROFILE\x00":
                keep = True                     # colour accuracy
            elif marker == 0xEE and body[:5] == b"Adobe":
                keep = True                     # colour transform
            elif marker == 0xE1 and body[:6] == b"Exif\x00\x00":
                kinds.append("EXIF")
            elif marker == 0xE1 and b"ns.adobe.com/xap" in body[:64]:
                kinds.append("XMP")
            elif marker == 0xED:
                kinds.append("IPTC")
            elif marker == 0xFE:
                kinds.append("Comment")
            elif marker == 0xE2:
                kinds.append("MPF")
            else:
                kinds.append("APP%d" % (marker - 0xE0))

        if keep:
            out += bytes((0xFF, marker)) + seg
        else:
            dropped += 1

    if len(out) < n:
        kinds.append("Trailer") if n - len(out) > 4096 and not kinds else None
    return bytes(out), kinds, dropped


# ---------------------------------------------------------------- PNG

_PNG_KEEP = {
    b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM",
    b"sRGB", b"iCCP", b"sBIT", b"bKGD", b"pHYs", b"hIST",
    b"acTL", b"fcTL", b"fdAT",          # APNG
}
_PNG_NAMES = {b"tEXt": "Text", b"zTXt": "Text", b"iTXt": "XMP",
              b"eXIf": "EXIF", b"tIME": "Timestamp"}


def _png(data: bytes) -> tuple[bytes, list[str], int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    out = bytearray(data[:8])
    kinds: list[str] = []
    dropped = 0
    i = 8

    while i + 8 <= len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        ctype = data[i + 4:i + 8]
        chunk = data[i:i + 12 + length]
        i += 12 + length
        if ctype in _PNG_KEEP:
            out += chunk
        else:
            dropped += 1
            name = _PNG_NAMES.get(ctype, ctype.decode("latin-1", "replace"))
            if name not in kinds:
                kinds.append(name)
        if ctype == b"IEND":
            break
    return bytes(out), kinds, dropped


# ---------------------------------------------------------------- WebP


def _webp(data: bytes) -> tuple[bytes, list[str], int]:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP")
    body = bytearray()
    kinds: list[str] = []
    dropped = 0
    i = 12

    while i + 8 <= len(data):
        fourcc = data[i:i + 4]
        size = struct.unpack("<I", data[i + 4:i + 8])[0]
        payload = data[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)

        if fourcc in (b"EXIF", b"XMP "):
            dropped += 1
            kinds.append("EXIF" if fourcc == b"EXIF" else "XMP")
            continue
        if fourcc == b"VP8X" and len(payload) >= 1:
            payload = bytes([payload[0] & ~0x0C]) + payload[1:]  # clear EXIF/XMP
        body += fourcc + struct.pack("<I", len(payload)) + payload
        if len(payload) & 1:
            body += b"\x00"

    out = b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + bytes(body)
    return out, kinds, dropped


# ---------------------------------------------------------------- fallback


def _reencode(src: Path, dst: Path) -> tuple[list[str], int]:
    from PIL import Image

    kinds: list[str] = []
    with Image.open(src) as im:
        fmt = im.format
        if im.info.get("exif") or getattr(im, "getexif", lambda: {})():
            kinds.append("EXIF")
        if im.info.get("xmp") or im.info.get("XML:com.adobe.xmp"):
            kinds.append("XMP")
        if im.info.get("comment"):
            kinds.append("Comment")

        params: dict = {}
        if fmt == "GIF":
            frames = getattr(im, "n_frames", 1)
            if frames > 1:
                params = {"save_all": True, "loop": im.info.get("loop", 0),
                          "duration": im.info.get("duration", 100)}
        elif fmt == "TIFF":
            params = {"compression": im.info.get("compression", "raw")}

        clean = im.copy() if not params.get("save_all") else im
        clean.info = {k: v for k, v in clean.info.items()
                      if k in ("transparency", "loop", "duration")}
        clean.save(dst, format=fmt, **params)
    return kinds, len(kinds)


# ---------------------------------------------------------------- public


def probe(path: Path) -> dict:
    """Cheap read-only look at what identifying data a file carries."""
    info = {"tags": 0, "gps": False}
    try:
        from PIL import Image

        with Image.open(path) as im:
            exif = im.getexif()
            info["tags"] = len(exif)
            for ifd in (0x8769, 0xA005):
                try:
                    info["tags"] += len(exif.get_ifd(ifd))
                except Exception:
                    pass
            try:
                gps = exif.get_ifd(0x8825)
                if gps:
                    info["tags"] += len(gps)
                    info["gps"] = True
            except Exception:
                pass
    except Exception:
        pass
    return info


# identifying EXIF/TIFF tags: description, make, model, software, timestamps,
# artist, copyright, host computer, Exif/GPS/Interop IFDs, XMP, IPTC, Photoshop
_TELLTALE = {0x010E, 0x010F, 0x0110, 0x0131, 0x0132, 0x013B, 0x013C, 0x8298,
             0x8769, 0x8825, 0xA005, 0x02BC, 0x83BB, 0x8649, 0x9286, 0x9003,
             0x9004, 0xC614, 0xC62F}


def verify(path: Path) -> bool:
    """True when the written file no longer exposes identifying metadata."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            exif = im.getexif()
            if any(tag in exif for tag in _TELLTALE):
                return False
            for key in ("exif", "xmp", "XML:com.adobe.xmp", "comment",
                        "photoshop", "iptc", "Description", "Artist", "Software"):
                if im.info.get(key):
                    return False
    except Exception:
        return False
    return True


def scrub_file(src: Path, dst: Path, opts: dict | None = None) -> dict:
    """Write a metadata-free copy of *src* to *dst*. Never touches *src*."""
    src, dst = Path(src), Path(dst)
    if src.suffix.lower() in DOCS:
        return scrub_doc.scrub_file(src, dst, opts)
    res = {"ok": False, "kinds": [], "dropped": 0, "gps": False, "marks": 0,
           "lossless": True, "saved": 0, "out": str(dst), "error": "",
           "unit": "tags"}
    try:
        pre = probe(src)
        res["gps"] = pre["gps"]
        raw = src.read_bytes()
        ext = src.suffix.lower()

        if ext in (".jpg", ".jpeg", ".jpe", ".jfif") and raw[:2] == b"\xff\xd8":
            data, kinds, dropped = _jpeg(raw)
        elif ext == ".png" or raw[:8] == b"\x89PNG\r\n\x1a\n":
            data, kinds, dropped = _png(raw)
        elif ext == ".webp" or raw[:4] == b"RIFF":
            data, kinds, dropped = _webp(raw)
        else:
            data = None
            kinds, dropped = [], 0

        dst.parent.mkdir(parents=True, exist_ok=True)
        if data is not None:
            tmp = dst.with_suffix(dst.suffix + ".part")
            tmp.write_bytes(data)
            os.replace(tmp, dst)
            res["saved"] = max(0, len(raw) - len(data))
        else:
            res["lossless"] = False
            kinds, dropped = _reencode(src, dst)
            res["saved"] = max(0, len(raw) - dst.stat().st_size)

        if pre["gps"] and "GPS" not in kinds:
            kinds = ["GPS"] + kinds
        res.update(ok=True, kinds=kinds, dropped=max(dropped, len(kinds)),
                   tags=pre["tags"], verified=verify(dst))
    except Exception as exc:                                # noqa: BLE001
        res["error"] = f"{type(exc).__name__}: {exc}"
    return res


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    i = 1
    while True:
        cand = parent / f"{stem} ({i}){suffix}"
        if not cand.exists():
            return cand
        i += 1
