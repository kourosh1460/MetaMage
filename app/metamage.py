"""MetaMage - strip metadata from images, documents and text.

Windows app, iOS-styled UI.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QObject, QPoint, QPropertyAnimation,
                            QRect, QRectF, QSettings, QSize, Qt, QThread,
                            QTimer, Signal, Slot, Property)
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QFontMetrics, QIcon,
                           QImage, QImageReader, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFileDialog,
                               QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QMenu, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

import scrub
import theme as T

APP_NAME = "MetaMage"
VERSION = "1.1.0"
ORG = "MetaMage"


def resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    p = base / name
    return p if p.exists() else Path(__file__).parent / name


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" or n >= 10 else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.0f} GB"


# --------------------------------------------------------------- widgets


class ThemeButton(QAbstractButton):
    """Round icon button cycling System -> Light -> Dark."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "system"
        self.palette_ = T.LIGHT
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette_
        if self._hover:
            p.setBrush(QColor(pal["fill"]))
            p.setPen(Qt.NoPen)
            p.drawEllipse(self.rect())

        c = QColor(pal["label2"] if self.mode == "system" else pal["blue"])
        cx, cy, r = 17, 17, 6.0
        p.setPen(QPen(c, 1.8, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)

        if self.mode == "dark":
            path = QPainterPath()
            path.addEllipse(QRectF(cx - r - 1, cy - r, 2 * r, 2 * r))
            cut = QPainterPath()
            cut.addEllipse(QRectF(cx - r + 3.0, cy - r - 2.4, 2 * r, 2 * r))
            p.setBrush(QBrush(c))
            p.setPen(Qt.NoPen)
            p.drawPath(path.subtracted(cut))
        else:
            p.drawEllipse(QRectF(cx - r + 2.2, cy - r + 2.2, 2 * (r - 2.2), 2 * (r - 2.2)))
            if self.mode == "light":
                import math
                for i in range(8):
                    a = math.radians(i * 45)
                    p.drawLine(QPoint(int(cx + math.cos(a) * 6.6), int(cy + math.sin(a) * 6.6)),
                               QPoint(int(cx + math.cos(a) * 8.6), int(cy + math.sin(a) * 8.6)))
            else:  # system: half-filled dial
                p.setBrush(QBrush(c))
                p.setPen(Qt.NoPen)
                path = QPainterPath()
                path.moveTo(cx, cy - (r - 2.2))
                path.arcTo(QRectF(cx - r + 2.2, cy - r + 2.2, 2 * (r - 2.2), 2 * (r - 2.2)), 90, -180)
                path.closeSubpath()
                p.drawPath(path)


class DropZone(QFrame):
    filesDropped = Signal(list)
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.palette_ = T.LIGHT
        self.active = False
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(200)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(6)

        self.glyph = QLabel()
        self.glyph.setAlignment(Qt.AlignCenter)
        self.glyph.setFixedHeight(64)
        self.head = QLabel("Drop files here")
        self.head.setObjectName("title")
        self.head.setAlignment(Qt.AlignCenter)
        self.sub = QLabel("or click to choose files")
        self.sub.setObjectName("secondary")
        self.sub.setAlignment(Qt.AlignCenter)
        self.note = QLabel("Images · Word · Excel · PowerPoint · PDF · Text")
        self.note.setObjectName("tertiary")
        self.note.setAlignment(Qt.AlignCenter)

        lay.addWidget(self.glyph)
        lay.addSpacing(2)
        lay.addWidget(self.head)
        lay.addWidget(self.sub)
        lay.addSpacing(10)
        lay.addWidget(self.note)

    def set_palette(self, pal):
        self.palette_ = pal
        self.glyph.setPixmap(self._glyph_pixmap(pal))
        self.update()

    def _glyph_pixmap(self, pal) -> QPixmap:
        dpr = self.devicePixelRatioF() or 1.0
        size = 56
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(pal["blue"])
        p.setPen(QPen(c, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        page = QPainterPath()
        page.moveTo(12, 7)
        page.lineTo(32, 7)
        page.lineTo(43, 18)
        page.lineTo(43, 47)
        page.lineTo(12, 47)
        page.closeSubpath()
        p.drawPath(page)
        fold = QPainterPath()
        fold.moveTo(32, 7)
        fold.lineTo(32, 18)
        fold.lineTo(43, 18)
        p.drawPath(fold)
        p.drawEllipse(QRectF(18, 24, 5, 5))
        scene = QPainterPath()
        scene.moveTo(17, 41)
        scene.lineTo(23, 34)
        scene.lineTo(28, 38)
        scene.lineTo(33, 31)
        scene.lineTo(39, 41)
        p.drawPath(scene)
        p.end()
        return pm

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette_
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        p.setBrush(QColor(pal["card"]) if not self.active else QColor(pal["fill"]))
        pen = QPen(QColor(pal["blue"] if self.active else pal["separator"]),
                   2.0 if self.active else 1.6)
        pen.setStyle(Qt.CustomDashLine)
        pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.drawRoundedRect(r, 16, 16)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.active = True
            self.update()

    def dragLeaveEvent(self, e):
        self.active = False
        self.update()

    def dropEvent(self, e):
        self.active = False
        self.update()
        self.filesDropped.emit([u.toLocalFile() for u in e.mimeData().urls()])

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.clicked.emit()


class Progress(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.palette_ = T.LIGHT
        self._v = 0.0
        self.setFixedHeight(6)

    def set_value(self, v: float):
        self._v = max(0.0, min(1.0, v))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette_
        r = QRectF(0, 1, self.width(), 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(pal["fill"]))
        p.drawRoundedRect(r, 2, 2)
        if self._v > 0:
            p.setBrush(QColor(pal["blue"]))
            p.drawRoundedRect(QRectF(0, 1, self.width() * self._v, 4), 2, 2)


class Badge(QWidget):
    """Small status glyph: pending dot, green tick, red cross."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.palette_ = T.LIGHT
        self.state = "idle"
        self.setFixedSize(22, 22)

    def set_state(self, s):
        self.state = s
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette_
        c = {"idle": QColor(pal["label3"]), "busy": QColor(pal["blue"]),
             "done": QColor(pal["green"]), "error": QColor(pal["red"])}[self.state]
        if self.state == "idle":
            p.setPen(QPen(c, 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(4, 4, 14, 14))
            return
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(2, 2, 18, 18))
        p.setPen(QPen(QColor("#FFFFFF"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.state == "done":
            path = QPainterPath()
            path.moveTo(6.6, 11.2)
            path.lineTo(9.6, 14.2)
            path.lineTo(15.4, 8.0)
            p.drawPath(path)
        elif self.state == "error":
            p.drawLine(QPoint(7, 7), QPoint(15, 15))
            p.drawLine(QPoint(15, 7), QPoint(7, 15))
        else:
            p.setBrush(QColor("#FFFFFF"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QRectF(8.5, 8.5, 5, 5))


class Switch(QAbstractButton):
    """iOS toggle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.palette_ = T.LIGHT
        self._knob = 0.0
        self.setCheckable(True)
        self.setFixedSize(46, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._slide)

    def _get_knob(self) -> float:
        return self._knob

    def _set_knob(self, v: float):
        self._knob = v
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def _slide(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(self._knob)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on: bool):
        super().setChecked(on)
        self._knob = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette_
        track = QColor(pal["green"]) if self._knob > 0.5 else QColor(pal["fill"])
        if 0.0 < self._knob < 1.0:
            a, b = QColor(pal["fill"]), QColor(pal["green"])
            track = QColor(
                int(a.red() + (b.red() - a.red()) * self._knob),
                int(a.green() + (b.green() - a.green()) * self._knob),
                int(a.blue() + (b.blue() - a.blue()) * self._knob))
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 2, 46, 24), 12, 12)
        x = 3 + self._knob * 20
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 5, 18, 18))


