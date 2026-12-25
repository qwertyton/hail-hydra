"""คุยกับ MuMu Player ผ่าน ADB: แคปจอ, แตะ, ปัด, เปิดแอป ฯลฯ"""

from __future__ import annotations

import json
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

from .config import Config
from .imgio import imread

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ข้อความ error ชั่วคราวจาก ADB/MuMu ที่ลองใหม่/ต่อ connection ใหม่แล้วมักหายเอง
_TRANSIENT_ADB_ERRORS = (
    "can't find service",       # เช่น cmd: Can't find service: input (system_server ยังไม่พร้อม/กำลังรีสตาร์ท)
    "device offline",           # อุปกรณ์หลุดชั่วคราว
    "device not found",
    "error: closed",
    "connection reset",
    "broken pipe",
    "protocol fault",
    "no such device",
    "cannot connect",
)


def is_transient_adb_error(message: str) -> bool:
    low = message.lower()
    return any(marker in low for marker in _TRANSIENT_ADB_ERRORS)


class DeviceError(RuntimeError):
    """ติดต่อ MuMu/ADB ไม่ได้ หรือคำสั่งล้มเหลว"""


class MumuDevice:
    def __init__(self, cfg: Config, serial: str | None = None):
        self.cfg = cfg
        self.serial = serial

    # ---------- low level ----------
    def _run(
        self,
        exe: Path,
        args: list[str],
        timeout: float = 30,
        binary: bool = False,
    ) -> bytes:
        if not exe.is_file():
            raise DeviceError(f"ไม่พบไฟล์: {exe}")
        try:
            proc = subprocess.run(
                [str(exe), *args],
                capture_output=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired as e:
            raise DeviceError(f"คำสั่งใช้เวลานานเกิน {timeout}s: {exe.name} {' '.join(args)}") from e
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).decode("utf-8", "replace").strip()
            raise DeviceError(f"{exe.name} {' '.join(args)} ล้มเหลว: {err}")
        return proc.stdout if binary else proc.stdout

    def _text(self, exe: Path, args: list[str], timeout: float = 30) -> str:
        return self._run(exe, args, timeout=timeout).decode("utf-8", "replace").strip()

    def manager(self, *args: str, timeout: float = 30) -> str:
        return self._text(self.cfg.manager_path, list(args), timeout=timeout)

    def adb(self, *args: str, timeout: float = 30, binary: bool = False) -> bytes:
        """รันคำสั่ง adb — ถ้าเจอ error ชั่วคราว (เช่น input service ยังไม่พร้อม/ADB หลุด) ให้ต่อใหม่แล้วลองซ้ำ"""
        last_err: DeviceError | None = None
        for attempt in range(3):
            if not self.serial:
                self.connect()
            try:
                return self._run(
                    self.cfg.adb_path, ["-s", self.serial, *args], timeout=timeout, binary=binary
                )
            except DeviceError as e:
                last_err = e
                if attempt >= 2 or not is_transient_adb_error(str(e)):
                    raise
                time.sleep(0.6 * (attempt + 1))
                self.reconnect(wait=5.0)
        assert last_err is not None
        raise last_err

    def reconnect(self, wait: float = 5.0) -> bool:
        """ต่อ ADB ใหม่หลังหลุดชั่วคราว (คืน True ถ้าต่อกลับได้)"""
        self.serial = None
        try:
            self.connect(wait=wait)
            return True
        except DeviceError:
            return False

    # ---------- MuMu / ADB connection ----------
    def instance_info(self) -> dict:
        out = self.manager("info", "-v", str(self.cfg.instance))
        start, end = out.find("{"), out.rfind("}")
        if start == -1 or end == -1:
            raise DeviceError(f"อ่านข้อมูลจาก MuMuManager ไม่ได้: {out!r}")
        try:
            return json.loads(out[start : end + 1])
        except json.JSONDecodeError as e:
            raise DeviceError(f"แปลง JSON จาก MuMuManager ไม่ได้: {out!r}") from e

    def all_instances(self) -> list[dict]:
        out = self.manager("info", "-v", "all")
        start, end = out.find("{"), out.rfind("}")
        if start == -1 or end == -1:
            raise DeviceError(f"อ่านข้อมูลจาก MuMuManager ไม่ได้: {out!r}")
        data = json.loads(out[start : end + 1])
        return sorted(data.values(), key=lambda x: int(x.get("index", 0)))

    def launch(self, wait: bool = True, timeout: float = 180) -> None:
        """เปิด MuMu instance ตาม config (ถ้ายังไม่เปิด)"""
        info = self.instance_info()
        if not info.get("is_process_started") and not info.get("is_android_started"):
            self.manager("api", "-v", str(self.cfg.instance), "launch_player", timeout=60)
        if not wait:
            return
        # หลังสั่ง launch_player สถานะใน MuMuManager อาจยังไม่เปลี่ยนทันที — รอจน boot เสร็จก่อนต่อ ADB
        deadline = time.time() + max(0.0, timeout)
        while True:
            try:
                if self.instance_info().get("is_process_started"):
                    remaining = max(1.0, deadline - time.time())
                    self.connect(wait=remaining)
                    return
            except DeviceError:
                pass
            if time.time() >= deadline:
                raise DeviceError(
                    f"MuMu instance {self.cfg.instance} ไม่ยอมเริ่มทำงานภายใน {timeout:.0f} วิ"
                )
            time.sleep(1.5)

    def shutdown(self) -> None:
        self.manager("api", "-v", str(self.cfg.instance), "shutdown_player", timeout=60)

    def port(self) -> int:
        if self.cfg.adb_port:
            return int(self.cfg.adb_port)
        info = self.instance_info()
        if not info.get("is_process_started"):
            raise DeviceError(
                f"MuMu instance {self.cfg.instance} ยังไม่เปิดอยู่ — เปิดก่อนด้วยคำสั่ง:\n"
                f"  python bot.py launch\n"
                f'  หรือ "{self.cfg.manager_path}" api -v {self.cfg.instance} launch_player'
            )
        port = info.get("adb_port")
        if not port:
            raise DeviceError("ยังไม่พบ adb_port ของ MuMu — รอให้ emulator บูตเสร็จแล้วลองใหม่")
        return int(port)

    def adb_devices(self) -> dict[str, str]:
        out = self._text(self.cfg.adb_path, ["devices"])
        devices: dict[str, str] = {}
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2:
                devices[parts[0]] = parts[1]
        return devices

    def connect(self, wait: float = 30) -> str:
        """เชื่อม ADB กับ MuMu instance แล้วรอจนสถานะเป็น device"""
        deadline = time.time() + max(0.0, wait)
        addr = ""
        last_err = ""
        while True:
            try:
                port = self.port()
                addr = f"127.0.0.1:{port}"
                out = self._text(self.cfg.adb_path, ["connect", addr], timeout=15)
                if "connected" in out.lower():
                    self.serial = addr
                devices = self.adb_devices()
                state = devices.get(addr)
                if state == "device":
                    self.serial = addr
                    return addr
                if state == "offline":
                    # state ค้างเป็น offline -> ตัดทิ้งแล้ว connect ใหม่รอบหน้า
                    try:
                        self._text(self.cfg.adb_path, ["disconnect", addr], timeout=10)
                    except DeviceError:
                        pass
                    self.serial = None
                    last_err = f"{addr} offline"
                else:
                    # บางเวอร์ชันของ MuMu อาจโผล่เป็น emulator-XXXX แทน
                    for name, st in devices.items():
                        if name.startswith("emulator-") and st == "device":
                            self.serial = name
                            return name
                    last_err = out
            except DeviceError as e:
                last_err = str(e)
            if time.time() >= deadline:
                target = addr or f"instance {self.cfg.instance}"
                raise DeviceError(
                    f"เชื่อม ADB {target} ไม่สำเร็จภายใน {wait:.0f} วิ — "
                    f"ตรวจว่า MuMu บูตเสร็จและเปิด ADB อยู่ ({last_err})"
                )
            time.sleep(1.5)

    def ensure(self) -> str:
        if not self.serial:
            self.connect()
        return self.serial

    # ---------- shell / input ----------
    def shell(self, cmd: str, timeout: float = 20) -> str:
        return self.adb("shell", cmd, timeout=timeout).decode("utf-8", "replace").strip()

    def tap(self, x: int, y: int) -> None:
        self.shell(f"input tap {int(x)} {int(y)}")

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        self.shell(f"input swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)} {int(duration_ms)}")

    def long_press(self, x: int, y: int, duration_ms: int = 600) -> None:
        self.shell(f"input swipe {int(x)} {int(y)} {int(x)} {int(y)} {int(duration_ms)}")

    def key(self, key: str) -> None:
        """กดปุ่ม เช่น back, home, enter (หรือใส่ KEYCODE_ เต็ม ๆ ก็ได้)"""
        key = key.strip()
        code = key.upper() if key.upper().startswith("KEYCODE_") else f"KEYCODE_{key.upper()}"
        self.shell(f"input keyevent {code}")

    def input_text(self, text: str) -> None:
        # input text รองรับแค่ ASCII และใช้ %s แทนช่องว่าง; ต้อง escape สำหรับ shell ด้วย single quote
        payload = text.replace(" ", "%s").replace("'", "'\\''")
        self.shell(f"input text '{payload}'")

    def clear_text(self) -> None:
        """ลบข้อความในช่องกรอกที่โฟกัสอยู่ (Ctrl+A แล้ว Del)"""
        self.shell("input keycombination 113 29; input keyevent 67")

    # ---------- apps / display ----------
    def resolve_launcher_activity(self, package: str) -> str | None:
        """หาชื่อ activity หลักของแพ็กเกจผ่าน cmd package / pm resolve-activity"""
        for cmd in (
            f"cmd package resolve-activity --brief -a android.intent.action.MAIN "
            f"-c android.intent.category.LAUNCHER {package}",
            f"pm resolve-activity --brief -a android.intent.action.MAIN "
            f"-c android.intent.category.LAUNCHER {package}",
        ):
            try:
                out = self.shell(cmd)
            except DeviceError:
                continue
            for line in reversed(out.splitlines()):
                line = line.strip()
                if line.startswith(f"{package}/") and " " not in line:
                    return line
        return None

    def start_app(self, package: str | None = None) -> None:
        pkg = package or self.cfg.package
        errors: list[str] = []
        # 1) วิธีหลัก: am start -n <package/activity> (ทนกว่า monkey บน Android ใหม่ ๆ / MuMu บางเวอร์ชัน)
        comp = self.resolve_launcher_activity(pkg)
        if comp:
            try:
                out = self.shell(f"am start -n {comp}")
                low = out.lower()
                if "error:" not in low and "exception" not in low and "unable to resolve" not in low:
                    return
                errors.append(out)
            except DeviceError as e:
                errors.append(str(e))
        # 2) fallback: monkey (เครื่องเดิมที่ใช้ได้)
        try:
            out = self.shell(f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1")
            low = out.lower()
            if "no activities found" not in low and "monkey aborted" not in low:
                return
            errors.append(out)
        except DeviceError as e:
            errors.append(str(e))
        detail = " | ".join(x.strip().replace("\n", " / ") for x in errors[-1:])[:500]
        raise DeviceError(
            f"เปิดแอป {pkg} ไม่ได้ — ตรวจว่าติดตั้งเกมใน MuMu instance นี้แล้วหรือยัง"
            + (f" ({detail})" if detail else "")
        )

    def list_packages(self, third_party: bool = True) -> list[str]:
        out = self.shell("pm list packages -3" if third_party else "pm list packages")
        pkgs = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.append(line.split(":", 1)[1])
        return sorted(pkgs)

    def current_focus(self) -> str:
        try:
            out = self.shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp' | head -n 4")
            return out
        except DeviceError:
            return ""

    def foreground_package(self) -> str:
        """package ของแอปที่กำลังอยู่หน้าจอ (คืน '' ถ้าอ่านไม่ได้/ยังไม่รู้)"""
        pat = re.compile(r"(?:mCurrentFocus|mFocusedApp)=.*?\s([A-Za-z0-9_.]+)/")
        try:
            out = self.shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp' | head -n 4")
        except DeviceError:
            out = ""
        # เอา mCurrentFocus ก่อน เพราะตรงกับหน้าต่างที่รับอินพุตจริง
        for line in out.splitlines():
            if "mCurrentFocus" in line:
                m = pat.search(line)
                if m:
                    return m.group(1)
        m = pat.search(out)
        if m:
            return m.group(1)
        # fallback: activity ที่ resumed อยู่
        try:
            act = self.shell(
                "dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' | head -n 4"
            )
        except DeviceError:
            return ""
        m = re.search(r"\s([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+", act)
        return m.group(1) if m else ""

    def wm_size(self) -> tuple[int, int]:
        out = self.shell("wm size")
        width = height = 0
        for line in out.splitlines():
            if "size:" in line:
                try:
                    wh = line.split("size:", 1)[1].strip()
                    w, h = wh.lower().split("x")
                    width, height = int(w), int(h)  # override ทีหลังจะทับ physical
                except ValueError:
                    pass
        if not width or not height:
            raise DeviceError(f"อ่านขนาดจอจาก wm size ไม่ได้: {out!r}")
        return width, height

    def display_size(self) -> tuple[int, int]:
        """ขนาดจอปัจจุบันตามแนวที่แสดงจริง (cur=WxH) — ตรงกับขนาดภาพที่แคปได้"""
        try:
            out = self.shell("dumpsys window displays | grep -m1 'cur='")
            m = re.search(r"cur=(\d+)x(\d+)", out)
            if m:
                return int(m.group(1)), int(m.group(2))
        except DeviceError:
            pass
        return self.wm_size()

    # ---------- screenshot ----------
    def screenshot(self) -> np.ndarray:
        """แคปหน้าจอ MuMu เป็นภาพ BGR (numpy array)

        ใช้ screencap แบบ raw (ไม่บีบอัด PNG) เป็นหลัก — เร็วกว่าแบบ -p ประมาณ 2 เท่า
        (ประหยัดเวลา encode/decode PNG) แล้วค่อย fallback ไปแบบ PNG ถ้าอ่าน header ไม่ได้
        """
        try:
            raw = self.adb("exec-out", "screencap", timeout=25, binary=True)
            if len(raw) >= 16:
                w, h, fmt, _colorspace = struct.unpack("<IIII", raw[:16])
                if 0 < w <= 4000 and 0 < h <= 4000 and fmt in (1, 2, 5):
                    need = 16 + int(w) * int(h) * 4
                    if len(raw) >= need:
                        arr = np.frombuffer(raw[16:need], np.uint8).reshape(h, w, 4)
                        if fmt == 5:  # BGRA_8888
                            return cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
                        return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)  # fmt 1=RGBA, 2=RGBX
        except Exception:  # noqa: BLE001 — fallback ไปแบบ PNG
            pass

        png = self.adb("exec-out", "screencap", "-p", timeout=25, binary=True)
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if img is not None:
            return img

        # fallback: เขียนไฟล์ในเครื่องแล้ว pull ออกมา
        remote = "/sdcard/_bot_shot.png"
        self.adb("shell", f"screencap -p {remote}", timeout=25)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            local = Path(tmp.name)
        try:
            self.adb("pull", remote, str(local), timeout=25)
            img = imread(local, cv2.IMREAD_COLOR)
        finally:
            local.unlink(missing_ok=True)
        if img is None:
            raise DeviceError("แคปหน้าจอไม่สำเร็จ (decode PNG ไม่ได้)")
        return img
