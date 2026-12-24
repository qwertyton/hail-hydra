"""โหลดค่าตั้งต้นของโปรเจกต์จาก config.json"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path


def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


ROOT = _app_root()
CONFIG_PATH = ROOT / "config.json"


def find_exe(mumu_dir: Path, *names: str) -> Path | None:
    """หา adb.exe / MuMuManager.exe ในโฟลเดอร์ติดตั้ง MuMu (รองรับหลายเวอร์ชัน)"""
    if not mumu_dir.exists():
        return None

    folders: list[Path] = [mumu_dir / "nx_main", mumu_dir / "shell"]
    folders += sorted(mumu_dir.glob("nx_device/*/shell"))
    folders += sorted(mumu_dir.glob("*/shell"))

    for folder in folders:
        for name in names:
            exe = folder / name
            if exe.is_file():
                return exe

    # เผื่อโครงสร้างโฟลเดอร์เปลี่ยนในอนาคต
    for name in names:
        hits = list(mumu_dir.rglob(name))
        if hits:
            return hits[0]
    return None


@dataclass
class Config:
    mumu_dir: str = r"C:\Program Files\Netease\MuMuPlayer"
    instance: int = 0
    adb_port: int | None = None
    package: str = "com.ggv.roworld.aos"
    # เซิร์ฟเวอร์เป้าหมายที่ต้องเลือกหน้า title (แก้ได้ใน config.json)
    server_name: str = "Stormy Knight"
    # แท็บ地區/เซิร์ฟเวอร์ที่จะให้บอทไล่อ่านด้วย OCR (แก้ลำดับ/เพิ่มแท็บได้)
    server_tabs: list[str] = field(default_factory=lambda: ["Prontera", "Morroc", "Geffen"])
    templates_dir: str = "templates"
    screenshots_dir: str = "screenshots"
    logs_dir: str = "logs"
    match_threshold: float = 0.82
    delay_min: float = 0.25
    delay_max: float = 0.6
    # ตัวคูณเวลาหน่วงทั้งหมด (sleep_human) — ยิ่งน้อยยิ่งเร็ว เช่น 0.4 = หน่วง 40% ของค่าเดิม
    sleep_scale: float = 0.4
    # รอระหว่างเช็คซ้ำในลูป burst (วินาที) — ยิ่งน้อยยิ่งตอบสนองไว
    check_interval: float = 0.3
    # ถ้าหน้าจอค้างไม่เปลี่ยนเลยนานเกิน N วินาที -> ปิด/เปิดเกมใหม่ (0 = ปิดฟีเจอร์)
    stuck_timeout: float = 60.0
    # จุดคลิกแผงเควสซ้ายบน (ไว้ auto เดินตามเควส) และระยะเวลารอก่อนคลิกซ้ำ
    quest_click_point: list[int] = field(default_factory=lambda: [230, 285])
    quest_click_interval: float = 2.5
    # จุดคลิกข้อความ "แตะเพื่อข้าม" มุมขวาบน (ใช้ตอนเจอ Chevron บทสนทนา/คัตซีน)
    dialogue_skip_point: list[int] = field(default_factory=lambda: [1495, 40])
    # ลบภาพเก่าใน screenshots/ อัตโนมัติ: เก็บไฟล์ใหม่สุดไม่เกิน N ไฟล์ และลบไฟล์ที่เก่ากว่า D วัน (0 = ไม่จำกัด)
    screenshots_max_files: int = 200
    screenshots_max_age_days: int = 7

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        p = Path(path) if path else CONFIG_PATH
        if not p.exists():
            return cls()
        data = json.loads(p.read_text(encoding="utf-8"))
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path | None = None) -> Path:
        """บันทึกค่าลง config.json (คง key อื่นที่มีอยู่ในไฟล์เดิมไว้) แบบ atomic"""
        p = Path(path) if path else CONFIG_PATH
        data: dict = {}
        if p.exists():
            try:
                loaded = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (json.JSONDecodeError, OSError):
                data = {}
        for key in self.__dataclass_fields__:
            data[key] = getattr(self, key)
        content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".config_", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
            last_err: OSError | None = None
            for attempt in range(5):
                try:
                    os.replace(tmp_name, p)
                    last_err = None
                    break
                except PermissionError as e:
                    last_err = e
                    time.sleep(0.1 * (attempt + 1))
            if last_err is not None:
                raise last_err
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        return p

    @property
    def mumu_path(self) -> Path:
        return Path(self.mumu_dir)

    @property
    def adb_path(self) -> Path:
        exe = find_exe(self.mumu_path, "adb.exe")
        if not exe:
            raise FileNotFoundError(
                f"ไม่พบ adb.exe ใน {self.mumu_path} — ตรวจสอบช่อง mumu_dir ใน config.json"
            )
        return exe

    @property
    def manager_path(self) -> Path:
        exe = find_exe(self.mumu_path, "MuMuManager.exe")
        if not exe:
            raise FileNotFoundError(
                f"ไม่พบ MuMuManager.exe ใน {self.mumu_path} — ตรวจสอบช่อง mumu_dir ใน config.json"
            )
        return exe

    def _resolve(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else ROOT / p

    @property
    def templates_path(self) -> Path:
        p = self._resolve(self.templates_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def screenshots_path(self) -> Path:
        p = self._resolve(self.screenshots_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def logs_path(self) -> Path:
        p = self._resolve(self.logs_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p
