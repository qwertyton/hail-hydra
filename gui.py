#!/usr/bin/env python3
"""GUI (Tkinter) ของ Hail Hydra — ใช้งานง่ายสำหรับคนทั่วไป

เปิดด้วย: python gui.py  หรือ hail-hydra-gui.exe
"""

from __future__ import annotations

import logging
import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import cv2
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

try:
    from PIL import Image, ImageTk
except Exception:  # Pillow ไม่มีก็ยังใช้ GUI ได้ แค่ไม่มีตัวอย่างภาพหน้าจอ
    Image = None  # type: ignore[assignment]
    ImageTk = None  # type: ignore[assignment]


def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


ROOT = _app_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot import __version__  # noqa: E402
from bot.accounts import (  # noqa: E402
    ACCOUNTS_TXT_PATH,
    Account,
    load_accounts,
    resolve_accounts_path,
    save_accounts,
)
from bot.automation import RagnarokBot  # noqa: E402
from bot.config import CONFIG_PATH, Config  # noqa: E402
from bot.device import DeviceError, MumuDevice  # noqa: E402
from bot.state import STATE_PATH, load_state  # noqa: E402
from bot.vision import Vision  # noqa: E402

log = logging.getLogger("bot.gui")

APP_TITLE = "Hail Hydra — บอท Ragnarok: The New World (MuMu)"

# ---- ธีมดำ (dark theme) ----
BG = "#1e1f22"            # พื้นหลังหน้าต่าง
SURFACE = "#26282c"       # พื้นหลังการ์ด/แท็บ
SURFACE_ALT = "#2b2d31"   # ช่องกรอก/ช่องเลือก
SURFACE_DARK = "#17181b"  # พื้นหลังช่อง log/ผลลัพธ์
BORDER = "#3a3d43"
TEXT = "#e6e6e6"
TEXT_DIM = "#9aa0a6"
TEXT_DISABLED = "#6e737b"
SELECT_BG = "#2f5d9e"
BTN_BG = "#33363b"
BTN_ACTIVE = "#3d4148"
BTN_PRESSED = "#40444b"
GREEN = "#238636"
GREEN_ACTIVE = "#2ea043"
GREEN_OFF = "#2a3b2e"
RED = "#da3633"
RED_ACTIVE = "#b62324"
RED_OFF = "#3d2a2b"

SCREEN_LABELS = {
    "": "—",
    "in_game": "อยู่ในเกม",
    "switching": "กำลังสลับบัญชี",
    "class2_done": "เปลี่ยน Class 2 (Bard) เสร็จแล้ว",
    "all_done": "ทำครบทุกบัญชีแล้ว",
    "login": "หน้า login",
    "login_submitted": "ส่งข้อมูล login แล้ว (รอเข้าเกม)",
    "class2_confirm": "ยืนยันการเปลี่ยน Class 2",
    "title": "หน้า title",
    "char_select": "หน้าเลือกตัวละคร",
}

# (key, label, kind, group)
SETTINGS_SPEC: list[tuple[str, str, str, str]] = [
    ("mumu_dir", "โฟลเดอร์ MuMu", "str", "conn"),
    ("instance", "MuMu instance", "int", "conn"),
    ("adb_port", "ADB port (เว้นว่าง = อัตโนมัติ)", "opt_int", "conn"),
    ("package", "Package เกม", "str", "conn"),
    ("server_name", "ชื่อเซิร์ฟเวอร์", "str", "game"),
    ("server_tabs", "แท็บเซิร์ฟเวอร์ (คั่นด้วย ,)", "list", "game"),
    ("match_threshold", "match_threshold (0-1]", "float", "speed"),
    ("sleep_scale", "sleep_scale (0.05-10)", "float", "speed"),
    ("delay_min", "delay_min (วินาที)", "float", "speed"),
    ("delay_max", "delay_max (วินาที)", "float", "speed"),
    ("check_interval", "check_interval (วินาที)", "float", "speed"),
    ("stuck_timeout", "stuck_timeout (วินาที, 0=ปิด)", "float", "speed"),
    ("quest_click_interval", "quest_click_interval (วินาที)", "float", "adv"),
    ("quest_click_point", "จุดคลิกแผงเควส (x, y)", "point", "adv"),
    ("dialogue_skip_point", "จุดข้ามบทสนทนา (x, y)", "point", "adv"),
    ("screenshots_max_files", "เก็บภาพหน้าจอสูงสุด (ไฟล์)", "int", "adv"),
    ("screenshots_max_age_days", "ลบภาพเก่ากว่า (วัน, 0=ไม่จำกัด)", "int", "adv"),
]
SETTINGS_SPEC_BY_KEY = {row[0]: row for row in SETTINGS_SPEC}

_RANGE_CHECKS = {
    "instance": (lambda v: v >= 0, "ต้องเป็น 0 หรือมากกว่า"),
    "adb_port": (lambda v: v is None or 1 <= v <= 65535, "ต้องอยู่ระหว่าง 1-65535 (หรือเว้นว่าง)"),
    "match_threshold": (lambda v: 0 < v <= 1, "ต้องมากกว่า 0 และไม่เกิน 1"),
    "sleep_scale": (lambda v: 0.05 <= v <= 10, "ต้องอยู่ระหว่าง 0.05-10"),
    "delay_min": (lambda v: v >= 0, "ต้องไม่ติดลบ"),
    "delay_max": (lambda v: v >= 0, "ต้องไม่ติดลบ"),
    "check_interval": (lambda v: v > 0, "ต้องมากกว่า 0"),
    "stuck_timeout": (lambda v: v >= 0, "ต้องไม่ติดลบ (0 = ปิด)"),
    "quest_click_interval": (lambda v: v > 0, "ต้องมากกว่า 0"),
    "screenshots_max_files": (lambda v: v >= 0, "ต้องไม่ติดลบ"),
    "screenshots_max_age_days": (lambda v: v >= 0, "ต้องไม่ติดลบ"),
}


# ---------------------------------------------------------------- config helpers
def values_from_config(cfg: Config) -> dict[str, str]:
    """แปลง Config -> ข้อความสำหรับช่องกรอกในแท็บตั้งค่า"""
    out: dict[str, str] = {}
    for key, _label, kind, _group in SETTINGS_SPEC:
        value = getattr(cfg, key)
        if value is None:
            out[key] = ""
        elif kind == "point":
            out[key] = ", ".join(str(v) for v in value)
        elif kind == "list":
            out[key] = ", ".join(str(v) for v in value)
        elif kind == "opt_int":
            out[key] = str(value)
        else:
            out[key] = str(value)
    return out


def _parse_setting(label: str, kind: str, raw: str):
    if kind == "str":
        if not raw:
            raise ValueError(f"{label}: ห้ามเว้นว่าง")
        return raw
    if kind == "int":
        try:
            return int(raw)
        except ValueError:
            raise ValueError(f"{label}: ต้องเป็นจำนวนเต็ม") from None
    if kind == "opt_int":
        if raw == "":
            return None
        try:
            return int(raw)
        except ValueError:
            raise ValueError(f"{label}: ต้องเป็นจำนวนเต็ม หรือเว้นว่าง") from None
    if kind == "float":
        try:
            return float(raw)
        except ValueError:
            raise ValueError(f"{label}: ต้องเป็นตัวเลข") from None
    if kind == "point":
        parts = raw.replace(",", " ").split()
        if len(parts) != 2:
            raise ValueError(f"{label}: ต้องเป็น x, y (เช่น 230, 285)")
        try:
            return [int(parts[0]), int(parts[1])]
        except ValueError:
            raise ValueError(f"{label}: x และ y ต้องเป็นจำนวนเต็ม") from None
    if kind == "list":
        parts = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]
        if not parts:
            raise ValueError(f"{label}: ต้องมีอย่างน้อย 1 ค่า")
        return parts
    raise ValueError(f"{label}: ชนิดข้อมูลไม่รู้จัก ({kind})")


def settings_from_values(values: dict[str, str], base: Config | None = None) -> Config:
    """ตรวจสอบค่าจากช่องกรอกแล้วคืน Config ใหม่ (ไม่บันทึกลงไฟล์)

    base = Config เดิมที่จะคง field อื่นไว้ (GUI ส่ง Config.load() เข้ามา)
    """
    cfg = replace(base) if base is not None else Config()
    for key, label, kind, _group in SETTINGS_SPEC:
        raw = str(values.get(key, "")).strip()
        value = _parse_setting(label, kind, raw)
        check = _RANGE_CHECKS.get(key)
        if check is not None and not check[0](value):
            raise ValueError(f"{label}: {check[1]}")
        setattr(cfg, key, value)
    if cfg.delay_max < cfg.delay_min:
        raise ValueError("delay_max ต้องมากกว่าหรือเท่ากับ delay_min")
    return cfg


# ---------------------------------------------------------------- misc helpers
class QueueLogHandler(logging.Handler):
    """ส่ง log จาก thread ไหนก็ได้เข้า queue เพื่อให้ GUI แสดงบน main thread"""

    def __init__(self, q: "queue.Queue"):
        super().__init__()
        self.q = q

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = self.format(record)
        except Exception:
            text = record.getMessage()
        try:
            self.q.put(("log", record.levelno, text))
        except Exception:
            pass


