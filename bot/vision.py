"""ค้นหาภาพบนจอด้วย OpenCV template matching"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .imgio import imread


@dataclass
class Match:
    name: str
    score: float
    x: int
    y: int
    w: int
    h: int

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2

    @property
    def rect(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.w, self.h

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"Match({self.name!r}, score={self.score:.3f}, center={self.center})"


class Vision:
    def __init__(self, templates_dir: Path, threshold: float = 0.82):
        self.templates_dir = Path(templates_dir)
        self.threshold = float(threshold)
        self._cache: dict[str, dict] = {}

    # ---------- templates ----------
    def resolve(self, name: str) -> Path | None:
        candidates = [Path(name)]
        for ext in ("", ".png", ".jpg", ".jpeg", ".bmp"):
            candidates.append(self.templates_dir / (name if not ext else f"{name}{ext}"))
        for c in candidates:
            if c.is_file():
                return c
        return None

    def exists(self, name: str) -> bool:
        return self.resolve(name) is not None

    def template_names(self) -> list[str]:
        if not self.templates_dir.exists():
            return []
        exts = {".png", ".jpg", ".jpeg", ".bmp"}
        return sorted(p.stem for p in self.templates_dir.iterdir() if p.suffix.lower() in exts)

    def _load(self, name: str) -> dict:
        if name in self._cache:
            return self._cache[name]
        path = self.resolve(name)
        if path is None:
            raise FileNotFoundError(
                f"ไม่พบ template '{name}' ใน {self.templates_dir} — สร้างก่อนด้วย: python bot.py pick {name}"
            )
        # sidecar JSON ข้างไฟล์ template ใช้กำหนดโหมด/threshold เฉพาะตัว เช่น
        #   {"mode": "white_text"}  หรือ  {"threshold": 0.72}
        mode = "rgb"
        template_threshold = None
        template_region = None
        template_click_offset = None
        # ค่าเกณฑ์มาสก์ white_text (ปรับเฉพาะ template ได้ เช่น ตัวอักษรบางบนฉากสว่าง)
        mask_min = 180
        mask_spread = 40
        # จับแบบภาพขาวดำ (เร็วขึ้น ~3 เท่า เหมาะกับ template เล็กที่ต้องสแกนทั้งจอ)
        gray_match = False
        meta_path = path.with_suffix(".json")
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
                mode = str(meta.get("mode", "rgb")).lower()
                if meta.get("threshold") is not None:
                    template_threshold = float(meta["threshold"])
                if meta.get("region") is not None:
                    r = meta["region"]
                    if isinstance(r, (list, tuple)) and len(r) == 4:
                        template_region = tuple(int(float(v)) for v in r)
                if meta.get("click_offset") is not None:
                    c = meta["click_offset"]
                    if isinstance(c, (list, tuple)) and len(c) == 2:
                        template_click_offset = (int(float(c[0])), int(float(c[1])))
                if meta.get("mask_min") is not None:
                    mask_min = int(meta["mask_min"])
                if meta.get("mask_spread") is not None:
                    mask_spread = int(meta["mask_spread"])
                if meta.get("gray"):
                    gray_match = True
            except (json.JSONDecodeError, OSError, TypeError, ValueError):
                mode = "rgb"
                template_threshold = None
                template_region = None
                template_click_offset = None
                mask_min = 180
                mask_spread = 40
                gray_match = False

        raw = imread(path, cv2.IMREAD_UNCHANGED)
        if raw is None:
            raise ValueError(f"เปิดไฟล์ template ไม่ได้: {path}")
        if raw.ndim == 2:
            raw = cv2.cvtColor(raw, cv2.COLOR_GRAY2BGR)

        mask = None
        has_alpha = raw.shape[2] == 4
        if mode == "white_text":
            # template แบบตัวอักษรสีขาวบนพื้นหลังยุ่ง ๆ: PNG ต้องมี alpha เป็นมาสก์ตัวอักษร
            if not has_alpha:
                raise ValueError(f"template โหมด white_text ต้องเป็น PNG แบบ RGBA: {path}")
            raw = ((raw[:, :, 3] > 127).astype(np.uint8)) * 255
        else:
            if has_alpha:
                alpha = raw[:, :, 3]
                if int(alpha.min()) < 250:  # มีส่วนโปร่งใส -> ใช้ alpha เป็น mask
                    mask = (alpha > 127).astype(np.uint8) * 255
                raw = raw[:, :, :3]

        if gray_match and mode != "white_text":
            if raw.ndim == 3:
                raw = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
            mask = None

        info = {
            "path": path,
            "img": raw,
            "mask": mask,
            "w": raw.shape[1],
            "h": raw.shape[0],
            "has_alpha": has_alpha,
            "mode": mode,
            "threshold": template_threshold,
            "region": template_region,
            "click_offset": template_click_offset,
            "mask_min": mask_min,
            "mask_spread": mask_spread,
            "gray": gray_match,
        }
        self._cache[name] = info
        return info

    def clear_cache(self) -> None:
        self._cache.clear()

    # ---------- matching ----------
    @staticmethod
    def _crop_region(
        screen: np.ndarray, region: tuple[int, int, int, int] | None
    ) -> tuple[np.ndarray, int, int]:
        if region is None:
            return screen, 0, 0
        x1, y1, x2, y2 = region
        h, w = screen.shape[:2]
        x1, y1 = max(0, int(x1)), max(0, int(y1))
        x2, y2 = min(w, int(x2)), min(h, int(y2))
        if x2 <= x1 or y2 <= y1:
            # region อยู่นอกจอทั้งหมด (เช่น จอชั่วคราวเป็นแนวตั้ง 900x1600 ตอนเกมกำลังโหลด/หมุนจอ)
            # -> ถือว่าไม่พบ template ไม่ควร throw จนบอทพัง
            return screen[0:0, 0:0], 0, 0
        return screen[y1:y2, x1:x2], x1, y1

    def _effective_threshold(self, tpl: dict, threshold: float | None) -> float:
        if threshold is not None:
            return float(threshold)
        if tpl.get("threshold") is not None:
            return float(tpl["threshold"])
        return self.threshold

    def threshold_for(self, name: str, threshold: float | None = None) -> float:
        """threshold ที่จะใช้จริงกับ template นี้ (args > sidecar json > global)"""
        return self._effective_threshold(self._load(name), threshold)

    def click_offset(self, name: str) -> tuple[int, int] | None:
        """จุดคลิกแบบออฟเซตจากมุมซ้ายบนของ template (ถ้ามีใน sidecar json)"""
        return self._load(name).get("click_offset")

    @staticmethod
    def white_mask(img: np.ndarray, mask_min: int = 180, mask_spread: int = 40) -> np.ndarray:
        """สกัดพิกเซลสีขาว/เทาอ่อน (ตัวอักษร) ออกจากภาพ เป็นภาพขาว-ดำ 1 ช่อง"""
        a = img.astype(np.int16)
        mn = a.min(axis=2)
        mx = a.max(axis=2)
        # เข้มขึ้นกว่าเดิม (เดิม 120/70) เพื่อไม่ให้ท้องฟ้า/เมฆสีอ่อนกลืนกับตัวอักษรขาวตอนอยู่กลางแดด
        return ((mn > mask_min) & ((mx - mn) < mask_spread)).astype(np.uint8) * 255

    def _match_map(
        self, screen: np.ndarray, tpl: dict, region: tuple[int, int, int, int] | None
    ) -> tuple[np.ndarray, int, int, int, int]:
        cropped, ox, oy = self._crop_region(screen, region)
        th, tw = tpl["h"], tpl["w"]
        ch, cw = cropped.shape[:2]
        if ch == 0 or cw == 0 or th > ch or tw > cw:
            return np.empty((0, 0), np.float32), ox, oy, 0, 0
        if tpl["mode"] == "white_text":
            # เทียบ "รูปร่าง" ของตัวอักษรสีขาวในภาพ กับมาสก์ของ template
            masked = self.white_mask(cropped, tpl.get("mask_min", 180), tpl.get("mask_spread", 40))
            res = cv2.matchTemplate(masked, tpl["img"], cv2.TM_CCOEFF_NORMED)
        elif tpl.get("gray"):
            # จับแบบขาวดำ (เร็วขึ้น ~3 เท่า สำหรับ template เล็กที่สแกนทั้งจอ)
            gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY) if cropped.ndim == 3 else cropped
            res = cv2.matchTemplate(gray, tpl["img"], cv2.TM_CCOEFF_NORMED)
        elif tpl["mask"] is not None:
            res = cv2.matchTemplate(cropped, tpl["img"], cv2.TM_CCORR_NORMED, mask=tpl["mask"])
        else:
            res = cv2.matchTemplate(cropped, tpl["img"], cv2.TM_CCOEFF_NORMED)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        return res.astype(np.float32), ox, oy, tw, th

    def find(
        self,
        screen: np.ndarray,
        name: str,
        threshold: float | None = None,
        region: tuple[int, int, int, int] | None = None,
    ) -> Match | None:
        tpl = self._load(name)
        thr = self._effective_threshold(tpl, threshold)
        if region is None:
            region = tpl.get("region")
        res, ox, oy, tw, th = self._match_map(screen, tpl, region)
        if res.size == 0:
            return None
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val < thr:
            return None
        return Match(name, float(max_val), ox + max_loc[0], oy + max_loc[1], tw, th)

    def find_all(
        self,
        screen: np.ndarray,
        name: str,
        threshold: float | None = None,
        region: tuple[int, int, int, int] | None = None,
        limit: int = 20,
        overlap: float = 0.3,
    ) -> list[Match]:
        tpl = self._load(name)
        thr = self._effective_threshold(tpl, threshold)
        if region is None:
            region = tpl.get("region")
        res, ox, oy, tw, th = self._match_map(screen, tpl, region)
        if res.size == 0:
            return []
        ys, xs = np.where(res >= thr)
        if len(xs) == 0:
            return []
        order = np.argsort(-res[ys, xs])
        matches: list[Match] = []
        for i in order:
            x, y = int(xs[i]) + ox, int(ys[i]) + oy
            cand = Match(name, float(res[ys[i], xs[i]]), x, y, tw, th)
            if any(self._overlap(cand, m) > overlap for m in matches):
                continue
            matches.append(cand)
            if len(matches) >= limit:
                break
        return matches

    @staticmethod
    def _overlap(a: Match, b: Match) -> float:
        ix1, iy1 = max(a.x, b.x), max(a.y, b.y)
        ix2, iy2 = min(a.x + a.w, b.x + b.w), min(a.y + a.h, b.y + b.h)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        inter = (ix2 - ix1) * (iy2 - iy1)
        return inter / float(min(a.w * a.h, b.w * b.h))

    def wait_for(
        self,
        grab,
        name: str,
        timeout: float = 10.0,
        interval: float = 0.5,
        threshold: float | None = None,
        region: tuple[int, int, int, int] | None = None,
    ) -> tuple[Match | None, np.ndarray]:
        """แคปจอซ้ำ ๆ (ผ่านฟังก์ชัน grab) จนเจอ template หรือหมดเวลา"""
        import time

        deadline = time.time() + max(0.0, timeout)
        screen = None
        while True:
            screen = grab()
            m = self.find(screen, name, threshold=threshold, region=region)
            if m is not None or time.time() >= deadline:
                return m, screen
            time.sleep(interval)

    # ---------- debug ----------
    @staticmethod
    def annotate(screen: np.ndarray, matches: list[Match]) -> np.ndarray:
        out = screen.copy()
        thickness = max(1, round(min(out.shape[:2]) / 540))
        font_scale = max(0.45, min(out.shape[:2]) / 2200)
        for m in matches:
            color = (0, 220, 0)
            cv2.rectangle(out, (m.x, m.y), (m.x + m.w, m.y + m.h), color, thickness)
            label = f"{m.name} {m.score:.2f}"
            cv2.putText(
                out,
                label,
                (m.x, max(16, m.y - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                font_scale,
                (0, 0, 0),
                thickness + 2,
                cv2.LINE_AA,
            )
            cv2.putText(
                out,
                label,
                (m.x, max(16, m.y - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                font_scale,
                color,
                thickness,
                cv2.LINE_AA,
            )
        return out
