"""ทดสอบ template v2 (960x540): ขอบเขต, mode, region และ threshold ห้ามต่ำกว่าเดิม"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot import __version__  # noqa: E402
from bot.automation import (  # noqa: E402
    GAME_HEIGHT,
    GAME_WIDTH,
    JIGSAW_SWAPS,
    ResolutionError,
    WISH_PET_POINTS,
    RagnarokBot,
)
from bot.config import Config  # noqa: E402


class TemplateV2Tests(unittest.TestCase):
    def test_version_is_2(self) -> None:
        self.assertTrue(__version__.startswith("2."), __version__)

    def test_all_templates_fit_960x540_and_keep_thresholds(self) -> None:
        baseline = json.loads(
            (ROOT / "tests" / "template_baseline_v1.json").read_text(encoding="utf-8")
        )
        old_templates = baseline["templates"]
        cfg = Config.load()
        for name, info in old_templates.items():
            png = ROOT / "templates" / f"{name}.png"
            self.assertTrue(png.is_file(), f"missing template {name}")
            img = cv2.imread(str(png), cv2.IMREAD_UNCHANGED)
            self.assertIsNotNone(img, name)
            h, w = img.shape[:2]
            self.assertLessEqual(w, GAME_WIDTH, name)
            self.assertLessEqual(h, GAME_HEIGHT, name)

            meta_path = ROOT / "templates" / f"{name}.json"
            meta = {}
            if meta_path.is_file():
                meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
            mode = str(meta.get("mode", "rgb")).lower()
            # template white_text เดิมต้องไม่ถูกเปลี่ยนกลับเป็น rgb; ตัว rgb เดิมอัปเกรดเป็น white_text ได้ถ้าทำให้จับแม่นขึ้น
            if info["mode"] == "white_text":
                self.assertEqual(mode, "white_text", f"{name}: mode changed")
            if mode == "white_text":
                self.assertEqual(img.ndim, 3, f"{name}: white_text must be RGBA")
                self.assertEqual(img.shape[2], 4, f"{name}: white_text must be RGBA")

            threshold = float(meta.get("threshold", cfg.match_threshold))
            self.assertGreaterEqual(
                threshold + 1e-9,
                float(info["threshold"]),
                f"{name}: threshold {threshold} < old {info['threshold']}",
            )
            if "region" in meta:
                x1, y1, x2, y2 = meta["region"]
                self.assertTrue(0 <= x1 < x2 <= GAME_WIDTH, f"{name}: region x {meta['region']}")
                self.assertTrue(0 <= y1 < y2 <= GAME_HEIGHT, f"{name}: region y {meta['region']}")
                self.assertGreaterEqual(x2 - x1, w, f"{name}: region narrower than template")
                self.assertGreaterEqual(y2 - y1, h, f"{name}: region shorter than template")

    def test_hardcoded_points_fit_960x540(self) -> None:
        for name in dir(__import__("bot.automation", fromlist=["*"])):
            if not name.endswith("_POINT"):
                continue
            val = getattr(__import__("bot.automation", fromlist=["*"]), name)
            if isinstance(val, tuple) and len(val) == 2 and all(isinstance(v, int) for v in val):
                x, y = val
                self.assertTrue(0 <= x < GAME_WIDTH and 0 <= y < GAME_HEIGHT, f"{name}={val}")
        for x, y in [p for pair in JIGSAW_SWAPS for p in pair] + WISH_PET_POINTS:
            self.assertTrue(0 <= x < GAME_WIDTH and 0 <= y < GAME_HEIGHT)
        cfg = Config.load()
        x, y = cfg.quest_click_point[:2]
        self.assertTrue(0 <= x < GAME_WIDTH and 0 <= y < GAME_HEIGHT)
        x, y = cfg.dialogue_skip_point[:2]
        self.assertTrue(0 <= x < GAME_WIDTH and 0 <= y < GAME_HEIGHT)

    def test_grab_rejects_large_landscape_resolution(self) -> None:
        bot = RagnarokBot.__new__(RagnarokBot)

        class _Device:
            def screenshot(self):
                import numpy as np

                return np.zeros((900, 1600, 3), dtype=np.uint8)

        bot.device = _Device()
        with self.assertRaises(ResolutionError):
            bot.grab()


if __name__ == "__main__":
    unittest.main()
