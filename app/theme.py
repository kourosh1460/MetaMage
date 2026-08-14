"""iOS-flavoured palette + stylesheet for the Windows build."""

from __future__ import annotations

import ctypes
import sys

LIGHT = {
    "bg": "#F2F2F7",
    "card": "#FFFFFF",
    "card_alt": "#FFFFFF",
    "fill": "#E9E9EF",
    "label": "#000000",
    "label2": "#6C6C70",
    "label3": "#A1A1A6",
    "separator": "#D8D8DC",
    "blue": "#007AFF",
    "blue_hi": "#0A6FE0",
    "green": "#34C759",
    "red": "#FF3B30",
    "orange": "#FF9500",
    "shadow": "rgba(0,0,0,0.06)",
    "dark_titlebar": 0,
}

DARK = {
    "bg": "#000000",
    "card": "#1C1C1E",
    "card_alt": "#2C2C2E",
    "fill": "#2C2C2E",
    "label": "#FFFFFF",
    "label2": "#98989F",
    "label3": "#6C6C70",
    "separator": "#38383A",
    "blue": "#0A84FF",
    "blue_hi": "#3D9BFF",
    "green": "#30D158",
    "red": "#FF453A",
    "orange": "#FF9F0A",
    "shadow": "rgba(0,0,0,0.45)",
    "dark_titlebar": 1,
}


def system_is_dark() -> bool:
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return value == 0
    except Exception:
        return False


def apply_titlebar(hwnd: int, dark: bool) -> None:
    """Match the native title bar to the app theme (Win10 1809+)."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), ctypes.c_int(attr),
                ctypes.byref(value), ctypes.sizeof(value)
            ) == 0:
                break
    except Exception:
        pass


def stylesheet(p: dict) -> str:
    return f"""
* {{
    font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
    color: {p['label']};
}}
QWidget#root {{ background: {p['bg']}; }}

QLabel#title       {{ font-size: 17px; font-weight: 600; letter-spacing: .2px; }}
QLabel#largeTitle  {{ font-size: 26px; font-weight: 700; letter-spacing: -.4px; }}
QLabel#body        {{ font-size: 14px; }}
QLabel#secondary   {{ font-size: 13px; color: {p['label2']}; }}
QLabel#tertiary    {{ font-size: 12px; color: {p['label3']}; }}
QLabel#rowTitle    {{ font-size: 14px; font-weight: 500; }}
QLabel#rowSub      {{ font-size: 12px; color: {p['label2']}; }}
QLabel#ok          {{ font-size: 12px; color: {p['green']}; font-weight: 600; }}
QLabel#warn        {{ font-size: 12px; color: {p['red']}; font-weight: 600; }}

QFrame#card {{
    background: {p['card']};
    border: 1px solid {p['separator']};
    border-radius: 14px;
}}
QFrame#sep {{ background: {p['separator']}; border: none; }}

QPushButton#primary {{
    background: {p['blue']};
    color: #FFFFFF;
    border: none;
    border-radius: 13px;
    font-size: 15px;
    font-weight: 600;
    padding: 0 18px;
}}
QPushButton#primary:hover:!disabled  {{ background: {p['blue_hi']}; }}
QPushButton#primary:pressed          {{ background: {p['blue_hi']}; }}
QPushButton#primary:disabled         {{ background: {p['fill']}; color: {p['label3']}; }}

QPushButton#secondaryBtn {{
    background: {p['fill']};
    border: none;
    border-radius: 13px;
    font-size: 15px;
    font-weight: 600;
    padding: 0 18px;
}}
QPushButton#secondaryBtn:hover {{ background: {p['separator']}; }}

QPushButton#link {{
    background: transparent;
    border: none;
    color: {p['blue']};
    font-size: 13px;
    font-weight: 500;
    padding: 4px 6px;
    text-align: left;
}}
QPushButton#link:hover {{ color: {p['blue_hi']}; }}

QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px 4px 0; }}
QScrollBar::handle:vertical {{
    background: {p['label3']}; border-radius: 4px; min-height: 32px;
}}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; border: none; height: 0; width: 0;
}}

QMenu {{
    background: {p['card']};
    border: 1px solid {p['separator']};
    border-radius: 10px;
    padding: 6px;
    font-size: 13px;
}}
QMenu::item {{ padding: 7px 16px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p['blue']}; color: #FFFFFF; }}

QToolTip {{
    background: {p['card']};
    color: {p['label']};
    border: 1px solid {p['separator']};
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
}}
"""
