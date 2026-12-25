"""อ่านข้อความบนภาพหน้าจอด้วย Windows OCR (Windows.Media.Ocr ผ่าน PowerShell)

ใช้สำหรับหน้าเลือกเซิร์ฟเวอร์ที่ตำแหน่ง/ลำดับการ์ดเปลี่ยนไปตามบัญชี (เช่น บัญชีใหม่ที่ยังไม่มีตัวละคร)
คืนค่าเป็น list ของ dict: {"text": str, "x": int, "y": int, "w": int, "h": int}
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .imgio import imwrite


def _find_ocr_script() -> Path:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        exe_dir = Path(sys.executable).resolve().parent
        candidates += [base / "bot" / "ocr.ps1", exe_dir / "bot" / "ocr.ps1"]
    candidates.append(Path(__file__).with_name("ocr.ps1"))
    for p in candidates:
        if p.is_file():
            return p
    return candidates[0]


_PS_SCRIPT = _find_ocr_script()
_POWERSHELL = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"),
    "System32",
    "WindowsPowerShell",
    "v1.0",
    "powershell.exe",
)
_CREATE_NO_WINDOW = 0x08000000

_last_error = ""


def last_error() -> str:
    return _last_error


def ocr_lines(image, timeout: float = 10.0) -> list[dict]:
    """OCR ภาพ BGR (numpy array) -> รายการบรรทัดข้อความพร้อมกรอบพิกัด"""
    global _last_error
    _last_error = ""
    if image is None or getattr(image, "size", 0) == 0:
        return []
    fd, tmp_path = tempfile.mkstemp(prefix="ro_ocr_", suffix=".png")
    os.close(fd)
    try:
        if not imwrite(tmp_path, image):
            _last_error = "เขียนภาพชั่วคราวไม่สำเร็จ"
            return []
        cp = subprocess.run(
            [
                _POWERSHELL,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(_PS_SCRIPT),
                "-Path",
                tmp_path,
            ],
            capture_output=True,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        raw = (cp.stdout or b"").decode("utf-8", errors="replace").strip()
        if not raw:
            err = (cp.stderr or b"").decode("utf-8", errors="replace").strip()
            _last_error = err[:300] or f"powershell exit {cp.returncode}"
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        result: list[dict] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            result.append(
                {
                    "text": text,
                    "x": int(item.get("x", 0)),
                    "y": int(item.get("y", 0)),
                    "w": int(item.get("w", 0)),
                    "h": int(item.get("h", 0)),
                }
            )
        return result
    except Exception as e:  # noqa: BLE001
        _last_error = f"{type(e).__name__}: {e}"
        return []
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def normalize_text(text: str) -> str:
    """ตัวพิมพ์เล็กและเก็บเฉพาะ a-z0-9 (ไว้เทียบชื่อเซิร์ฟเวอร์ที่ OCR อาจมีช่องว่าง/สัญลักษณ์ปน)"""
    return "".join(ch for ch in str(text).lower() if ("a" <= ch <= "z") or ("0" <= ch <= "9"))
