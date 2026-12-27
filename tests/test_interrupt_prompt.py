"""ทดสอบปุ่ม 'ขัดจังหวะ' ลอยกลางจอ (ต้องกดทันทีที่โผล่)"""

from __future__ import annotations

import logging
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.automation import (  # noqa: E402
    INTERACT_TEMPLATE,
    INTERRUPT_PROMPT_TEMPLATE,
    RagnarokBot,
)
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
        if name == INTERRUPT_PROMPT_TEMPLATE:
            return (21, 13)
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
    bot.log = logging.getLogger("test.interrupt_prompt")
    bot.running = True
    bot._stop_requested = False
    return bot, device, vision


class InterruptPromptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = np.zeros((900, 1600, 3), dtype=np.uint8)
        self.match = Match(INTERRUPT_PROMPT_TEMPLATE, 0.90, 949, 482, 87, 25)

    def test_template_is_white_text_and_matches_its_region(self) -> None:
        vis = Vision(ROOT / "templates", 0.82)
        self.assertTrue(vis.exists(INTERRUPT_PROMPT_TEMPLATE))
        tpl = vis._load(INTERRUPT_PROMPT_TEMPLATE)
        self.assertEqual(tpl["mode"], "white_text")

        mask = tpl["img"]
        x, y = self.match.x, self.match.y
        h, w = mask.shape[:2]
        self.screen[y : y + h, x : x + w][mask > 0] = 255
        found = vis.find(self.screen, INTERRUPT_PROMPT_TEMPLATE)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual((found.x, found.y), (x, y))
        self.assertGreaterEqual(found.score, 0.99)

    def test_clicks_interrupt_prompt_with_offset(self) -> None:
        bot, device, _vision = _make_bot({INTERRUPT_PROMPT_TEMPLATE: self.match})

        self.assertTrue(bot.handle_interrupt_prompt(self.screen))
        self.assertEqual(device.taps, [(949 + 21, 482 + 13)])

    def test_interrupt_prompt_returns_false_when_not_visible(self) -> None:
        bot, device, _vision = _make_bot(
            {INTERRUPT_PROMPT_TEMPLATE: None, INTERACT_TEMPLATE: self.match}
        )

        self.assertFalse(bot.handle_interrupt_prompt(self.screen))
        self.assertEqual(device.taps, [])

    def test_old_interact_pill_still_clicks_center(self) -> None:
        pill = Match(INTERACT_TEMPLATE, 0.85, 1000, 500, 26, 60)
        bot, device, _vision = _make_bot(
            {INTERRUPT_PROMPT_TEMPLATE: None, INTERACT_TEMPLATE: pill}
        )

        self.assertTrue(bot.handle_interact(self.screen))
        self.assertEqual(device.taps, [pill.center])


if __name__ == "__main__":
    unittest.main()
