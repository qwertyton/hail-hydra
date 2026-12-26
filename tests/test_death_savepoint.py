"""ทดสอบหน้า "ตาย" -> กด "กลับไปยังจุดบันทึก" และ template white_text ใช้งานได้"""

from __future__ import annotations

import logging
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.automation import DEATH_SAVEPOINT_TEMPLATE, RagnarokBot  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.vision import Match, Vision  # noqa: E402


class _FakeDevice:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.taps: list[tuple[int, int]] = []

    def foreground_package(self) -> str:
        return self.cfg.package

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))


class _FakeVision:
    def __init__(self, matches: dict[str, Match | None]):
        self.matches = matches

    def exists(self, name: str) -> bool:
        return name in self.matches

    def find(self, screen, name: str, threshold=None, region=None):
        return self.matches.get(name)

    def click_offset(self, name: str):
        return None


def _make_bot(matches: dict[str, Match | None]):
    cfg = Config()
    cfg.delay_min = 0.0
    cfg.delay_max = 0.0
    device = _FakeDevice(cfg)
    vision = _FakeVision(matches)
    bot = RagnarokBot.__new__(RagnarokBot)
    bot.cfg = cfg
    bot.device = device
    bot.vision = vision
    bot.log = logging.getLogger("test.death_savepoint")
    bot.running = True
    bot._stop_requested = False
    return bot, device, vision


class DeathSavepointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = np.zeros((900, 1600, 3), dtype=np.uint8)
        self.match = Match(DEATH_SAVEPOINT_TEMPLATE, 0.90, 1182, 817, 160, 28)

    def test_clicks_savepoint_button_when_dead(self) -> None:
        bot, device, _vision = _make_bot({DEATH_SAVEPOINT_TEMPLATE: self.match})

        self.assertTrue(bot.handle_death_screen(self.screen))
        self.assertEqual(device.taps, [self.match.center])

    def test_returns_false_when_not_dead(self) -> None:
        bot, device, _vision = _make_bot({DEATH_SAVEPOINT_TEMPLATE: None})

        self.assertFalse(bot.handle_death_screen(self.screen))
        self.assertEqual(device.taps, [])

    def test_template_is_white_text_and_matches_its_region(self) -> None:
        vis = Vision(ROOT / "templates", 0.82)
        self.assertTrue(vis.exists(DEATH_SAVEPOINT_TEMPLATE))
        tpl = vis._load(DEATH_SAVEPOINT_TEMPLATE)
        self.assertEqual(tpl["mode"], "white_text")

        # วางมาสก์ตัวอักษรลงบนจอจำลองที่ตำแหน่งจริง -> ต้อง match ได้ใน region ที่ตั้งไว้
        mask = tpl["img"]
        x, y = self.match.x, self.match.y
        h, w = mask.shape[:2]
        self.screen[y : y + h, x : x + w][mask > 0] = 255
        found = vis.find(self.screen, DEATH_SAVEPOINT_TEMPLATE)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual((found.x, found.y), (x, y))


if __name__ == "__main__":
    unittest.main()