class OptionRow(QFrame):
    def __init__(self, title: str, sub: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(54)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 6, 12, 6)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(title)
        self.title.setObjectName("rowTitle")
        self.sub = QLabel(sub)
        self.sub.setObjectName("rowSub")
        col.addWidget(self.title)
        col.addWidget(self.sub)
        lay.addLayout(col, 1)
        self.switch = Switch()
        lay.addWidget(self.switch, 0, Qt.AlignVCenter)


class FileRow(QFrame):
    def __init__(self, path: Path, palette: dict, parent=None):
        super().__init__(parent)
        self.path = path
        self.result: dict | None = None
        self.setFixedHeight(60)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(12)

        self.thumb = QLabel()
        self.thumb.setFixedSize(44, 44)
        lay.addWidget(self.thumb)

        col = QVBoxLayout()
        col.setSpacing(2)
        col.setContentsMargins(0, 0, 0, 0)
        self.name = QLabel(path.name)
        self.name.setObjectName("rowTitle")
        self.sub = QLabel(self._size_text())
        self.sub.setObjectName("rowSub")
        col.addWidget(self.name)
        col.addWidget(self.sub)
        lay.addLayout(col, 1)

        self.badge = Badge()
        lay.addWidget(self.badge)
        self.set_palette(palette)

    def _size_text(self) -> str:
        try:
            return human(self.path.stat().st_size)
        except OSError:
            return ""

    def set_palette(self, pal):
        self.badge.palette_ = pal
        self.badge.update()
        self.thumb.setPixmap(self._thumb(pal))
        if self.result:
            self.apply_result(self.result, pal)

    def _thumb(self, pal) -> QPixmap:
        dpr = self.devicePixelRatioF() or 1.0
        side = 44
        out = QPixmap(int(side * dpr), int(side * dpr))
        out.setDevicePixelRatio(dpr)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, side, side), 10, 10)
        p.setClipPath(clip)
        p.fillRect(QRectF(0, 0, side, side), QColor(pal["fill"]))

        img = None
        try:
            reader = QImageReader(str(self.path))
            reader.setAutoTransform(True)
            sz = reader.size()
            if sz.isValid() and sz.width() > 0 and sz.height() > 0:
                scale = max(side * dpr / sz.width(), side * dpr / sz.height())
                reader.setScaledSize(QSize(max(1, int(sz.width() * scale)),
                                           max(1, int(sz.height() * scale))))
            img = reader.read()
        except Exception:
            img = None

        if img is not None and not img.isNull():
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(dpr)
            w = pm.width() / dpr
            h = pm.height() / dpr
            p.drawPixmap(QRectF((side - w) / 2, (side - h) / 2, w, h), pm,
                         QRectF(0, 0, pm.width(), pm.height()))
        else:
            p.setPen(QPen(QColor(pal["blue"]), 1.5))
            page = QPainterPath()
            page.moveTo(13, 8)
            page.lineTo(25, 8)
            page.lineTo(31, 14)
            page.lineTo(31, 36)
            page.lineTo(13, 36)
            page.closeSubpath()
            p.drawPath(page)
            p.drawLine(QPoint(25, 8), QPoint(25, 14))
            p.drawLine(QPoint(25, 14), QPoint(31, 14))
            label = self.path.suffix.lstrip(".").upper()[:4]
            f = QFont()
            f.setPointSizeF(6.0 if len(label) > 3 else 7.0)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(11, 20, 22, 12), Qt.AlignCenter, label)
        p.end()
        return out

    def apply_result(self, res: dict, pal: dict):
        self.result = res
        if not res.get("ok"):
            self.badge.set_state("error")
            self.sub.setText(res.get("error", "Failed")[:70])
            self.sub.setStyleSheet(f"color:{pal['red']};")
            return
        self.badge.set_state("done")
        kinds = list(dict.fromkeys(k for k in res.get("kinds", []) if k))
        bits = []
        if kinds:
            text = " · ".join(kinds[:3])
            if len(kinds) > 3:
                text += f" +{len(kinds) - 3}"
            bits.append(text)
            tags = res.get("tags", 0)
            unit = res.get("unit", "tags")
            if tags:
                bits.append(f"{tags} {unit if tags != 1 else unit.rstrip('s')}")
        else:
            bits.append("No metadata found")
        if res.get("marks"):
            bits.append(f"{res['marks']} hidden")
        if res.get("saved"):
            bits.append(f"−{human(res['saved'])}")
        self.sub.setText("  ·  ".join(bits))
        colour = pal["green"] if kinds else pal["label2"]
        self.sub.setStyleSheet(f"color:{colour};")


