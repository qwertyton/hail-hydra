"""ทดสอบ guard v2: ปุ่มยืนยันสีน้ำเงิน/styles ต่างหน้า และ photo preview close ไม่ให้ false positive"""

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
    FORGE_SOURCE_POPUP_TEMPLATE,
    FORGE_WISHLIST_BTN,
    ITEM_QUANTITY_CONFIRM_TEMPLATE,
    ITEM_QUANTITY_MAX_TEMPLATE,
    PHOTO_PREVIEW_CLOSE,
    RagnarokBot,
)
from bot.config import Config  # noqa: E402
from bot.vision import Match  # noqa: E402


class _FakeDevice:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.taps: list[tuple[int, int]] = []
        self.keys: list[str] = []

    def foreground_package(self) -> str:
        return self.cfg.package

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))

    def key(self, key: str) -> None:
        self.keys.append(key)


class _FakeVision:
    def __init__(self, matches: dict[str, Match | None]):
        self.matches = matches

    def exists(self, name: str) -> bool:
        return name in self.matches

    def find(self, screen, name: str, threshold=None, region=None):
        return self.matches.get(name)

    def click_offset(self, name: str):
        return None


def _make_bot(matches):
    cfg = Config()
    cfg.delay_min = 0.0
    cfg.delay_max = 0.0
    device = _FakeDevice(cfg)
    bot = RagnarokBot.__new__(RagnarokBot)
    bot.cfg = cfg
    bot.device = device
    bot.vision = _FakeVision(matches)
    bot.log = logging.getLogger("test.v2_guards")
    bot.running = True
    bot._stop_requested = False
    bot._item_qty_maxed = False
    bot._item_qty_guard_until = 0.0
    bot._photo_taken = False
    return bot, device


class V2GuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = np.zeros((540, 960, 3), dtype=np.uint8)

    def test_blue_confirm_button_without_max_is_not_item_quantity(self) -> None:
        # เช่นปุ่ม "ใส่การ์ด" ในหน้า Insert Card ที่หน้าตาคล้ายปุ่มยืนยัน
        confirm = Match(ITEM_QUANTITY_CONFIRM_TEMPLATE, 0.86, 710, 410, 98, 29)
        bot, device = _make_bot(
            {ITEM_QUANTITY_CONFIRM_TEMPLATE: confirm, ITEM_QUANTITY_MAX_TEMPLATE: None}
        )
        self.assertIsNone(bot.handle_item_quantity(self.screen))
        self.assertEqual(device.taps, [])

    def test_item_quantity_popup_still_clicks_max_then_confirm(self) -> None:
        confirm = Match(ITEM_QUANTITY_CONFIRM_TEMPLATE, 0.88, 710, 410, 98, 29)
        mx = Match(ITEM_QUANTITY_MAX_TEMPLATE, 0.88, 700, 452, 32, 26)
        bot, device = _make_bot(
            {ITEM_QUANTITY_CONFIRM_TEMPLATE: confirm, ITEM_QUANTITY_MAX_TEMPLATE: mx}
        )
        self.assertIsNotNone(bot.handle_item_quantity(self.screen))
        self.assertEqual(device.taps, [mx.center])
        self.assertTrue(bot._item_qty_maxed)
        ret = bot.handle_item_quantity(self.screen)
        self.assertIsNotNone(ret)
        self.assertEqual(device.taps[-1], confirm.center)

    def test_photo_preview_close_does_not_fire_without_photo_taken(self) -> None:
        close = Match(PHOTO_PREVIEW_CLOSE, 0.89, 840, 39, 38, 38)
        bot, device = _make_bot({PHOTO_PREVIEW_CLOSE: close})
        self.assertFalse(bot.handle_photo_mode(self.screen))
        self.assertEqual(device.taps, [])

    def test_forge_source_popup_is_closed_with_back(self) -> None:
        popup = Match(FORGE_SOURCE_POPUP_TEMPLATE, 1.0, 380, 34, 86, 22)
        bot, device = _make_bot(
            {FORGE_SOURCE_POPUP_TEMPLATE: popup, FORGE_WISHLIST_BTN: None}
        )
        bot._forge_done = False
        self.assertTrue(bot.handle_forge(self.screen))
        self.assertEqual(device.keys, ["back"])

    def test_forge_detected_from_wishlist_button_without_title(self) -> None:
        wishlist = Match(FORGE_WISHLIST_BTN, 1.0, 834, 118, 86, 33)
        bot, device = _make_bot(
            {FORGE_SOURCE_POPUP_TEMPLATE: None, FORGE_WISHLIST_BTN: wishlist}
        )
        bot._forge_done = False
        # title ไม่ match ระหว่างเปลี่ยนหน้า แต่ต้องยังรู้ว่าเป็นหน้า Forge และคลิก Wishlist (ไม่ไปคลิกแผงเควส)
        self.assertTrue(bot.handle_forge(self.screen))
        self.assertEqual(len(device.taps), 1)


if __name__ == "__main__":
    unittest.main()
