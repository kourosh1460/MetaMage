"""Round-trip check: build samples with metadata, scrub them, verify."""

from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from PIL import Image                      # noqa: E402
import scrub                               # noqa: E402

TMP = Path(sys.argv[1] if len(sys.argv) > 1 else "./_selftest").resolve()


def pixels(p: Path) -> str:
    with Image.open(p) as im:
        im.load()
        return hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest()


def make_samples(d: Path) -> list[Path]:
    d.mkdir(parents=True, exist_ok=True)
    out = []
    base = Image.new("RGB", (160, 120))
    for x in range(160):
        for y in range(120):
            base.putpixel((x, y), (x, y * 2 % 256, (x * y) % 256))

    # JPEG with EXIF incl. GPS
    exif = Image.Exif()
    exif[0x010F] = "TestCam Inc"
    exif[0x0110] = "Model X"
    exif[0x0132] = "2021:07:04 12:00:00"
    exif[0x9286] = "secret comment"
    gps = {1: "N", 2: (37.0, 46.0, 30.0), 3: "W", 4: (122.0, 25.0, 10.0)}
    exif[0x8825] = gps
    j = d / "sample.jpg"
    base.save(j, "JPEG", quality=92, exif=exif)
    out.append(j)

    # PNG with text chunks + eXIf
    from PIL import PngImagePlugin
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Author", "Somebody")
    meta.add_text("Comment", "private note")
    meta.add_itxt("XML:com.adobe.xmp", "<x:xmpmeta>gps here</x:xmpmeta>")
    p = d / "sample.png"
    base.save(p, "PNG", pnginfo=meta, exif=exif)
    out.append(p)

    # WebP with EXIF + XMP
    w = d / "sample.webp"
    base.save(w, "WEBP", quality=90, exif=exif.tobytes(),
              xmp=b"<x:xmpmeta>secret</x:xmpmeta>")
    out.append(w)

    # TIFF + GIF + BMP
    t = d / "sample.tiff"
    base.save(t, "TIFF", description="private", software="TestCam")
    out.append(t)
    g = d / "sample.gif"
    base.convert("P").save(g, "GIF", comment=b"private gif comment")
    out.append(g)
    b = d / "sample.bmp"
    base.save(b, "BMP")
    out.append(b)
    return out


def main() -> int:
    src_dir = TMP / "in"
    dst_dir = TMP / "out"
    files = make_samples(src_dir)
    fails = 0
    for f in files:
        before = pixels(f)
        dst = scrub.unique_path(dst_dir / f.name)
        r = scrub.scrub_file(f, dst)
        after = pixels(dst) if dst.exists() else ""
        identical = before == after
        raw = dst.read_bytes()
        leaked = [s for s in (b"TestCam", b"secret", b"private", b"Somebody",
                              b"Model X", b"xmpmeta", b"2021:07:04")
                  if s in raw]
        status = "OK " if (r["ok"] and not leaked and (identical or not r["lossless"])) else "FAIL"
        if status == "FAIL":
            fails += 1
        print(f"{status} {f.name:14s} lossless={r['lossless']!s:5s} "
              f"pixels_identical={identical!s:5s} verified={r.get('verified')!s:5s} "
              f"kinds={r['kinds']} tags={r.get('tags')} leaked={leaked} err={r['error']}")
    print("FAILURES:", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