# --------------------------------------------------------------- worker


class Worker(QObject):
    one = Signal(int, dict)
    done = Signal()

    def __init__(self, jobs, opts):
        super().__init__()
        self.jobs = jobs
        self.opts = opts
        self._stop = False

    @Slot()
    def run(self):
        for i, (src, dst) in enumerate(self.jobs):
            if self._stop:
                break
            self.one.emit(i, scrub.scrub_file(src, dst, self.opts))
        self.done.emit()


# --------------------------------------------------------------- window


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG, APP_NAME)
        self.mode = self.settings.value("theme", "system")
        self.out_mode = self.settings.value("out_mode", "sub")
        self.watermark = self.settings.value("watermark", True, type=bool)
        self.typography = self.settings.value("typography", False, type=bool)
        self.out_dir = self.settings.value("out_dir", "")
        self.rows: list[FileRow] = []
        self.thread: QThread | None = None
        self.last_dir: Path | None = None

        self.setObjectName("root")
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(540, 700)
        self.setMinimumSize(470, 580)
        ico = resource("icon.ico")
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        self._build()
        self.apply_theme()

    # ---------------------------------------------------------- layout
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 18)
        root.setSpacing(14)

        # header
        hdr = QWidget()
        hdr.setFixedHeight(58)
        head = QHBoxLayout(hdr)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.setContentsMargins(0, 0, 0, 0)
        t = QLabel(APP_NAME)
        t.setObjectName("largeTitle")
        t.setFixedHeight(34)
        st = QLabel("Erase metadata from images and documents")
        st.setObjectName("secondary")
        st.setFixedHeight(20)
        titles.addWidget(t)
        titles.addWidget(st)
        head.addLayout(titles, 1)
        self.theme_btn = ThemeButton()
        self.theme_btn.mode = self.mode
        self.theme_btn.clicked.connect(self.cycle_theme)
        head.addWidget(self.theme_btn, 0, Qt.AlignVCenter)
        root.addWidget(hdr)

        # drop zone
        self.drop = DropZone()
        self.drop.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.drop.filesDropped.connect(self.add_paths)
        self.drop.clicked.connect(self.browse)
        root.addWidget(self.drop)

        # list header
        self.list_head = QWidget()
        lh = QHBoxLayout(self.list_head)
        lh.setContentsMargins(4, 0, 4, 0)
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("secondary")
        self.add_btn = QPushButton("Add more")
        self.add_btn.setObjectName("link")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.clicked.connect(self.browse)
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setObjectName("link")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear)
        lh.addWidget(self.count_lbl, 1)
        lh.addWidget(self.add_btn)
        lh.addWidget(self.clear_btn)
        self.list_head.hide()
        root.addWidget(self.list_head)

        # scrolling card of rows
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(0, 0, 0, 0)
        hv.setSpacing(0)
        self.card = QFrame()
        self.card.setObjectName("card")
        self.card_lay = QVBoxLayout(self.card)
        self.card_lay.setContentsMargins(0, 0, 0, 0)
        self.card_lay.setSpacing(0)
        hv.addWidget(self.card)
        hv.addStretch(1)
        self.scroll.setWidget(holder)
        self.scroll.hide()
        root.addWidget(self.scroll, 1)

        # text options (shown when the queue holds text-bearing files)
        self.opts_card = QFrame()
        self.opts_card.setObjectName("card")
        ov = QVBoxLayout(self.opts_card)
        ov.setContentsMargins(0, 0, 0, 0)
        ov.setSpacing(0)
        self.opt_mark = OptionRow(
            "Erase hidden text markers",
            "Zero-width, bidi and tag characters, odd spacing")
        osep = QFrame()
        osep.setObjectName("sep")
        osep.setFixedHeight(1)
        self.opt_typo = OptionRow(
            "Normalise typography",
            "Curly quotes, dashes and ellipses to plain ASCII")
        ov.addWidget(self.opt_mark)
        ov.addWidget(osep)
        ov.addWidget(self.opt_typo)
        self.opt_mark.switch.setChecked(self.watermark)
        self.opt_typo.switch.setChecked(self.typography)
        self.opt_mark.switch.toggled.connect(
            lambda v: self.settings.setValue("watermark", v))
        self.opt_typo.switch.toggled.connect(
            lambda v: self.settings.setValue("typography", v))
        self.opts_card.hide()
        root.addWidget(self.opts_card)

        # footer
        self.progress = Progress()
        self.progress.hide()
        root.addWidget(self.progress)

        foot = QHBoxLayout()
        foot.setSpacing(10)
        self.out_btn = QPushButton()
        self.out_btn.setObjectName("link")
        self.out_btn.setCursor(Qt.PointingHandCursor)
        self.out_btn.clicked.connect(self.output_menu)
        foot.addWidget(self.out_btn, 1)
        self.status = QLabel("")
        self.status.setObjectName("secondary")
        foot.addWidget(self.status)
        root.addLayout(foot)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.open_btn = QPushButton("Show in Explorer")
        self.open_btn.setObjectName("secondaryBtn")
        self.open_btn.setFixedHeight(46)
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self.reveal)
        self.open_btn.hide()
        self.go = QPushButton("Clean Images")
        self.go.setObjectName("primary")
        self.go.setFixedHeight(46)
        self.go.setCursor(Qt.PointingHandCursor)
        self.go.setEnabled(False)
        self.go.clicked.connect(self.start)
        btns.addWidget(self.open_btn)
        btns.addWidget(self.go, 1)
        root.addLayout(btns)

        self.refresh_out_btn()

    # ---------------------------------------------------------- theme
    def palette_now(self) -> dict:
        dark = T.system_is_dark() if self.mode == "system" else self.mode == "dark"
        return T.DARK if dark else T.LIGHT

    def cycle_theme(self):
        self.mode = {"system": "light", "light": "dark", "dark": "system"}[self.mode]
        self.settings.setValue("theme", self.mode)
        self.theme_btn.mode = self.mode
        self.apply_theme()

    def apply_theme(self):
        pal = self.palette_now()
        self.pal = pal
        self.setStyleSheet(T.stylesheet(pal))
        self.theme_btn.palette_ = pal
        self.theme_btn.setToolTip(
            {"system": "Appearance: Follow Windows", "light": "Appearance: Light",
             "dark": "Appearance: Dark"}[self.mode])
        self.theme_btn.update()
        self.drop.set_palette(pal)
        self.progress.palette_ = pal
        self.progress.update()
        for r in self.rows:
            r.set_palette(pal)
        for s in self.findChildren(QFrame, "sep"):
            s.setStyleSheet(f"background:{pal['separator']};")
        for sw in self.findChildren(Switch):
            sw.palette_ = pal
            sw.update()
        T.apply_titlebar(int(self.winId()), pal is T.DARK)

    def showEvent(self, e):
        super().showEvent(e)
        T.apply_titlebar(int(self.winId()), self.palette_now() is T.DARK)

    # ---------------------------------------------------------- files
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls()])

    def browse(self):
        def pat(exts):
            return " ".join("*" + x for x in sorted(exts))

        filters = ";;".join((
            f"All supported ({pat(scrub.SUPPORTED)})",
            f"Images ({pat(scrub.IMAGES)})",
            f"Documents ({pat(scrub.DOCS - scrub.PLAIN_TEXT)})",
            f"Text ({pat(scrub.PLAIN_TEXT)})",
            "All files (*)"))
        files, _ = QFileDialog.getOpenFileNames(
            self, "Choose files", str(Path.home()), filters)
        if files:
            self.add_paths(files)

    def add_paths(self, paths):
        found: list[Path] = []
        for raw in paths:
            p = Path(raw)
            if p.is_dir():
                for f in sorted(p.rglob("*")):
                    if f.is_file() and f.suffix.lower() in scrub.SUPPORTED:
                        found.append(f)
            elif p.is_file() and p.suffix.lower() in scrub.SUPPORTED:
                found.append(p)

        have = {r.path for r in self.rows}
        new = [f for f in found if f not in have]
        if not new:
            if found:
                self.status.setText("Already added")
            elif paths:
                self.status.setText("No supported files found")
            return

        if self.rows and any(r.result for r in self.rows):
            self.clear()

        for f in new:
            row = FileRow(f, self.pal)
            if self.card_lay.count():
                sep = QFrame()
                sep.setObjectName("sep")
                sep.setFixedHeight(1)
                sep.setContentsMargins(0, 0, 0, 0)
                sep.setStyleSheet(f"background:{self.pal['separator']};")
                self.card_lay.addWidget(sep)
            self.card_lay.addWidget(row)
            self.rows.append(row)
        self.sync()

    def clear(self):
        while self.card_lay.count():
            item = self.card_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.rows.clear()
        self.open_btn.hide()
        self.status.setText("")
        self.progress.hide()
        self.progress.set_value(0)
        self.sync()

    def sync(self):
        n = len(self.rows)
        self.drop.setVisible(n == 0)
        self.scroll.setVisible(n > 0)
        self.list_head.setVisible(n > 0)
        self.count_lbl.setText(f"{n} file{'s' if n != 1 else ''}")
        self.opts_card.setVisible(
            any(r.path.suffix.lower() in scrub.TEXTUAL for r in self.rows))
        self.go.setEnabled(n > 0)
        self.go.setText("Clean File" if n == 1 else f"Clean {n} Files" if n else "Clean Files")

    # ---------------------------------------------------------- output
    def refresh_out_btn(self):
        if self.out_mode == "custom" and self.out_dir:
            name = Path(self.out_dir).name or self.out_dir
            self.out_btn.setText(f"Save to:  {name}  ⌄")
            self.out_btn.setToolTip(self.out_dir)
        else:
            self.out_btn.setText("Save to:  “Cleaned” subfolder  ⌄")
            self.out_btn.setToolTip("A Cleaned folder next to each original")

    def output_menu(self):
        m = QMenu(self)
        a1 = QAction("“Cleaned” subfolder (next to originals)", m, checkable=True)
        a1.setChecked(self.out_mode == "sub")
        a2 = QAction("Choose a folder…", m, checkable=True)
        a2.setChecked(self.out_mode == "custom")
        m.addAction(a1)
        m.addAction(a2)
        chosen = m.exec(self.out_btn.mapToGlobal(QPoint(0, self.out_btn.height() + 4)))
        if chosen is a1:
            self.out_mode = "sub"
        elif chosen is a2:
            d = QFileDialog.getExistingDirectory(self, "Choose output folder",
                                                 self.out_dir or str(Path.home()))
            if d:
                self.out_mode, self.out_dir = "custom", d
        self.settings.setValue("out_mode", self.out_mode)
        self.settings.setValue("out_dir", self.out_dir)
        self.refresh_out_btn()

    def dest_for(self, src: Path) -> Path:
        base = Path(self.out_dir) if self.out_mode == "custom" and self.out_dir \
            else src.parent / "Cleaned"
        return scrub.unique_path(base / src.name)

    # ---------------------------------------------------------- run
    def start(self):
        if self.thread:
            return
        jobs = []
        for r in self.rows:
            r.badge.set_state("busy")
            r.result = None
            r.sub.setStyleSheet("")
            jobs.append((r.path, self.dest_for(r.path)))
        self.last_dir = jobs[0][1].parent

        self.go.setEnabled(False)
        self.go.setText("Cleaning…")
        self.add_btn.setEnabled(False)
        self.clear_btn.setEnabled(False)
        self.out_btn.setEnabled(False)
        self.opts_card.setEnabled(False)
        self.open_btn.hide()
        self.progress.set_value(0)
        self.progress.show()
        self.status.setText(f"0 of {len(jobs)}")

        self.total = len(jobs)
        self.done_n = 0
        self.thread = QThread(self)
        self.worker = Worker(jobs, {
            "watermark": self.opt_mark.switch.isChecked(),
            "typography": self.opt_typo.switch.isChecked()})
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.one.connect(self.on_one)
        self.worker.done.connect(self.on_done)
        self.thread.start()

    @Slot(int, dict)
    def on_one(self, idx: int, res: dict):
        self.done_n += 1
        if 0 <= idx < len(self.rows):
            self.rows[idx].apply_result(res, self.pal)
        self.progress.set_value(self.done_n / max(1, self.total))
        self.status.setText(f"{self.done_n} of {self.total}")

    @Slot()
    def on_done(self):
        self.thread.quit()
        self.thread.wait()
        self.thread.deleteLater()
        self.thread = None

        ok = [r for r in self.rows if r.result and r.result.get("ok")]
        bad = len(self.rows) - len(ok)
        stripped = sum(1 for r in ok if r.result.get("kinds"))
        marks = sum(r.result.get("marks", 0) for r in ok)
        saved = sum(r.result.get("saved", 0) for r in ok)

        self.progress.hide()
        self.go.setEnabled(True)
        self.add_btn.setEnabled(True)
        self.clear_btn.setEnabled(True)
        self.out_btn.setEnabled(True)
        self.opts_card.setEnabled(True)
        self.go.setText("Clean Again")
        self.open_btn.show()

        msg = f"Cleaned {len(ok)} · metadata found in {stripped}"
        if marks:
            msg += f" · {marks} hidden markers"
        if saved:
            msg += f" · {human(saved)} saved"
        if bad:
            msg += f" · {bad} failed"
        self.status.setText(msg)

    def reveal(self):
        target = self.last_dir
        if target and Path(target).exists():
            os.startfile(str(target))  # noqa: S606

    def closeEvent(self, e):
        if self.thread:
            self.worker._stop = True
            self.thread.quit()
            self.thread.wait(3000)
        super().closeEvent(e)


