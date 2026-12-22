"""บันทึก/อ่าน state ล่าสุดของบอทลง state.json (ให้รู้ว่าค้างอยู่ตรงไหน + บัญชีที่เล่น/สลับบัญชี)

fields:
  current_index : index ใน accounts.txt ของบัญชีที่กำลังเล่น (-1 = ยังไม่เคยสลับ/ไม่รู้)
  current_id    : id ของบัญชีที่กำลังเล่น
  done_ids      : list ของ id ที่เปลี่ยน Class 2 เสร็จแล้ว
  trial_entered_ids : list ของ id ที่เข้า Trial Dungeon (Dungeon ทดสอบสาย) ไปแล้ว 1 ครั้ง (จะไม่เข้าซ้ำ)
  class2_pending: เพิ่งกดยืนยันเปลี่ยน Class 2 แล้ว รอตรวจว่าเข้าสู่หน้าเกมปกติเพื่อถือว่าเสร็จ
  switch_phase  : None | "goto_login" (กำลังจะไปหน้าล็อกอิน) | "after_login" (ล็อกอินแล้วรอเข้าตัวละคร)
  target_index  : index ใน accounts.txt ที่กำลังจะสลับไป
  last_screen   : หน้าจอล่าสุดที่บอทรู้จัก (เช่น title, char_select, login, in_game, class2_done)
  updated_at    : เวลาที่อัปเดตล่าสุด
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path


def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


ROOT = _app_root()
STATE_PATH = ROOT / "state.json"

DEFAULT_STATE: dict = {
    "current_index": -1,
    "current_id": "",
    "done_ids": [],
    "trial_entered_ids": [],
    "class2_pending": False,
    "switch_phase": None,
    "target_index": None,
    "last_screen": "",
    "updated_at": "",
}


def load_state(path: Path | None = None) -> dict:
    p = Path(path) if path else STATE_PATH
    state = dict(DEFAULT_STATE)
    state["done_ids"] = []
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                for k in DEFAULT_STATE:
                    if k in data:
                        state[k] = data[k]
        except (json.JSONDecodeError, OSError):
            pass
    if not isinstance(state.get("done_ids"), list):
        state["done_ids"] = []
    if not isinstance(state.get("trial_entered_ids"), list):
        state["trial_entered_ids"] = []
    return state


def save_state(state: dict, path: Path | None = None) -> dict:
    p = Path(path) if path else STATE_PATH
    out = dict(DEFAULT_STATE)
    out.update({k: state.get(k, DEFAULT_STATE[k]) for k in DEFAULT_STATE})
    out["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def update_state(path: Path | None = None, **changes) -> dict:
    st = load_state(path)
    st.update(changes)
    return save_state(st, path)
