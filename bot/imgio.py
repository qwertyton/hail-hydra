"""อ่าน/เขียนภาพที่รองรับ path ภาษาไทย/Unicode บน Windows

cv2.imread / cv2.imwrite ใช้ ANSI code page ของ Windows ทำให้เปิดไฟล์ในโฟลเดอร์
ที่มีตัวอักษรไทย (เช่น C:\\Users\\Admin\\Downloads\\bot เกาอั๊ปเกรดเสื้อ\\...) ไม่ได้
จึงอ่าน/เขียนผ่าน bytes ของ Python (np.fromfile / ndarray.tofile) แล้วใช้
cv2.imdecode / cv2.imencode แทน
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def imread(path: str | Path, flags: int = cv2.IMREAD_COLOR):
    """เหมือน cv2.imread แต่รองรับ path Unicode/ภาษาไทย — คืน None ถ้าเปิดไม่ได้"""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, flags)


def imwrite(path: str | Path, img, ext: str | None = None) -> bool:
    """เหมือน cv2.imwrite แต่รองรับ path Unicode/ภาษาไทย — คืน True ถ้าบันทึกสำเร็จ"""
    p = Path(path)
    suffix = ext or p.suffix or ".png"
    if not suffix.startswith("."):
        suffix = f".{suffix}"
    ok, buf = cv2.imencode(suffix, img)
    if not ok:
        return False
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        buf.tofile(str(p))
    except OSError:
        return False
    return True
