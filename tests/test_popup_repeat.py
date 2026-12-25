"""ทดสอบกันลูปคลิกป็อปอัป/มือแนะนำที่จับภาพผิดซ้ำจุดเดิมไม่จบ"""

from __future__ import annotations

import logging
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.automation import POPUP_REPEAT_LIMIT, RagnarokBot  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.vision import Match  # noqa: E402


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
    bot.log = logging.getLogger("test.popup_repeat")
    bot.popup_templates = []
    bot.running = True
    bot._stop_requested = False
    bot._item_qty_maxed = False
    bot._item_qty_guard_until = 0.0
    bot._brave_proceed_pressed = False
    bot._brave_proceed_guard_until = 0.0
    bot._brave_cancel_state_seen = False
    bot._popup_repeat_name = None
    bot._popup_repeat_pos = None
    bot._popup_repeat_count = 0
    bot._popup_repeat_warned = False
    return bot, device, vision


class PopupRepeatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = np.zeros((900, 1600, 3), dtype=np.uint8)
        self.match = Match("tutorial_hand_skill_menu", 0.75, 954, 366, 94, 85)

    def test_same_spot_match_is_suppressed_after_limit(self) -> None:
        bot, device, _vision = _make_bot({"tutorial_hand_skill_menu": self.match})

        for _ in range(POPUP_REPEAT_LIMIT):
            self.assertIsNotNone(bot.handle_popups(self.screen))
        self.assertEqual(len(device.taps), POPUP_REPEAT_LIMIT)

        # ครั้งถัดไปที่ยังจับได้จุดเดิมแต่หน้าจอไม่เปลี่ยน -> ต้องข้าม ไม่คลิกซ้ำ
        self.assertIsNone(bot.handle_popups(self.screen))
        self.assertIsNone(bot.handle_popups(self.screen))
        self.assertEqual(len(device.taps), POPUP_REPEAT_LIMIT)

    def test_suppression_resets_when_template_disappears(self) -> None:
        bot, device, vision = _make_bot({"tutorial_hand_skill_menu": self.match})
        for _ in range(POPUP_REPEAT_LIMIT + 1):
            bot.handle_popups(self.screen)
        self.assertEqual(len(device.taps), POPUP_REPEAT_LIMIT)

        vision.matches["tutorial_hand_skill_menu"] = None
        self.assertIsNone(bot.handle_popups(self.screen))

        # กลับมาโผล่อีกครั้ง -> ต้องคลิกได้ใหม่ตามปกติ
        vision.matches["tutorial_hand_skill_menu"] = self.match
        self.assertIsNotNone(bot.handle_popups(self.screen))
        self.assertEqual(len(device.taps), POPUP_REPEAT_LIMIT + 1)

    def test_other_popup_is_still_clicked_while_one_is_suppressed(self) -> None:
        close = Match("popup_close", 0.95, 1400, 60, 60, 60)
        bot, device, _vision = _make_bot(
            {"tutorial_hand_skill_menu": self.match, "popup_close": close}
        )
        bot.popup_templates = ["popup_close"]
        bot._popup_repeat_name = "tutorial_hand_skill_menu"
        bot._popup_repeat_pos = (self.match.x, self.match.y)
        bot._popup_repeat_count = POPUP_REPEAT_LIMIT + 1
        bot._popup_repeat_warned = True

        res = bot.handle_popups(self.screen)
        self.assertIsNotNone(res)
        self.assertEqual(res.name, "popup_close")
        self.assertEqual(len(device.taps), 1)


if __name__ == "__main__":
    unittest.main()
