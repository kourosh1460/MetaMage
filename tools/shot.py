"""Dev helper: render the UI to PNG in both themes and both states."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from PySide6.QtWidgets import QApplication          # noqa: E402
import metamage                                     # noqa: E402

OUT = Path(sys.argv[1]).resolve()
SAMPLES = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None


def flush(app, n=6):
    for _ in range(n):
        app.processEvents()


def main() -> int:
    app = QApplication([])
    OUT.mkdir(parents=True, exist_ok=True)

    for mode in ("light", "dark"):
        w = metamage.Main()
        w.mode = mode
        w.theme_btn.mode = mode
        w.apply_theme()
        w.resize(540, 700)
        w.show()
        flush(app)
        w.grab().save(str(OUT / f"{mode}_empty.png"))

        if SAMPLES and SAMPLES.exists():
            w.add_paths([str(SAMPLES)])
            flush(app)
            w.grab().save(str(OUT / f"{mode}_list.png"))
            w.out_mode = "custom"
            w.out_dir = str(OUT / "cleaned")
            w.refresh_out_btn()
            w.start()
            import time
            for _ in range(300):
                flush(app, 2)
                if w.thread is None:
                    break
                time.sleep(0.03)
            flush(app)
            w.grab().save(str(OUT / f"{mode}_done.png"))
        w.close()
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
