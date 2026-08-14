"""MetaMage installer - single file, no admin rights, no dependencies."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import winreg
import zipfile
from pathlib import Path

APP = "MetaMage"
VERSION = "1.0.0"
PUBLISHER = "MetaMage"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\MetaMage"

LIGHT = dict(bg="#F2F2F7", card="#FFFFFF", label="#000000", label2="#6C6C70",
             blue="#007AFF", sep="#D8D8DC", fill="#E9E9EF")
DARK = dict(bg="#1C1C1E", card="#2C2C2E", label="#FFFFFF", label2="#98989F",
            blue="#0A84FF", sep="#38383A", fill="#3A3A3C")


def res(name: str) -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


def target_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / APP


def system_dark() -> bool:
    try:
        k = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        v, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        winreg.CloseKey(k)
        return v == 0
    except OSError:
        return False


def dark_titlebar(root) -> None:
    import ctypes

    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), ctypes.c_int(attr),
                ctypes.byref(val), ctypes.sizeof(val)
            ) == 0:
                break
        root.withdraw()
        root.deiconify()
    except Exception:
        pass


def ps(script: str) -> None:
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                   creationflags=0x08000000, check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def shortcut(link: Path, target: Path, icon: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{link}');"
       f"$s.TargetPath='{target}';$s.WorkingDirectory='{target.parent}';"
       f"$s.IconLocation='{icon}';$s.Description='Erase metadata from images';$s.Save()")


def folder_size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def install(desktop: bool, report=lambda s, f: None) -> Path:
    dest = target_dir()
    report("Closing any running copy…", 0.05)
    ps(f"Get-Process {APP} -ErrorAction SilentlyContinue | Stop-Process -Force")

    if dest.exists():
        report("Removing previous version…", 0.12)
        for _ in range(5):
            try:
                shutil.rmtree(dest)
                break
            except OSError:
                import time
                time.sleep(0.6)

    report("Copying files…", 0.2)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(res("payload.zip")) as z:
        names = z.namelist()
        for i, n in enumerate(names):
            z.extract(n, dest)
            if i % 25 == 0:
                report("Copying files…", 0.2 + 0.65 * (i / max(1, len(names))))

    exe = dest / f"{APP}.exe"
    icon = dest / "icon.ico"
    report("Creating shortcuts…", 0.9)
    start = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs" / f"{APP}.lnk"
    shortcut(start, exe, icon if icon.exists() else exe)
    if desktop:
        shortcut(Path(os.environ["USERPROFILE"]) / "Desktop" / f"{APP}.lnk", exe,
                 icon if icon.exists() else exe)

    report("Registering…", 0.96)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP)
        winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
        winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
        winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, str(exe))
        winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, str(dest))
        winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{exe}" --uninstall')
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, folder_size(dest) // 1024)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    report("Done", 1.0)
    return exe


# ------------------------------------------------------------------ GUI


def gui() -> int:
    import tkinter as tk
    from tkinter import font as tkfont

    dark = system_dark()
    C = DARK if dark else LIGHT
    root = tk.Tk()
    root.title(f"Install {APP}")
    root.configure(bg=C["bg"])
    root.resizable(False, False)
    w, h = 420, 430
    root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}"
                  f"+{(root.winfo_screenheight() - h) // 3}")
    try:
        root.iconbitmap(str(res("icon.ico")))
    except Exception:
        pass

    f_title = tkfont.Font(family="Segoe UI", size=17, weight="bold")
    f_body = tkfont.Font(family="Segoe UI", size=10)
    f_small = tkfont.Font(family="Segoe UI", size=8)
    f_btn = tkfont.Font(family="Segoe UI", size=11, weight="bold")

    try:
        logo = tk.PhotoImage(file=str(res("icon_96.png")))
        tk.Label(root, image=logo, bg=C["bg"], borderwidth=0).pack(pady=(34, 14))
        root._logo = logo
    except Exception:
        tk.Label(root, text="", bg=C["bg"]).pack(pady=20)

    tk.Label(root, text=APP, font=f_title, bg=C["bg"], fg=C["label"]).pack()
    tk.Label(root, text=f"Version {VERSION}   ·   Erase metadata from images",
             font=f_body, bg=C["bg"], fg=C["label2"]).pack(pady=(4, 0))

    card = tk.Frame(root, bg=C["card"], highlightthickness=1,
                    highlightbackground=C["sep"])
    card.pack(fill="x", padx=28, pady=(22, 0))
    tk.Label(card, text="Install location", font=f_small, bg=C["card"],
             fg=C["label2"]).pack(anchor="w", padx=14, pady=(10, 0))
    tk.Label(card, text=str(target_dir()), font=f_body, bg=C["card"], fg=C["label"],
             wraplength=330, justify="left").pack(anchor="w", padx=14, pady=(0, 10))

    desktop = tk.BooleanVar(value=True)
    tk.Checkbutton(root, text="Create a desktop shortcut", variable=desktop,
                   font=f_body, bg=C["bg"], fg=C["label"], activebackground=C["bg"],
                   activeforeground=C["label"], selectcolor=C["fill"],
                   borderwidth=0, highlightthickness=0).pack(anchor="w", padx=30, pady=(12, 0))

    status = tk.Label(root, text="No administrator rights needed.", font=f_small,
                      bg=C["bg"], fg=C["label2"])
    status.pack(pady=(14, 6))

    bar_bg = tk.Frame(root, bg=C["fill"], height=4, width=364)
    bar_bg.pack(padx=28)
    bar_bg.pack_propagate(False)
    bar = tk.Frame(bar_bg, bg=C["blue"], height=4)

    btn = tk.Button(root, text="Install", font=f_btn, bg=C["blue"], fg="#FFFFFF",
                    activebackground=C["blue"], activeforeground="#FFFFFF",
                    relief="flat", borderwidth=0, cursor="hand2", height=2)
    btn.pack(fill="x", padx=28, pady=(16, 0))

    state = {"done": False, "exe": None, "err": None}

    def report(msg, frac):
        root.after(0, lambda: (status.config(text=msg),
                               bar.place(x=0, y=0, relheight=1,
                                         width=max(1, int(364 * frac)))))

    def finish():
        if state["err"]:
            status.config(text=state["err"][:90], fg="#FF3B30")
            btn.config(text="Close", state="normal", bg=C["fill"], fg=C["label"],
                       command=root.destroy)
            return
        status.config(text=f"{APP} is installed.", fg=C["label2"])
        btn.config(text=f"Launch {APP}", state="normal", command=launch)

    def launch():
        if state["exe"]:
            subprocess.Popen([str(state["exe"])], cwd=str(Path(state["exe"]).parent))
        root.destroy()

    def work():
        try:
            state["exe"] = install(desktop.get(), report)
        except Exception as exc:                              # noqa: BLE001
            state["err"] = f"{type(exc).__name__}: {exc}"
        root.after(0, finish)

    def go():
        btn.config(state="disabled", text="Installing…", bg=C["fill"], fg=C["label2"])
        threading.Thread(target=work, daemon=True).start()

    btn.config(command=go)
    if dark:
        dark_titlebar(root)
    root.mainloop()
    return 0


def main() -> int:
    if "--silent" in sys.argv or "/S" in sys.argv:
        exe = install("--no-desktop" not in sys.argv)
        print(exe)
        return 0
    return gui()


if __name__ == "__main__":
    sys.exit(main())