def _apply_dark_titlebar(win) -> None:
    """ขอให้ Windows วาด title bar โหมดมืด (Win10 2004+/Win11) — ไม่รองรับก็ข้ามเงียบๆ"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        win.update_idletasks()
        try:
            hwnd = int(win.wm_frame(), 16)  # เฟรมหน้าต่างของ WM (มี title bar)
        except Exception:  # noqa: BLE001
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        if not hwnd:
            return
        value = ctypes.c_int(1)
        dwmapi = ctypes.windll.dwmapi
        for attr in (20, 19):  # 20 = Windows 11 / Win10 ใหม่, 19 = build เก่า
            if dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except Exception:  # noqa: BLE001
        pass


def prune_screenshots(cfg: Config) -> int:
    """ลบภาพเก่าใน screenshots/ ตาม screenshots_max_files / screenshots_max_age_days"""
    folder = cfg.screenshots_path
    files: list[tuple[float, Path]] = []
    for p in folder.iterdir():
        if p.is_file() and p.name != ".gitkeep":
            try:
                files.append((p.stat().st_mtime, p))
            except OSError:
                pass
    files.sort(reverse=True)
    cutoff = None
    if int(cfg.screenshots_max_age_days) > 0:
        cutoff = time.time() - int(cfg.screenshots_max_age_days) * 86400
    keep = max(0, int(cfg.screenshots_max_files))
    removed = 0
    for i, (mtime, p) in enumerate(files):
        if i >= keep or (cutoff is not None and mtime < cutoff):
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    if removed:
        log.info(
            "ลบภาพหน้าจอเก่าแล้ว %d ไฟล์ (เก็บไว้ไม่เกิน %d ไฟล์ / %d วัน)",
            removed,
            keep,
            cfg.screenshots_max_age_days,
        )
    return removed


# ---------------------------------------------------------------- tool workers (background thread)
def _tool_collect_info() -> tuple[bool, str, object]:
    cfg = Config.load()
    lines = [f"โฟลเดอร์ MuMu : {cfg.mumu_path}"]
    for label, getter in (("adb.exe", lambda: cfg.adb_path), ("MuMuManager", lambda: cfg.manager_path)):
        try:
            lines.append(f"{label:<12} : {getter()}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"{label:<12} : ไม่พบ ({e})")

    dev = MumuDevice(cfg)
    try:
        rows = dev.all_instances()
    except Exception as e:  # noqa: BLE001
        rows = []
        lines.append(f"อ่านรายการ MuMu instance ไม่ได้: {e}")
    if rows:
        lines.append("")
        lines.append("MuMu instances:")
        for v in rows:
            mark = "  <-- ใช้งาน" if int(v.get("index", -1)) == int(cfg.instance) else ""
            lines.append(
                f"  #{v.get('index')} {v.get('name', '')}"
                f"  started={v.get('is_process_started')}"
                f"  android={v.get('is_android_started')}"
                f"  adb_port={v.get('adb_port') or '-'}{mark}"
            )
    try:
        devices = dev.adb_devices()
        lines.append("")
        lines.append(
            "ADB devices: "
            + (", ".join(f"{k} ({v})" for k, v in devices.items()) or "(ไม่พบอุปกรณ์)")
        )
    except Exception as e:  # noqa: BLE001
        lines.append(f"ADB devices: อ่านไม่ได้ ({e})")

    try:
        vision = Vision(cfg.templates_path, cfg.match_threshold)
        names = vision.template_names()
    except Exception as e:  # noqa: BLE001
        names = []
        lines.append(f"อ่าน template ไม่ได้: {e}")
    lines.append("")
    lines.append(
        f"config: instance={cfg.instance}, package={cfg.package}, "
        f"server={cfg.server_name}, threshold={cfg.match_threshold}"
    )
    if names:
        shown = ", ".join(names[:12]) + (" ..." if len(names) > 12 else "")
        lines.append(f"templates ({len(names)}): {shown}")
    else:
        lines.append("templates (0): ไม่พบไฟล์ template")
    return True, "\n".join(lines), None


def _tool_launch_mumu() -> tuple[bool, str, object]:
    cfg = Config.load()
    dev = MumuDevice(cfg)
    dev.launch(wait=True, timeout=180.0)
    return True, f"เปิด MuMu instance {cfg.instance} สำเร็จ (ADB {dev.serial})", None


def _tool_start_game() -> tuple[bool, str, object]:
    cfg = Config.load()
    dev = MumuDevice(cfg)
    dev.connect(wait=15.0)
    dev.start_app(cfg.package)
    return True, f"ส่งคำสั่งเปิดเกม {cfg.package} แล้ว", None


def _tool_screenshot() -> tuple[bool, str, object]:
    cfg = Config.load()
    dev = MumuDevice(cfg)
    dev.connect(wait=15.0)
    img = dev.screenshot()
    name = time.strftime("%Y%m%d_%H%M%S") + ".png"
    path = cfg.screenshots_path / name
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("encode ภาพหน้าจอไม่สำเร็จ")
    path.write_bytes(buf.tobytes())
    prune_screenshots(cfg)
    h, w = img.shape[:2]
    return True, f"แคปหน้าจอ {w}x{h} -> {path}", str(path)


def _tool_clean_screenshots() -> tuple[bool, str, object]:
    cfg = Config.load()
    folder = cfg.screenshots_path
    removed = 0
    for p in folder.iterdir():
        if p.is_file() and p.name != ".gitkeep":
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    left = [p for p in folder.iterdir() if p.is_file() and p.name != ".gitkeep"]
    return True, f"ลบภาพหน้าจอแล้ว {removed} ไฟล์ (เหลือ {len(left)} ไฟล์)", None


def _asset_path(filename: str) -> Path | None:
    """หาไฟล์ใน assets/ ทั้งตอนรันจากโปรเจกต์และตอนเป็น exe onefile (_MEIPASS)"""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / filename)
    candidates.append(ROOT / "assets" / filename)
    for p in candidates:
        if p.is_file():
            return p
    return None


def _tool_reset_state() -> tuple[bool, str, object]:
    if STATE_PATH.exists():
        STATE_PATH.unlink()
        msg = f"ลบ state เดิมแล้ว ({STATE_PATH})\nบอทจะเริ่มจากบัญชีแรก (id 1) ใน accounts.txt"
    else:
        msg = "ไม่มีไฟล์ state อยู่แล้ว — บอทจะเริ่มจากบัญชีแรก (id 1) ใน accounts.txt"
    return True, msg, None


# ---------------------------------------------------------------- main app
class HailHydraApp:
    STATUS_STYLES = {
        "idle": ("● หยุดอยู่", "#35383d", "#c9ced6"),
        "running": ("● กำลังทำงาน", "#1f4229", "#7ee787"),
        "stopping": ("● กำลังหยุด...", "#4a3a18", "#f2cc60"),
    }

    def __init__(self, root: tk.Tk):
        self.root = root
        self.queue: "queue.Queue[tuple]" = queue.Queue()
        self.status = "idle"
        self.worker: threading.Thread | None = None
        self.bot: RagnarokBot | None = None
        self.cancel = threading.Event()
        self.tool_busy = False
        self.run_started: float | None = None
        self._preview_photo = None
        self._close_deadline = 0.0
        self._closing = False
        self._poll_after_id = None
        self._tick_after_id = None
        self._wait_after_id = None
        self._scroll_canvases: list[tk.Canvas] = []

        self.accounts: list[Account] = []
        self.accounts_path: Path = ACCOUNTS_TXT_PATH
        self.accounts_dirty = False
        st = load_state()
        self.done_ids: set[str] = {str(x) for x in (st.get("done_ids") or [])}

        self.root.title(APP_TITLE)
        self.root.geometry("1080x780")
        self.root.minsize(940, 660)
        self.root.configure(bg=BG)

        self._setup_logging()
        self._setup_style()
        self._dark_after_id = self.root.after(0, lambda: _apply_dark_titlebar(self.root))
        # ทำซ้ำหลังหน้าต่างถูก map แล้ว (กันบางกรณีเช่น exe onefile ที่ title bar ยังไม่เปลี่ยนสี)
        self._dark_after_id2 = self.root.after(400, lambda: _apply_dark_titlebar(self.root))
        self._logo_header = self._load_logo(54, rounded=True)
        self._logo_icon = self._load_logo(64)
        if self._logo_icon is not None:
            try:
                self.root.iconphoto(True, self._logo_icon)
            except tk.TclError:
                pass
        ico = _asset_path("icon_hz.ico")
        if ico is not None:
            try:
                self.root.iconbitmap(default=str(ico))
            except tk.TclError:
                pass
        self._build_ui()
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)

        self._load_accounts_from_disk(notify=True)
        self._fill_settings_fields(Config.load())
        self._refresh_state_ui()
        self._apply_controls()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_after_id = self.root.after(100, self._poll_queue)
        self._tick_after_id = self.root.after(1000, self._tick)

    # ---------------- logging
    def _setup_logging(self) -> None:
        cfg = Config.load()
        bot_log = logging.getLogger("bot")
        bot_log.setLevel(logging.INFO)
        bot_log.propagate = False
        for h in list(bot_log.handlers):
            bot_log.removeHandler(h)
            try:
                h.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            log_file = cfg.logs_path / f"bot_{time.strftime('%Y%m%d')}.log"
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setLevel(logging.INFO)
            fh.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
            )
            bot_log.addHandler(fh)
        except Exception:  # noqa: BLE001
            pass  # เขียนไฟล์ log ไม่ได้ก็ยังใช้ GUI ต่อได้ (log ยังขึ้นหน้าจอ)
        qh = QueueLogHandler(self.queue)
        qh.setLevel(logging.INFO)
        qh.setFormatter(
            logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s", "%H:%M:%S")
        )
        bot_log.addHandler(qh)

    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        # clam ปรับสีได้ทุก widget ต่างจาก vista ที่บังคับสีตามระบบ
        for theme in ("clam", "default"):
            if theme in style.theme_names():
                try:
                    style.theme_use(theme)
                except tk.TclError:
                    continue
                break
        try:
            families = tkfont.families(self.root)
        except tk.TclError:
            families = []
        self.family = "Segoe UI" if "Segoe UI" in families else tkfont.nametofont("TkDefaultFont").actual("family")
        for name, size, weight in (
            ("TkDefaultFont", 10, "normal"),
            ("TkTextFont", 10, "normal"),
            ("TkMenuFont", 10, "normal"),
            ("TkHeadingFont", 10, "bold"),
        ):
            try:
                tkfont.nametofont(name).configure(family=self.family, size=size, weight=weight)
            except tk.TclError:
                pass

        style.configure(
            ".",
            background=BG,
            foreground=TEXT,
            fieldbackground=SURFACE_ALT,
            bordercolor=BORDER,
            darkcolor=BG,
            lightcolor=BG,
            troughcolor=SURFACE_ALT,
            selectbackground=SELECT_BG,
            selectforeground="#ffffff",
            insertcolor=TEXT,
            focuscolor=BG,
        )
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Hint.TLabel", background=BG, foreground=TEXT_DIM)
        style.configure(
            "TLabelframe",
            background=BG,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            relief="solid",
            borderwidth=1,
        )
        style.configure("TLabelframe.Label", background=BG, foreground=TEXT_DIM)
        style.configure(
            "TButton",
            background=BTN_BG,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BTN_BG,
            darkcolor=BTN_BG,
            padding=(10, 5),
            relief="flat",
        )
        style.map(
            "TButton",
            background=[
                ("disabled", "#282a2e"),
                ("pressed", BTN_PRESSED),
                ("active", BTN_ACTIVE),
            ],
            foreground=[("disabled", TEXT_DISABLED)],
            lightcolor=[("active", BTN_ACTIVE), ("pressed", BTN_PRESSED)],
            darkcolor=[("active", BTN_ACTIVE), ("pressed", BTN_PRESSED)],
        )
        style.configure(
            "TRadiobutton",
            background=BG,
            foreground=TEXT,
            indicatorcolor=SURFACE_ALT,
            indicatorbackground=SURFACE_ALT,
            bordercolor=BORDER,
            lightcolor=BG,
            darkcolor=BG,
            focuscolor=BG,
        )
        style.map(
            "TRadiobutton",
            background=[("active", BG)],
            foreground=[("disabled", TEXT_DISABLED), ("active", TEXT)],
            indicatorcolor=[("selected", "#4c8bf5"), ("disabled", "#3a3d43"), ("!selected", SURFACE_ALT)],
            indicatorbackground=[("selected", "#4c8bf5"), ("disabled", "#3a3d43"), ("!selected", SURFACE_ALT)],
        )
        style.configure(
            "TNotebook",
            background=BG,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "TNotebook.Tab",
            background=SURFACE,
            foreground=TEXT_DIM,
            padding=(16, 7),
            bordercolor=BORDER,
            lightcolor=SURFACE,
            darkcolor=SURFACE,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#34373d"), ("active", "#2d3036")],
            foreground=[("selected", TEXT), ("active", TEXT), ("disabled", TEXT_DISABLED)],
            lightcolor=[("selected", "#34373d"), ("active", "#2d3036")],
            darkcolor=[("selected", "#34373d"), ("active", "#2d3036")],
        )
        style.configure(
            "Treeview",
            background="#232529",
            fieldbackground="#232529",
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            rowheight=25,
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", SELECT_BG)],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "Treeview.Heading",
            background="#2f3237",
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor="#2f3237",
            darkcolor="#2f3237",
            relief="flat",
            padding=(4, 5),
        )
        style.map("Treeview.Heading", background=[("active", "#3a3e45")], foreground=[("active", TEXT)])
        style.configure(
            "TEntry",
            fieldbackground=SURFACE_ALT,
            background=SURFACE_ALT,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=SURFACE_ALT,
            darkcolor=SURFACE_ALT,
            insertcolor=TEXT,
            padding=3,
        )
        style.map(
            "TEntry",
            fieldbackground=[("disabled", "#232528"), ("readonly", SURFACE_ALT)],
            foreground=[("disabled", TEXT_DISABLED)],
            bordercolor=[("focus", "#4c8bf5")],
        )
        style.configure(
            "TSpinbox",
            fieldbackground=SURFACE_ALT,
            background=SURFACE_ALT,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=SURFACE_ALT,
            darkcolor=SURFACE_ALT,
            arrowcolor=TEXT,
            insertcolor=TEXT,
            padding=3,
        )
        style.map(
            "TSpinbox",
            fieldbackground=[("disabled", "#232528")],
            foreground=[("disabled", TEXT_DISABLED)],
            arrowcolor=[("disabled", "#555a61")],
        )
        style.configure(
            "TCombobox",
            fieldbackground=SURFACE_ALT,
            background=SURFACE_ALT,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=SURFACE_ALT,
            darkcolor=SURFACE_ALT,
            arrowcolor=TEXT,
            insertcolor=TEXT,
            padding=3,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", SURFACE_ALT), ("disabled", "#232528")],
            foreground=[("disabled", TEXT_DISABLED), ("readonly", TEXT)],
            selectbackground=[("readonly", SURFACE_ALT)],
            selectforeground=[("readonly", TEXT)],
            arrowcolor=[("disabled", "#555a61")],
        )
        for orient in ("Vertical", "Horizontal"):
            style.configure(
                f"{orient}.TScrollbar",
                background="#3a3d43",
                troughcolor=BG,
                bordercolor=BG,
                lightcolor="#3a3d43",
                darkcolor="#3a3d43",
                arrowcolor=TEXT_DIM,
                relief="flat",
                gripcount=0,
            )
            style.map(
                f"{orient}.TScrollbar",
                background=[("active", "#4a4e56"), ("disabled", "#2a2c30")],
                arrowcolor=[("disabled", "#4a4e56")],
            )
        # รายการ dropdown ของ Combobox เป็น widget ของ Tk ดั้งเดิม ต้องตั้งผ่าน option
        self.root.option_add("*TCombobox*Listbox.background", SURFACE_ALT)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SELECT_BG)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    # ---------------- UI construction
    def _load_logo(self, size: int, rounded: bool = False):
        """โหลด assets/icon_hz.(png|jpg) เป็น PhotoImage ขนาด size×size (คืน None ถ้าไม่มี/ไม่มี Pillow)"""
        if Image is None or ImageTk is None:
            return None
        path = _asset_path("icon_hz.png") or _asset_path("icon_hz.jpg")
        if path is None:
            return None
        try:
            img = Image.open(path).convert("RGBA")
            img = img.resize((size, size), Image.LANCZOS)
            if rounded:
                from PIL import ImageDraw

                mask = Image.new("L", (size, size), 0)
                ImageDraw.Draw(mask).rounded_rectangle(
                    (0, 0, size - 1, size - 1), radius=max(4, size // 5), fill=255
                )
                img.putalpha(mask)
            return ImageTk.PhotoImage(img)
        except Exception:  # noqa: BLE001
            return None

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, padding=(14, 10, 14, 2))
        header.pack(side="top", fill="x")
        left = ttk.Frame(header)
        left.pack(side="left", fill="x", expand=True)
        if self._logo_header is not None:
            self.header_logo = tk.Label(left, image=self._logo_header, bg=BG, bd=0)
            self.header_logo.pack(side="left", padx=(0, 12))
        brand = ttk.Frame(left)
        brand.pack(side="left", anchor="w")
        ttk.Label(brand, text=f"Hail Hydra v{__version__}", font=(self.family, 17, "bold")).pack(anchor="w")
        ttk.Label(
            brand,
            text="บอท Ragnarok: The New World บน MuMu Player • task: quest",
            style="Hint.TLabel",
        ).pack(anchor="w")
        self.badge = tk.Label(
            header,
            text="● หยุดอยู่",
            font=(self.family, 11, "bold"),
            bg="#35383d",
            fg="#c9ced6",
            padx=16,
            pady=7,
        )
        self.badge.pack(side="right")

        # log panel อยู่ล่างสุด เห็นได้ทุกแท็บ
        log_frame = ttk.LabelFrame(self.root, text="Log ล่าสุด", padding=(8, 4, 8, 8))
        log_frame.pack(side="bottom", fill="x", padx=12, pady=(0, 10))
        log_bar = ttk.Frame(log_frame)
        log_bar.pack(fill="x")
        ttk.Button(log_bar, text="ล้าง log", command=self._clear_log).pack(side="right")
        text_frame = ttk.Frame(log_frame)
        text_frame.pack(fill="both", expand=True)
        self.log_text = tk.Text(
            text_frame,
            height=8,
            wrap="word",
            state="disabled",
            relief="flat",
            bg=SURFACE_DARK,
            fg="#cfd3d8",
            insertbackground=TEXT,
            selectbackground=SELECT_BG,
            selectforeground="#ffffff",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
            font=(self.family, 9),
            padx=4,
            pady=3,
        )
        log_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        log_scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        self.log_text.tag_configure("INFO", foreground="#cfd3d8")
        self.log_text.tag_configure("WARNING", foreground="#e5c07b")
        self.log_text.tag_configure("ERROR", foreground="#f47067")

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(side="top", fill="both", expand=True, padx=12, pady=(6, 6))
        self.tab_main = ttk.Frame(self.notebook, padding=12)
        self.tab_accounts = ttk.Frame(self.notebook, padding=12)
        self.tab_settings = ttk.Frame(self.notebook, padding=12)
        self.tab_tools = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(self.tab_main, text="หน้าหลัก")
        self.notebook.add(self.tab_accounts, text="บัญชี")
        self.notebook.add(self.tab_settings, text="ตั้งค่า")
        self.notebook.add(self.tab_tools, text="เครื่องมือ")

        self._build_main_tab()
        self._build_accounts_tab()
        self._build_settings_tab()
        self._build_tools_tab()

    def _make_scrollable(self, parent) -> ttk.Frame:
        """สร้างกรอบเลื่อนแนวตั้ง (Canvas + Scrollbar) แล้วคืน Frame ด้านในสำหรับใส่เนื้อหา"""
        canvas = tk.Canvas(parent, bg=BG, highlightthickness=0, bd=0, yscrollincrement=20)
        vbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set)
        inner = ttk.Frame(canvas)
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))
        vbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self._scroll_canvases.append(canvas)
        return inner

    def _on_mousewheel(self, event) -> str | None:
        """เลื่อนกรอบ scroll ที่อยู่ใต้เมาส์ (ต้องเช็คเองเพราะผูกกับ root)"""
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)
        except tk.TclError:
            return None
        if widget is None:
            return None
        wpath = str(widget)
        for canvas in self._scroll_canvases:
            cpath = str(canvas)
            if wpath == cpath or wpath.startswith(cpath + "."):
                canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
                return "break"
        return None

    def _build_main_tab(self) -> None:
        frame = self.tab_main
        ctl = ttk.LabelFrame(frame, text="ควบคุมบอท", padding=12)
        ctl.pack(fill="x")

        self.start_btn = tk.Button(
            ctl,
            text="▶  เริ่มบอท",
            command=self.on_start,
            font=(self.family, 12, "bold"),
            bg=GREEN,
            fg="white",
            activebackground=GREEN_ACTIVE,
            activeforeground="white",
            disabledforeground=TEXT_DISABLED,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=22,
            pady=8,
            cursor="hand2",
        )
        self.start_btn.grid(row=0, column=0, padx=(0, 8), sticky="w")
        self.stop_btn = tk.Button(
            ctl,
            text="■  หยุด",
            command=self.on_stop,
            font=(self.family, 12, "bold"),
            bg=RED,
            fg="white",
            activebackground=RED_ACTIVE,
            activeforeground="white",
            disabledforeground=TEXT_DISABLED,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=22,
            pady=8,
            cursor="hand2",
        )
        self.stop_btn.grid(row=0, column=1, sticky="w")

        cyc = ttk.Frame(ctl)
        cyc.grid(row=0, column=2, padx=(24, 0), sticky="w")
        self.run_mode_var = tk.StringVar(value="continuous")
        self.radio_continuous = ttk.Radiobutton(
            cyc,
            text="รันต่อเนื่องจนกว่าจะกดหยุด",
            variable=self.run_mode_var,
            value="continuous",
            command=self._update_run_controls,
        )
        self.radio_continuous.grid(row=0, column=0, columnspan=3, sticky="w")
        self.radio_cycles = ttk.Radiobutton(
            cyc,
            text="รันเฉพาะ",
            variable=self.run_mode_var,
            value="cycles",
            command=self._update_run_controls,
        )
        self.radio_cycles.grid(row=1, column=0, sticky="w")
        self.cycles_var = tk.StringVar(value="1")
        self.cycles_spin = ttk.Spinbox(cyc, from_=1, to=999, width=5, textvariable=self.cycles_var)
        self.cycles_spin.grid(row=1, column=1, sticky="w", padx=(2, 6), pady=2)
        ttk.Label(cyc, text="รอบ แล้วหยุด").grid(row=1, column=2, sticky="w")

        ttk.Label(
            ctl,
            text=(
                "task: quest • บอทจะเริ่มจากบัญชีแรกที่ยังไม่เสร็จ (ดู state.json) "
                "• เตรียม MuMu ให้พร้อมก่อนกดเริ่ม"
            ),
            style="Hint.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 0))

        info = ttk.LabelFrame(frame, text="สถานะ", padding=12)
        info.pack(fill="x", pady=(12, 0))
        info.columnconfigure(1, weight=1)
        self.var_current = tk.StringVar(value="—")
        self.var_progress = tk.StringVar(value="—")
        self.var_step = tk.StringVar(value="—")
        self.var_elapsed = tk.StringVar(value="—")
        self.var_phase = tk.StringVar(value="พร้อมเริ่ม")
        rows = [
            ("บัญชีปัจจุบัน", self.var_current),
            ("ความคืบหน้า", self.var_progress),
            ("ขั้นตอนล่าสุด", self.var_step),
            ("เวลาที่รัน", self.var_elapsed),
            ("รายละเอียด", self.var_phase),
        ]
        for r, (label, var) in enumerate(rows):
            ttk.Label(info, text=f"{label}:", width=17).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Label(info, textvariable=var).grid(row=r, column=1, sticky="w", pady=3)

        ttk.Label(
            frame,
            text=(
                "หมายเหตุ: ข้อมูลความคืบหน้าอ่านจาก state.json • ถ้าต้องการเริ่มนับใหม่จากบัญชีแรก "
                "ไปที่แท็บ 'เครื่องมือ' -> รีเซ็ตสถานะ"
            ),
            style="Hint.TLabel",
            wraplength=960,
            justify="left",
        ).pack(anchor="w", pady=(10, 0))

    def _build_accounts_tab(self) -> None:
        frame = self.tab_accounts
        self.var_accounts_path = tk.StringVar()
        ttk.Label(
            frame,
            textvariable=self.var_accounts_path,
            style="Hint.TLabel",
            wraplength=980,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                "ลำดับในตาราง = ลำดับการ login (บอทเริ่มจากบัญชีแรกที่ยังไม่เสร็จ) • "
                "รหัสผ่านเก็บเป็น plain text ในไฟล์เหมือนเดิม • แก้ไข/ลบได้เมื่อบอทหยุด"
            ),
            style="Hint.TLabel",
            wraplength=980,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(0, 6))
        self.acc_buttons: dict[str, ttk.Button] = {}

        def add_btn(key: str, text: str, cmd, side: str = "left", padx=(0, 6)) -> ttk.Button:
            b = ttk.Button(bar, text=text, command=cmd)
            b.pack(side=side, padx=padx)
            self.acc_buttons[key] = b
            return b

        add_btn("add", "+ เพิ่ม", self.on_account_add)
        add_btn("edit", "แก้ไข", self.on_account_edit)
        add_btn("del", "ลบ", self.on_account_delete)
        add_btn("up", "↑ ขึ้น", lambda: self.on_account_move(-1))
        add_btn("down", "↓ ลง", lambda: self.on_account_move(1))
        add_btn("notepad", "เปิดใน Notepad", self.on_account_notepad, side="right", padx=(6, 0))
        add_btn("reload", "โหลดใหม่", self.on_account_reload, side="right", padx=(6, 0))
        add_btn("save", "บันทึก", self.on_account_save, side="right", padx=(6, 0))
        self.var_accounts_dirty = tk.StringVar(value="")
        ttk.Label(
            bar, textvariable=self.var_accounts_dirty, foreground="#e5c07b"
        ).pack(side="right", padx=(0, 10))

        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True)
        cols = ("no", "id", "note", "status")
        self.acc_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        self.acc_tree.heading("no", text="#")
        self.acc_tree.heading("id", text="ID / อีเมล")
        self.acc_tree.heading("note", text="บันทึกย่อ")
        self.acc_tree.heading("status", text="สถานะ")
        self.acc_tree.column("no", width=46, minwidth=40, anchor="center", stretch=False)
        self.acc_tree.column("id", width=300, minwidth=160, anchor="w")
        self.acc_tree.column("note", width=240, minwidth=120, anchor="w")
        self.acc_tree.column("status", width=130, minwidth=110, anchor="center", stretch=False)
        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.acc_tree.yview)
        self.acc_tree.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="right", fill="y")
        self.acc_tree.pack(side="left", fill="both", expand=True)
        self.acc_tree.bind("<Double-1>", lambda _e: self.on_account_edit())

    def _build_settings_tab(self) -> None:
        frame = self.tab_settings
        self.setting_vars: dict[str, tk.StringVar] = {}
        self.var_settings_status = tk.StringVar(
            value="แก้ไขได้เมื่อบอทหยุด • ค่าที่บันทึกมีผลเมื่อเริ่มบอทรอบถัดไป"
        )

        bar = ttk.Frame(frame)
        bar.pack(side="bottom", fill="x", pady=(10, 0))
        self.settings_save_btn = ttk.Button(bar, text="บันทึกการตั้งค่า", command=self.on_settings_save)
        self.settings_save_btn.pack(side="left")
        self.settings_reset_btn = ttk.Button(
            bar, text="ค่าเริ่มต้น", command=self.on_settings_reset
        )
        self.settings_reset_btn.pack(side="left", padx=(8, 0))
        ttk.Label(bar, textvariable=self.var_settings_status, style="Hint.TLabel").pack(
            side="left", padx=(14, 0)
        )

        scroll_host = ttk.Frame(frame)
        scroll_host.pack(fill="both", expand=True)
        cols = self._make_scrollable(scroll_host)
        cols.columnconfigure(0, weight=1, uniform="scol")
        cols.columnconfigure(1, weight=1, uniform="scol")
        left_col = ttk.Frame(cols)
        left_col.grid(row=0, column=0, sticky="new", padx=(0, 6))
        right_col = ttk.Frame(cols)
        right_col.grid(row=0, column=1, sticky="new", padx=(6, 0))

        def group_keys(group: str) -> list[str]:
            return [row[0] for row in SETTINGS_SPEC if row[3] == group]

        def make_group(parent, title: str, group: str) -> None:
            box = ttk.LabelFrame(parent, text=title, padding=(10, 4))
            box.pack(fill="x", pady=(0, 6))
            box.columnconfigure(1, weight=1)
            for r, key in enumerate(group_keys(group)):
                label = SETTINGS_SPEC_BY_KEY[key][1]
                ttk.Label(box, text=label).grid(row=r, column=0, sticky="w", padx=(0, 10), pady=1)
                var = tk.StringVar()
                self.setting_vars[key] = var
                ttk.Entry(box, textvariable=var, width=26).grid(row=r, column=1, sticky="ew", pady=1)

        make_group(left_col, "การเชื่อมต่อ MuMu", "conn")
        make_group(left_col, "เกมและเซิร์ฟเวอร์", "game")
        make_group(right_col, "ความเร็วและความเสถียร", "speed")
        make_group(right_col, "ขั้นสูง", "adv")

    def _build_tools_tab(self) -> None:
        frame = self.tab_tools
        self.tool_buttons: list[ttk.Button] = []
        scroll_host = ttk.Frame(frame)
        scroll_host.pack(fill="both", expand=True)
        grid = self._make_scrollable(scroll_host)
        grid.columnconfigure(0, weight=1, uniform="tcol")
        grid.columnconfigure(1, weight=1, uniform="tcol")
        left = ttk.Frame(grid)
        left.grid(row=0, column=0, sticky="new", padx=(0, 6))
        right = ttk.Frame(grid)
        right.grid(row=0, column=1, sticky="new", padx=(6, 0))

        def tool_btn(parent, text: str, cmd, r: int, c: int, colspan: int = 1) -> ttk.Button:
            b = ttk.Button(parent, text=text, command=cmd, padding=(8, 4))
            b.grid(row=r, column=c, sticky="ew", padx=4, pady=3, columnspan=colspan)
            self.tool_buttons.append(b)
            return b

        box1 = ttk.LabelFrame(left, text="ตรวจสอบ / เปิดโปรแกรม", padding=(8, 4))
        box1.pack(fill="x")
        box1.columnconfigure(0, weight=1)
        box1.columnconfigure(1, weight=1)
        tool_btn(box1, "ตรวจสอบระบบ", self.tool_info, 0, 0)
        tool_btn(box1, "เปิด MuMu", self.tool_launch, 0, 1)
        tool_btn(box1, "เปิดเกม", self.tool_start_game, 1, 0)
        tool_btn(box1, "แคปหน้าจอ", self.tool_screenshot, 1, 1)

        box2 = ttk.LabelFrame(left, text="ไฟล์และสถานะ", padding=(8, 4))
        box2.pack(fill="x", pady=(8, 0))
        box2.columnconfigure(0, weight=1)
        box2.columnconfigure(1, weight=1)
        tool_btn(box2, "เปิดโฟลเดอร์ screenshots", self.tool_open_screenshots, 0, 0)
        tool_btn(box2, "ล้าง screenshots", self.tool_clean_screenshots, 0, 1)
        tool_btn(box2, "รีเซ็ตสถานะ (state.json)", self.tool_reset_state, 1, 0, colspan=2)

        box3 = ttk.LabelFrame(left, text="สลับบัญชี (manual)", padding=(8, 4))
        box3.pack(fill="x", pady=(8, 0))
        box3.columnconfigure(1, weight=1)
        ttk.Label(box3, text="บัญชีเป้าหมาย:").grid(row=0, column=0, sticky="w")
        self.switch_var = tk.StringVar()
        self.switch_combo = ttk.Combobox(box3, textvariable=self.switch_var, state="disabled", width=30)
        self.switch_combo.grid(row=0, column=1, sticky="ew", padx=(8, 8), pady=4)
        self.switch_btn = ttk.Button(
            box3, text="เริ่มสลับบัญชี", command=self.tool_switch_account, padding=(8, 4)
        )
        self.switch_btn.grid(row=0, column=2, sticky="e", pady=4)
        self.tool_buttons.append(self.switch_btn)
        ttk.Label(
            box3,
            text=(
                "ต้องหยุดบอทก่อน • บอทจะ login บัญชีที่เลือกแล้วรัน quest ต่อ "
                "(ข้ามบัญชีที่ทำเสร็จแล้วใน state)"
            ),
            style="Hint.TLabel",
            wraplength=430,
            justify="left",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))

        prev_box = ttk.LabelFrame(right, text="ภาพหน้าจอล่าสุด", padding=(8, 4))
        prev_box.pack(fill="x")
        self.preview_label = tk.Label(
            prev_box,
            text="ยังไม่มีภาพหน้าจอ\n(กด 'แคปหน้าจอ' ในแท็บนี้)",
            bg="#202225",
            fg=TEXT_DIM,
            width=50,
            height=11,
            font=(self.family, 10),
        )
        self.preview_label.pack(fill="both", expand=True)
        self.preview_path_var = tk.StringVar(value="")
        ttk.Label(
            prev_box,
            textvariable=self.preview_path_var,
            style="Hint.TLabel",
            wraplength=430,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        res_box = ttk.LabelFrame(right, text="ผลลัพธ์", padding=(8, 4))
        res_box.pack(fill="both", expand=True, pady=(8, 0))
        res_frame = ttk.Frame(res_box)
        res_frame.pack(fill="both", expand=True)
        self.tool_result = tk.Text(
            res_frame,
            height=9,
            wrap="word",
            state="disabled",
            relief="flat",
            bg=SURFACE_DARK,
            fg="#cfd3d8",
            insertbackground=TEXT,
            selectbackground=SELECT_BG,
            selectforeground="#ffffff",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
            font=(self.family, 9),
            padx=4,
            pady=3,
        )
        res_scroll = ttk.Scrollbar(res_frame, orient="vertical", command=self.tool_result.yview)
        self.tool_result.configure(yscrollcommand=res_scroll.set)
        res_scroll.pack(side="right", fill="y")
        self.tool_result.pack(side="left", fill="both", expand=True)

    # ---------------- widget state helpers
    @staticmethod
    def _set_btn(btn: tk.Button, enabled: bool) -> None:
        btn.configure(state="normal" if enabled else "disabled")

    @staticmethod
    def _set_ttk(widget, enabled: bool) -> None:
        try:
            widget.state(["!disabled"] if enabled else ["disabled"])
        except tk.TclError:
            pass

    def _update_run_controls(self) -> None:
        free = self.status == "idle" and not self.tool_busy
        self._set_ttk(self.cycles_spin, free and self.run_mode_var.get() == "cycles")

    def _apply_controls(self) -> None:
        idle = self.status == "idle"
        free = idle and not self.tool_busy
        text, bg, fg = self.STATUS_STYLES[self.status]
        self.badge.configure(text=text, bg=bg, fg=fg)
        self._set_btn(self.start_btn, free)
        self._set_btn(self.stop_btn, self.status == "running")
        # เปลี่ยนสีปุ่มให้เห็นชัดว่ากดได้/ไม่ได้ (ปุ่ม tk.Button ยังคง bg เดิมตอน disabled)
        self.start_btn.configure(
            bg=GREEN if free else GREEN_OFF, fg="white" if free else TEXT_DISABLED
        )
        stop_on = self.status == "running"
        self.stop_btn.configure(bg=RED if stop_on else RED_OFF, fg="white" if stop_on else TEXT_DISABLED)
        for b in self.acc_buttons.values():
            self._set_ttk(b, free)
        for b in self.tool_buttons:
            self._set_ttk(b, free)
        self._set_ttk(self.settings_save_btn, free)
        self._set_ttk(self.settings_reset_btn, free)
        for w in (self.radio_continuous, self.radio_cycles):
            self._set_ttk(w, free)
        can_switch = free and bool(self.accounts)
        self.switch_combo.configure(state="readonly" if can_switch else "disabled")
        self._update_run_controls()

    def _set_tool_result(self, text: str) -> None:
        self.tool_result.configure(state="normal")
        self.tool_result.delete("1.0", "end")
        self.tool_result.insert("1.0", text)
        self.tool_result.configure(state="disabled")

    def _append_log(self, levelno: int, text: str) -> None:
        t = self.log_text
        if levelno >= logging.ERROR:
            tag = "ERROR"
        elif levelno >= logging.WARNING:
            tag = "WARNING"
        else:
            tag = "INFO"
        t.configure(state="normal")
        t.insert("end", text + "\n", tag)
        line_count = int(t.index("end-1c").split(".")[0])
        if line_count > 2000:
            t.delete("1.0", f"{line_count - 1500}.0")
        t.see("end")
        t.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _show_preview(self, path: Path) -> None:
        if Image is None or ImageTk is None:
            self.preview_label.configure(image="", text=f"ไม่มี Pillow — เปิดดูไฟล์เอง:\n{path}")
            return
        try:
            img = Image.open(path)
            img.thumbnail((420, 230))
            photo = ImageTk.PhotoImage(img)
        except Exception as e:  # noqa: BLE001
            self.preview_label.configure(image="", text=f"แสดงตัวอย่างไม่ได้: {e}")
            return
        self._preview_photo = photo
        self.preview_label.configure(image=photo, text="", width=0, height=0)

    # ---------------- accounts
    def _load_accounts_from_disk(self, notify: bool = True) -> bool:
        try:
            path = resolve_accounts_path(None)
        except FileNotFoundError:
            self.accounts_path = ACCOUNTS_TXT_PATH
            self.accounts = []
            self.accounts_dirty = False
            self._after_accounts_changed()
            if notify:
                log.info("ยังไม่มีไฟล์ %s — เพิ่มบัญชีในแท็บ 'บัญชี' แล้วกดบันทึก", self.accounts_path)
            return True
        try:
            accounts = load_accounts(path)
        except Exception as e:  # noqa: BLE001
            if notify:
                messagebox.showerror(
                    "โหลดรายชื่อบัญชีไม่สำเร็จ", f"{e}\n\nไฟล์: {path}", parent=self.root
                )
                log.error("โหลดรายชื่อบัญชีไม่สำเร็จ: %s", e)
            return False
        self.accounts_path = path
        self.accounts = accounts
        self.accounts_dirty = False
        self._after_accounts_changed()
        if notify:
            log.info("โหลดรายชื่อบัญชีแล้ว %d บัญชี จาก %s", len(accounts), path)
        return True

    def _after_accounts_changed(self) -> None:
        self._refresh_accounts_tree()
        self._update_accounts_header()
        self._apply_controls()

    def _save_accounts(self) -> bool:
        try:
            path = save_accounts(self.accounts, self.accounts_path)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("บันทึกรายชื่อบัญชีไม่สำเร็จ", str(e), parent=self.root)
            return False
        self.accounts_path = path
        self.accounts_dirty = False
        self._refresh_accounts_tree()
        self._update_accounts_header()
        log.info("บันทึกรายชื่อบัญชีแล้ว %d บัญชี -> %s", len(self.accounts), path)
        return True

    def _update_accounts_header(self) -> None:
        try:
            shown = self.accounts_path.relative_to(ROOT)
        except ValueError:
            shown = self.accounts_path
        file_state = "มีไฟล์แล้ว" if self.accounts_path.exists() else "ยังไม่มีไฟล์ — กด 'บันทึก' เพื่อสร้าง"
        self.var_accounts_path.set(f"ไฟล์บัญชี: {shown} ({file_state}) • {len(self.accounts)} บัญชี")
        self.var_accounts_dirty.set(
            "● มีการแก้ไขที่ยังไม่บันทึก" if self.accounts_dirty else ""
        )

    def _refresh_accounts_tree(self, select: int | None = None) -> None:
        tree = self.acc_tree
        tree.delete(*tree.get_children())
        for i, acc in enumerate(self.accounts):
            done = acc.id in self.done_ids
            tree.insert(
                "",
                "end",
                iid=str(i),
                values=(i + 1, acc.id, acc.note, "เสร็จแล้ว" if done else "ยังไม่เสร็จ"),
            )
        if select is not None and 0 <= select < len(self.accounts):
            iid = str(select)
            tree.selection_set(iid)
            tree.focus(iid)
            tree.see(iid)
        self._refresh_switch_combo()

    def _refresh_switch_combo(self) -> None:
        if not hasattr(self, "switch_combo"):
            return
        values = [f"{i + 1}. {a.id}" for i, a in enumerate(self.accounts)]
        self.switch_combo.configure(values=values)
        if not values:
            self.switch_var.set("")
            return
        cur = self.switch_combo.current()
        if cur < 0 or cur >= len(values):
            first = next((i for i, a in enumerate(self.accounts) if a.id not in self.done_ids), 0)
            self.switch_combo.current(first)
        else:
            self.switch_combo.current(cur)

    def _refresh_done_marks(self) -> None:
        for i, acc in enumerate(self.accounts):
            iid = str(i)
            if not self.acc_tree.exists(iid):
                continue
            val = "เสร็จแล้ว" if acc.id in self.done_ids else "ยังไม่เสร็จ"
            if self.acc_tree.set(iid, "status") != val:
                self.acc_tree.set(iid, "status", val)

    def _can_edit_accounts(self) -> bool:
        if self.status != "idle" or self.tool_busy:
            messagebox.showinfo(
                "บอทกำลังทำงาน", "หยุดบอทก่อนแก้ไขรายชื่อบัญชี", parent=self.root
            )
            return False
        return True

    def _selected_account_index(self) -> int | None:
        sel = self.acc_tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    def _account_dialog(self, title: str, account: Account | None) -> Account | None:
        top = tk.Toplevel(self.root)
        top.title(title)
        top.configure(bg=BG)
        top.transient(self.root)
        top.resizable(False, False)
        top.grab_set()
        frm = ttk.Frame(top, padding=14)
        frm.pack(fill="both", expand=True)

        id_var = tk.StringVar(value=account.id if account else "")
        pw_var = tk.StringVar(value=account.password if account else "")
        note_var = tk.StringVar(value=account.note if account else "")
        ttk.Label(frm, text="ID / อีเมล:").grid(row=0, column=0, sticky="e", padx=(0, 8), pady=4)
        id_entry = ttk.Entry(frm, textvariable=id_var, width=36)
        id_entry.grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Label(frm, text="รหัสผ่าน:").grid(row=1, column=0, sticky="e", padx=(0, 8), pady=4)
        pw_entry = ttk.Entry(frm, textvariable=pw_var, width=36, show="•")
        pw_entry.grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(frm, text="บันทึกย่อ:").grid(row=2, column=0, sticky="e", padx=(0, 8), pady=4)
        note_entry = ttk.Entry(frm, textvariable=note_var, width=36)
        note_entry.grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Label(
            frm,
            text="ห้ามมีเครื่องหมาย , ใน ID/รหัสผ่าน • รหัสผ่านจะถูกเก็บเป็น plain text ในไฟล์บัญชี",
            style="Hint.TLabel",
            wraplength=360,
            justify="left",
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

        result: dict[str, Account | None] = {"value": None}

        def on_ok(_event=None) -> None:
            acc_id = id_var.get().strip()
            pw = pw_var.get().strip()
            note = note_var.get().strip()
            if not acc_id:
                messagebox.showwarning(title, "กรุณากรอก ID / อีเมล", parent=top)
                id_entry.focus_set()
                return
            if not pw:
                messagebox.showwarning(title, "กรุณากรอกรหัสผ่าน", parent=top)
                pw_entry.focus_set()
                return
            if "," in acc_id or "," in pw:
                messagebox.showwarning(
                    title, "ID และรหัสผ่านต้องไม่มีเครื่องหมาย ,", parent=top
                )
                return
            name = account.name if (account and account.id == acc_id) else acc_id
            result["value"] = Account(name=name, id=acc_id, password=pw, note=note)
            top.destroy()

        def on_cancel(_event=None) -> None:
            top.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="บันทึก", command=on_ok).pack(side="right")
        ttk.Button(btns, text="ยกเลิก", command=on_cancel).pack(side="right", padx=(0, 6))
        top.bind("<Return>", on_ok)
        top.bind("<Escape>", on_cancel)

        top.update_idletasks()
        w = max(top.winfo_reqwidth(), 420)
        h = top.winfo_reqheight()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - h) // 3)
        top.geometry(f"+{x}+{y}")
        top.after_idle(lambda: _apply_dark_titlebar(top))
        id_entry.focus_set()
        self.root.wait_window(top)
        return result["value"]

    def on_account_add(self) -> None:
        if not self._can_edit_accounts():
            return
        acc = self._account_dialog("เพิ่มบัญชี", None)
        if acc is None:
            return
        self.accounts.append(acc)
        self.accounts_dirty = True
        self._refresh_accounts_tree(select=len(self.accounts) - 1)
        self._update_accounts_header()
        self._apply_controls()
        self.acc_tree.focus_set()

    def on_account_edit(self) -> None:
        if not self._can_edit_accounts():
            return
        idx = self._selected_account_index()
        if idx is None:
            messagebox.showinfo("เลือกบัญชี", "กรุณาเลือกบัญชีในตารางก่อน", parent=self.root)
            return
        acc = self._account_dialog("แก้ไขบัญชี", self.accounts[idx])
        if acc is None:
            return
        self.accounts[idx] = acc
        self.accounts_dirty = True
        self._refresh_accounts_tree(select=idx)
        self._update_accounts_header()
        self._apply_controls()

    def on_account_delete(self) -> None:
        if not self._can_edit_accounts():
            return
        idx = self._selected_account_index()
        if idx is None:
            messagebox.showinfo("เลือกบัญชี", "กรุณาเลือกบัญชีในตารางก่อน", parent=self.root)
            return
        acc = self.accounts[idx]
        if not messagebox.askyesno(
            "ยืนยันการลบ", f"ลบบัญชี #{idx + 1}: {acc.id} ?", parent=self.root
        ):
            return
        self.accounts.pop(idx)
        self.accounts_dirty = True
        new_sel = min(idx, len(self.accounts) - 1) if self.accounts else None
        self._refresh_accounts_tree(select=new_sel)
        self._update_accounts_header()
        self._apply_controls()

    def on_account_move(self, delta: int) -> None:
        if not self._can_edit_accounts():
            return
        idx = self._selected_account_index()
        if idx is None:
            messagebox.showinfo("เลือกบัญชี", "กรุณาเลือกบัญชีในตารางก่อน", parent=self.root)
            return
        new_idx = idx + delta
        if new_idx < 0 or new_idx >= len(self.accounts):
            return
        self.accounts[idx], self.accounts[new_idx] = self.accounts[new_idx], self.accounts[idx]
        self.accounts_dirty = True
        self._refresh_accounts_tree(select=new_idx)
        self._update_accounts_header()

    def on_account_save(self) -> bool:
        if self.status != "idle" or self.tool_busy:
            return False
        if self._save_accounts():
            self._apply_controls()
            return True
        return False

    def on_account_reload(self) -> None:
        if self.status != "idle" or self.tool_busy:
            return
        if self.accounts_dirty and not messagebox.askyesno(
            "ยืนยัน",
            "มีการแก้ไขรายชื่อบัญชีที่ยังไม่บันทึก — โหลดใหม่จะทิ้งการแก้ไข ต้องการหรือไม่?",
            parent=self.root,
        ):
            return
        if self._load_accounts_from_disk(notify=True):
            self._apply_controls()

    def on_account_notepad(self) -> None:
        if not self._can_edit_accounts():
            return
        if self.accounts_dirty:
            ans = messagebox.askyesnocancel(
                "ยังไม่บันทึก",
                "บันทึกการแก้ไขในหน้าจอก่อนเปิด Notepad หรือไม่?\n"
                "(ถ้าไม่บันทึก การแก้ไขในหน้าจอจะไม่ถูกเขียนลงไฟล์)",
                parent=self.root,
            )
            if ans is None:
                return
            if ans and not self._save_accounts():
                return
        if not self.accounts_path.exists():
            try:
                self.accounts_path.parent.mkdir(parents=True, exist_ok=True)
                self.accounts_path.write_text(
                    "# รูปแบบ: id,password,note (บรรทัดละ 1 บัญชี)\n", encoding="utf-8"
                )
            except OSError as e:
                messagebox.showerror("สร้างไฟล์ไม่สำเร็จ", str(e), parent=self.root)
                return
        try:
            subprocess.Popen(["notepad.exe", str(self.accounts_path)])
        except OSError as e:
            messagebox.showerror("เปิด Notepad ไม่สำเร็จ", str(e), parent=self.root)
            return
        log.info("เปิด %s ด้วย Notepad — แก้ไขเสร็จแล้วกด 'โหลดใหม่' ในแท็บนี้", self.accounts_path)

    # ---------------- settings
    def _fill_settings_fields(self, cfg: Config) -> None:
        vals = values_from_config(cfg)
        for key, var in self.setting_vars.items():
            var.set(vals.get(key, ""))

    def on_settings_save(self) -> None:
        if self.status != "idle" or self.tool_busy:
            return
        raw = {key: var.get() for key, var in self.setting_vars.items()}
        try:
            cfg = settings_from_values(raw, base=Config.load())
        except ValueError as e:
            messagebox.showerror("ค่าไม่ถูกต้อง", str(e), parent=self.root)
            return
        try:
            path = cfg.save()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("บันทึกการตั้งค่าไม่สำเร็จ", str(e), parent=self.root)
            return
        log.info("บันทึกการตั้งค่าแล้ว -> %s", path)
        self.var_settings_status.set("บันทึก config.json แล้ว — มีผลเมื่อเริ่มบอทรอบถัดไป")

    def on_settings_reset(self) -> None:
        if self.status != "idle" or self.tool_busy:
            return
        if not messagebox.askyesno(
            "ยืนยัน",
            "ตั้งค่าทั้งหมดในหน้าจอกลับเป็นค่าเริ่มต้น?\n"
            "(ยังไม่ถูกบันทึกลง config.json จนกว่าจะกด 'บันทึกการตั้งค่า')",
            parent=self.root,
        ):
            return
        self._fill_settings_fields(Config())
        self.var_settings_status.set("ตั้งเป็นค่าเริ่มต้นในหน้าจอแล้ว — ยังไม่บันทึก")

    # ---------------- start / stop bot
    def _ensure_accounts_saved(self) -> bool:
        if self.accounts_dirty:
            ans = messagebox.askyesnocancel(
                "บัญชียังไม่บันทึก",
                "มีการแก้ไขรายชื่อบัญชีที่ยังไม่บันทึก\nต้องการบันทึกก่อนเริ่มบอทหรือไม่?",
                parent=self.root,
            )
            if ans is None:
                return False
            if ans:
                if not self._save_accounts():
                    return False
            else:
                if self.accounts_path.exists():
                    if not self._load_accounts_from_disk(notify=True):
                        return False
                else:
                    messagebox.showwarning(
                        "ยังไม่มีไฟล์บัญชี",
                        f"ไม่พบไฟล์ {self.accounts_path}\n"
                        "กรุณาเพิ่มบัญชีในแท็บ 'บัญชี' แล้วกด 'บันทึก' ก่อนเริ่มบอท",
                        parent=self.root,
                    )
                    return False
        elif self.accounts_path.exists():
            # sync กับไฟล์เผื่อผู้ใช้แก้ด้วย Notepad เอง
            try:
                accounts = load_accounts(self.accounts_path)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror(
                    "โหลดรายชื่อบัญชีไม่สำเร็จ",
                    f"{e}\n\nไฟล์: {self.accounts_path}",
                    parent=self.root,
                )
                return False
            changed = [(a.id, a.password, a.note) for a in accounts] != [
                (a.id, a.password, a.note) for a in self.accounts
            ]
            self.accounts = accounts
            if changed:
                self._refresh_accounts_tree()
                self._update_accounts_header()
        if not self.accounts:
            messagebox.showwarning(
                "ยังไม่มีรายชื่อบัญชี",
                "ยังไม่มีบัญชีในรายการ\nไปที่แท็บ 'บัญชี' เพื่อเพิ่มบัญชี "
                "หรือกด 'เปิดใน Notepad' แล้วแก้ไขไฟล์ จากนั้นกด 'โหลดใหม่'",
                parent=self.root,
            )
            self.notebook.select(self.tab_accounts)
            return False
        return True

    def on_start(self) -> None:
        if self.status != "idle" or self.tool_busy:
            return
        if not self._ensure_accounts_saved():
            return
        if all(a.id.strip().lower().startswith("your_") for a in self.accounts):
            if not messagebox.askyesno(
                "ดูเหมือนข้อมูลตัวอย่าง",
                "รายชื่อบัญชียังเป็นข้อมูลตัวอย่าง (your_id_or_email)\nต้องการเริ่มบอทต่อหรือไม่?",
                parent=self.root,
            ):
                return
        max_cycles: int | None = None
        if self.run_mode_var.get() == "cycles":
            try:
                max_cycles = int(str(self.cycles_var.get()).strip())
                if max_cycles < 1:
                    raise ValueError
            except ValueError:
                messagebox.showerror(
                    "จำนวนรอบไม่ถูกต้อง", "กรุณาใส่จำนวนรอบเป็นจำนวนเต็มตั้งแต่ 1 ขึ้นไป", parent=self.root
                )
                return
        cfg = Config.load()
        log.info(
            "เริ่มบอท (task quest, %s)",
            f"{max_cycles} รอบ" if max_cycles else "รันต่อเนื่อง",
        )
        self._start_bot(cfg, max_cycles)

    def _start_bot(self, cfg: Config, max_cycles: int | None, switch_index: int | None = None) -> None:
        if self.status != "idle" or self.tool_busy:
            return
        self.status = "running"
        self.run_started = time.time()
        self.cancel = threading.Event()
        self.var_phase.set("กำลังเตรียมเริ่ม...")
        self._apply_controls()
        self.worker = threading.Thread(
            target=self._run_bot,
            args=(cfg, max_cycles, switch_index),
            daemon=True,
            name="hail-hydra-bot",
        )
        self.worker.start()

    def _run_bot(self, cfg: Config, max_cycles: int | None, switch_index: int | None) -> None:
        bot: RagnarokBot | None = None
        try:
            self.queue.put(("phase", "กำลังเชื่อมต่อ MuMu/ADB ..."))
            prune_screenshots(cfg)
            dev = MumuDevice(cfg)
            dev.connect(wait=15.0)
            if self.cancel.is_set():
                log.info("ยกเลิกก่อนเริ่มบอท")
                return
            vision = Vision(cfg.templates_path, cfg.match_threshold)
            bot = RagnarokBot(dev, vision, cfg)
            self.bot = bot
            try:
                w, h = dev.display_size()
                size = f"{w}x{h}"
            except DeviceError:
                size = "?"
            log.info(
                "เชื่อมต่อแล้ว: ADB %s | จอ %s | templates: %d",
                dev.serial,
                size,
                len(vision.template_names()),
            )
            if switch_index is not None:
                self.queue.put(("phase", "กำลังสลับบัญชี ..."))
                if not bot.start_account_switch(target_index=int(switch_index), reason="manual"):
                    log.info("ไม่สามารถเริ่มสลับบัญชีได้ (ดูข้อความด้านบน)")
                    return
                if self.cancel.is_set():
                    return
                self.queue.put(("phase", "กำลังทำงาน: สลับบัญชี + quest"))
                bot.run_loop("quest", max_cycles=None)
            else:
                self.queue.put(("phase", "กำลังทำงาน: quest"))
                bot.run_loop("quest", max_cycles=max_cycles)
        except Exception as e:  # noqa: BLE001
            msg = str(e) or type(e).__name__
            log.error("บอทหยุดทำงาน: %s", msg)
            self.queue.put(("error", msg))
        finally:
            self.bot = None
            if self.cancel.is_set():
                log.info("หยุดบอทแล้ว")
            self.queue.put(("finished",))

    def on_stop(self) -> None:
        if self.status != "running":
            return
        self.status = "stopping"
        self.var_phase.set("กำลังหยุด... รอให้ขั้นตอนปัจจุบันจบ")
        self.cancel.set()
        bot = self.bot
        if bot is not None:
            try:
                bot.request_stop()
            except Exception:  # noqa: BLE001
                pass
        log.info("ได้รับคำสั่งหยุด — กำลังหยุดบอท...")
        self._apply_controls()

    def _on_bot_finished(self) -> None:
        self.bot = None
        self.worker = None
        self.status = "idle"
        self.run_started = None
        self.var_phase.set("พร้อมเริ่ม")
        self.var_elapsed.set("—")
        self._apply_controls()
        self._refresh_state_ui()

    # ---------------- tools
    def _tools_available(self) -> bool:
        return self.status == "idle" and not self.tool_busy

    def _start_tool(self, label: str, fn) -> None:
        if not self._tools_available():
            return
        self.tool_busy = True
        log.info("เริ่ม: %s ...", label)
        self._apply_controls()
        threading.Thread(
            target=self._tool_worker, args=(label, fn), daemon=True, name="hail-hydra-tool"
        ).start()

    def _tool_worker(self, label: str, fn) -> None:
        try:
            ok, msg, extra = fn()
        except Exception as e:  # noqa: BLE001
            ok, msg, extra = False, str(e) or type(e).__name__, None
        self.queue.put(("tool_done", label, ok, msg, extra))

    def _on_tool_done(self, label: str, ok: bool, msg: str, extra) -> None:
        self.tool_busy = False
        if ok:
            log.info("%s: สำเร็จ", label)
            self._set_tool_result(msg)
            if label == "แคปหน้าจอ" and isinstance(extra, str) and Path(extra).exists():
                path = Path(extra)
                self._show_preview(path)
                self.preview_path_var.set(f"ไฟล์ล่าสุด: {path}")
        else:
            log.error("%s: ไม่สำเร็จ — %s", label, msg)
            self._set_tool_result(f"ไม่สำเร็จ: {msg}")
            messagebox.showerror(f"{label} ไม่สำเร็จ", msg, parent=self.root)
        if label == "รีเซ็ตสถานะ":
            self._refresh_state_ui()
        self._apply_controls()

    def tool_info(self) -> None:
        if not self._tools_available():
            return
        self._set_tool_result("กำลังตรวจสอบระบบ ...")
        self._start_tool("ตรวจสอบระบบ", _tool_collect_info)

    def tool_launch(self) -> None:
        if not self._tools_available():
            return
        self._start_tool("เปิด MuMu", _tool_launch_mumu)

    def tool_start_game(self) -> None:
        if not self._tools_available():
            return
        self._start_tool("เปิดเกม", _tool_start_game)

    def tool_screenshot(self) -> None:
        if not self._tools_available():
            return
        self._start_tool("แคปหน้าจอ", _tool_screenshot)

    def tool_open_screenshots(self) -> None:
        cfg = Config.load()
        path = cfg.screenshots_path
        try:
            path.mkdir(parents=True, exist_ok=True)
            os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("เปิดโฟลเดอร์ไม่สำเร็จ", str(e), parent=self.root)
            return
        log.info("เปิดโฟลเดอร์ screenshots: %s", path)

    def tool_clean_screenshots(self) -> None:
        if not self._tools_available():
            return
        if not messagebox.askyesno(
            "ยืนยันการล้าง",
            "ลบไฟล์ภาพทั้งหมดในโฟลเดอร์ screenshots/?\n(ยกเว้น .gitkeep — ลบแล้วกู้คืนไม่ได้)",
            parent=self.root,
        ):
            return
        self._start_tool("ล้าง screenshots", _tool_clean_screenshots)

    def tool_reset_state(self) -> None:
        if not self._tools_available():
            return
        if not messagebox.askyesno(
            "ยืนยันการรีเซ็ตสถานะ",
            "รีเซ็ตสถานะบอท?\n"
            "ลบ state.json (บัญชีที่ทำเสร็จ/ความคืบหน้า) — บอทจะเริ่มจากบัญชีแรก (id 1) "
            "ใน accounts.txt ใหม่",
            parent=self.root,
        ):
            return
        self._start_tool("รีเซ็ตสถานะ", _tool_reset_state)

    def tool_switch_account(self) -> None:
        if not self._tools_available():
            return
        idx = self.switch_combo.current()
        if idx < 0 or idx >= len(self.accounts):
            messagebox.showinfo("เลือกบัญชี", "กรุณาเลือกบัญชีเป้าหมายก่อน", parent=self.root)
            return
        acc = self.accounts[idx]
        if acc.id in self.done_ids:
            if not messagebox.askyesno(
                "บัญชีนี้ทำเสร็จแล้ว",
                f"บัญชี #{idx + 1}: {acc.id} อยู่ในรายการทำเสร็จแล้ว (done_ids)\n"
                "บอทจะข้ามไปบัญชีถัดไปที่ยังไม่เสร็จ — ต้องการเริ่มหรือไม่?",
                parent=self.root,
            ):
                return
        if not messagebox.askyesno(
            "ยืนยันการสลับบัญชี",
            f"เริ่มสลับไปบัญชี #{idx + 1}: {acc.id}\nแล้วรัน quest ต่อหรือไม่?",
            parent=self.root,
        ):
            return
        if not self._ensure_accounts_saved():
            return
        cfg = Config.load()
        log.info("เริ่มสลับบัญชีไปยัง #%d: %s", idx + 1, acc.id)
        self._start_bot(cfg, max_cycles=None, switch_index=idx)

    # ---------------- queue poll / periodic refresh
    def _poll_queue(self) -> None:
        self._poll_after_id = None
        if self._closing:
            return
        try:
            while True:
                evt = self.queue.get_nowait()
                kind = evt[0]
                if kind == "log":
                    self._append_log(evt[1], evt[2])
                elif kind == "phase":
                    self.var_phase.set(evt[1])
                elif kind == "error":
                    messagebox.showerror("บอทหยุดทำงาน", evt[1], parent=self.root)
                elif kind == "finished":
                    self._on_bot_finished()
                elif kind == "tool_done":
                    self._on_tool_done(evt[1], evt[2], evt[3], evt[4])
        except queue.Empty:
            pass
        if not self._closing:
            try:
                self._poll_after_id = self.root.after(100, self._poll_queue)
            except tk.TclError:
                pass

    def _tick(self) -> None:
        self._tick_after_id = None
        if self._closing:
            return
        try:
            self._refresh_elapsed()
            self._refresh_state_ui()
        finally:
            if not self._closing:
                try:
                    self._tick_after_id = self.root.after(1000, self._tick)
                except tk.TclError:
                    pass

    def _refresh_elapsed(self) -> None:
        if self.status in ("running", "stopping") and self.run_started is not None:
            elapsed = max(0, int(time.time() - self.run_started))
            self.var_elapsed.set(
                f"{elapsed // 3600:02d}:{(elapsed % 3600) // 60:02d}:{elapsed % 60:02d}"
            )
        else:
            self.var_elapsed.set("—")

    def _refresh_state_ui(self) -> None:
        st = load_state()
        done = {str(x) for x in (st.get("done_ids") or [])}
        if done != self.done_ids:
            self.done_ids = done
            self._refresh_done_marks()
        try:
            idx = int(st.get("current_index", -1))
        except (TypeError, ValueError):
            idx = -1
        cur_id = str(st.get("current_id") or "")
        if idx >= 0 and cur_id:
            self.var_current.set(f"#{idx + 1}  {cur_id}")
        else:
            self.var_current.set("— (ยังไม่เริ่ม / จะเริ่มบัญชีแรก)")
        total = len(self.accounts)
        if total:
            done_now = sum(1 for a in self.accounts if a.id in done)
            self.var_progress.set(f"ทำเสร็จแล้ว {done_now}/{total} บัญชี")
        else:
            self.var_progress.set("— (ยังไม่มีบัญชี)")
        screen = str(st.get("last_screen") or "")
        self.var_step.set(SCREEN_LABELS.get(screen, screen or "—"))

    # ---------------- close
    def _confirm_close_accounts(self) -> bool:
        if not self.accounts_dirty:
            return True
        ans = messagebox.askyesnocancel(
            "บัญชียังไม่บันทึก",
            "มีการแก้ไขรายชื่อบัญชีที่ยังไม่บันทึก — บันทึกก่อนปิดหรือไม่?",
            parent=self.root,
        )
        if ans is None:
            return False
        if ans and not self._save_accounts():
            return False
        return True

    def _shutdown(self) -> None:
        self._closing = True
        for attr in (
            "_poll_after_id",
            "_tick_after_id",
            "_wait_after_id",
            "_dark_after_id",
            "_dark_after_id2",
        ):
            aid = getattr(self, attr, None)
            if aid:
                try:
                    self.root.after_cancel(aid)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _wait_close(self) -> None:
        self._wait_after_id = None
        if self.worker is not None and self.worker.is_alive() and time.time() < self._close_deadline:
            self._wait_after_id = self.root.after(100, self._wait_close)
            return
        if not self._confirm_close_accounts():
            return
        self._shutdown()

    def on_close(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            if self.status == "running":
                if not messagebox.askyesno(
                    "ปิดหน้าต่าง",
                    "บอทกำลังทำงานอยู่ ต้องการหยุดบอทและปิดหรือไม่?",
                    parent=self.root,
                ):
                    return
                self.on_stop()
            self._close_deadline = time.time() + 8.0
            self.var_phase.set("กำลังหยุดก่อนปิดหน้าต่าง...")
            self._wait_close()
            return
        if not self._confirm_close_accounts():
            return
        self._shutdown()


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            # ให้ Windows มองเป็นแอปแยกต่างหาก -> taskbar ใช้ไอคอนของหน้าต่าง (ไม่ใช่ไอคอน pythonw)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "HailHydra.RagnarokBot.GUI"
            )
        except Exception:  # noqa: BLE001
            pass
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    try:
        HailHydraApp(root)
    except Exception as e:  # noqa: BLE001
        try:
            messagebox.showerror("เริ่มโปรแกรมไม่สำเร็จ", str(e))
        finally:
            root.destroy()
        return 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