# --------------------------------------------------------------- uninstall


def run_uninstall() -> int:
    app = QApplication(sys.argv)
    dark = T.system_is_dark()
    pal = T.DARK if dark else T.LIGHT
    box = QMessageBox()
    box.setStyleSheet(T.stylesheet(pal) + f"QMessageBox{{background:{pal['bg']};}}")
    box.setWindowTitle(f"Uninstall {APP_NAME}")
    box.setText(f"Remove {APP_NAME} from this PC?")
    box.setInformativeText("Your cleaned files are not affected.")
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    if box.exec() != QMessageBox.Yes:
        return 0

    root = Path(sys.executable).parent
    import winreg

    for path in (
        Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs" / f"{APP_NAME}.lnk",
        Path(os.environ["USERPROFILE"]) / "Desktop" / f"{APP_NAME}.lnk",
    ):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        winreg.DeleteKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Uninstall\\" + APP_NAME)
    except OSError:
        pass

    ps = (f"Start-Sleep -Seconds 2; Remove-Item -LiteralPath '{root}' "
          f"-Recurse -Force -ErrorAction SilentlyContinue")
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                     creationflags=0x00000008 | 0x08000000)
    return 0


def main() -> int:
    if "--uninstall" in sys.argv:
        return run_uninstall()

    QApplication.setAttribute(Qt.AA_DontCreateNativeWidgetSiblings, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName(ORG)
    ico = resource("icon.ico")
    if ico.exists():
        app.setWindowIcon(QIcon(str(ico)))

    win = Main()
    win.show()

    files = [a for a in sys.argv[1:] if not a.startswith("-")]
    if files:
        win.add_paths(files)

    # follow Windows appearance changes while in System mode
    timer = QTimer(win)
    timer.setInterval(2500)
    state = {"dark": T.system_is_dark()}

    def poll():
        if win.mode != "system":
            return
        now = T.system_is_dark()
        if now != state["dark"]:
            state["dark"] = now
            win.apply_theme()

    timer.timeout.connect(poll)
    timer.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
