"""อ่านรายชื่อบัญชีสำหรับ login list (เตรียมไว้สำหรับฟีเจอร์สลับบัญชีอัตโนมัติ)

รองรับ 2 รูปแบบ:
1) accounts.txt — บัญชีละ 1 บรรทัด:  id,pass   (บรรทัดขึ้นต้นด้วย # หรือบรรทัดว่างจะถูกข้าม)
   - ถ้ามีคอลัมน์ที่ 3 เพิ่มมา จะถือเป็น note
   - ตัวอย่าง:
       myemail@example.com,my_password
       other_id,other_pass,บัญชีสำรอง
2) accounts.json (แบบเดิม):
   {
     "accounts": [
       {"name": "main", "id": "your_id", "password": "your_password", "note": "optional"}
     ]
   }

ถ้าไม่ระบุ path และมี accounts.txt อยู่ จะใช้ accounts.txt ก่อน แล้วจึง fallback ไป accounts.json
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path


def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


ROOT = _app_root()
ACCOUNTS_TXT_PATH = ROOT / "accounts.txt"
ACCOUNTS_PATH = ROOT / "accounts.json"  # ชื่อเดิม (json) — คงไว้เพื่อความเข้ากันได้


@dataclass
class Account:
    name: str
    id: str
    password: str
    note: str = ""


def _load_txt(p: Path) -> list[Account]:
    accounts: list[Account] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(",")
        acc_id = parts[0].strip()
        password = parts[1].strip() if len(parts) > 1 else ""
        note = ",".join(parts[2:]).strip() if len(parts) > 2 else ""
        if not acc_id or not password:
            raise ValueError(f"บรรทัดที่ {lineno} ใน {p.name} ต้องเป็นรูปแบบ id,pass (พบ: {raw!r})")
        name = acc_id
        if name in seen:
            # id ซ้ำในไฟล์: ต่อท้ายด้วยลำดับเพื่อไม่ให้ชื่อซ้ำ
            i = 2
            while f"{acc_id}#{i}" in seen:
                i += 1
            name = f"{acc_id}#{i}"
        seen.add(name)
        accounts.append(Account(name=name, id=acc_id, password=password, note=note))
    if not accounts:
        raise ValueError(f"ไม่พบบัญชีใน {p} — เพิ่มบรรทัดรูปแบบ id,pass อย่างน้อย 1 บรรทัด")
    return accounts


def _load_json(p: Path) -> list[Account]:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"ไฟล์ {p} ไม่ใช่ JSON ที่ถูกต้อง: {e}") from e

    items = data.get("accounts") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("ในไฟล์ต้องมีคีย์ 'accounts' เป็นรายการ (list)")

    accounts: list[Account] = []
    seen: set[str] = set()
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"รายการบัญชีที่ {i} ต้องเป็น object")
        name = str(item.get("name") or f"account{i}").strip()
        acc_id = str(item.get("id") or "").strip()
        password = str(item.get("password") or "")
        if not acc_id or not password:
            raise ValueError(f"บัญชีที่ {i} ({name}) ต้องมีทั้ง id และ password")
        if name in seen:
            raise ValueError(f"ชื่อบัญชีซ้ำ: {name}")
        seen.add(name)
        accounts.append(Account(name=name, id=acc_id, password=password, note=str(item.get("note") or "")))
    return accounts


def resolve_accounts_path(path: Path | str | None = None) -> Path:
    """เลือกไฟล์บัญชีที่จะใช้: path ที่ระบุ > accounts.txt > accounts.json"""
    if path:
        return Path(path)
    if ACCOUNTS_TXT_PATH.exists():
        return ACCOUNTS_TXT_PATH
    if ACCOUNTS_PATH.exists():
        return ACCOUNTS_PATH
    raise FileNotFoundError(
        f"ไม่พบไฟล์บัญชี {ACCOUNTS_TXT_PATH.name} หรือ {ACCOUNTS_PATH.name} — "
        f"สร้าง {ACCOUNTS_TXT_PATH.name} แล้วใส่บรรทัดรูปแบบ id,pass"
    )


def load_accounts(path: Path | str | None = None) -> list[Account]:
    p = resolve_accounts_path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"ไม่พบไฟล์บัญชี {p} — สร้างไฟล์แล้วใส่บรรทัดรูปแบบ id,pass"
        )
    if p.suffix.lower() == ".json":
        return _load_json(p)
    return _load_txt(p)


def mask_secret(value: str) -> str:
    if len(value) <= 2:
        return "*" * len(value)
    return value[0] + "*" * (len(value) - 2) + value[-1]
