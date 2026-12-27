"""ทดสอบเควส 'ลองขัดขืนดู': ต้องไม่แตะไอเทมธนูซ้ำระหว่างรอป็อปอัป แล้วจึงกด 'แทนที่'"""

from __future__ import annotations

import logging
import sys
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.automation import (  # noqa: E402
    BACK_ARROW_POINT,
    INVENTORY_BOW_EQUIPPED_TEMPLATE,
    INVENTORY_BOW_TEMPLATE,
    INVENTORY_EQUIP_REPLACE_TEMPLATE,
    INVENTORY_GEAR_TAB_POINT,
    INVENTORY_TITLE_TEMPLATE,
    RESIST_BOW_MIN_SCORE,
    RESIST_REPLACE_MIN_SCORE,
    RESIST_SOLDIER_QUEST_TEMPLATE,
    RagnarokBot,
)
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
        self.finds: list[tuple[str, float | None]] = []

    def exists(self, name: str) -> bool:
        return name in self.matches

    def find(self, screen, name: str, threshold=None, region=None):
        self.finds.append((name, threshold))
        m = self.matches.get(name)
        if m is None:
            return None
        thr = 0.82 if threshold is None else float(threshold)
        return m if m.score >= thr else None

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
    bot.log = logging.getLogger("test.resist_soldier")
    bot.running = True
    bot._stop_requested = False
    bot._resist_active = True
    bot._resist_bow_ready = False
    bot._resist_miss = 0
    bot._resist_taps = 0
    bot._resist_bow_tap_at = 0.0
    bot._resist_replace_tap_at = 0.0
    bot.sleep_human = lambda *a, **k: None  # type: ignore[method-assign]
    return bot, device, vision


class ResistSoldierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = np.zeros((900, 1600, 3), dtype=np.uint8)
        self.inv_title = Match(INVENTORY_TITLE_TEMPLATE, 0.99, 25, 18, 190, 62)
        self.quest = Match(RESIST_SOLDIER_QUEST_TEMPLATE, 0.99, 88, 288, 94, 24)
        self.bow_plain = Match(INVENTORY_BOW_TEMPLATE, 0.97, 1123, 214, 88, 90)
        self.bow_selected = Match(INVENTORY_BOW_TEMPLATE, 0.89, 1123, 214, 88, 90)
        self.replace = Match(INVENTORY_EQUIP_REPLACE_TEMPLATE, 1.00, 975, 130, 200, 62)
        self.equipped = Match(INVENTORY_BOW_EQUIPPED_TEMPLATE, 1.00, 78, 436, 84, 86)

    def _matches(self, **overrides):
        base: dict[str, Match | None] = {
            INVENTORY_TITLE_TEMPLATE: self.inv_title,
            RESIST_SOLDIER_QUEST_TEMPLATE: self.quest,
            INVENTORY_BOW_TEMPLATE: self.bow_plain,
            INVENTORY_EQUIP_REPLACE_TEMPLATE: None,
            INVENTORY_BOW_EQUIPPED_TEMPLATE: None,
        }
        base.update(overrides)
        return base

    def test_waits_for_popup_instead_of_retapping_bow_tile(self) -> None:
        bot, device, vision = _make_bot(self._matches())

        # รอบแรก: แตะไอเทมธนูเพื่อเปิดรายละเอียด
        self.assertTrue(bot.handle_resist_soldier(self.screen))
        self.assertEqual(device.taps, [self.bow_plain.center])
        self.assertGreater(bot._resist_bow_tap_at, 0.0)
        self.assertTrue(
            any(
                name == INVENTORY_BOW_TEMPLATE and thr == RESIST_BOW_MIN_SCORE
                for name, thr in vision.finds
            )
        )

        # ระหว่างรอป็อปอัปขึ้น: ไอเทมถูกเลือก (คะแนนลดลง) ต้องไม่แตะซ้ำเพราะจะไปโดนปุ่มในเมนู
        vision.matches[INVENTORY_BOW_TEMPLATE] = self.bow_selected
        self.assertTrue(bot.handle_resist_soldier(self.screen))
        self.assertEqual(device.taps, [self.bow_plain.center])

        # ป็อปอัปนิ่งแล้ว -> กด "แทนที่" (ห้ามสลับแท็บ Gear)
        bot, device, vision = _make_bot(
            self._matches(
                **{
                    INVENTORY_BOW_TEMPLATE: self.bow_selected,
                    INVENTORY_EQUIP_REPLACE_TEMPLATE: self.replace,
                }
            )
        )
        bot._resist_bow_tap_at = time.time() - 4.0
        self.assertTrue(bot.handle_resist_soldier(self.screen))
        self.assertEqual(device.taps, [self.replace.center])

        # หลังกด "แทนที่" แล้ว ยังไม่เห็นธนูสวมอยู่ -> ห้ามกดซ้ำทันที (รอเกมประมวลผล)
        self.assertTrue(bot.handle_resist_soldier(self.screen))
        self.assertEqual(device.taps, [self.replace.center])

        # เกมสวมธนูให้แล้ว -> ปิดกระเป๋าด้วยลูกศรย้อนกลับ
        vision.matches[INVENTORY_EQUIP_REPLACE_TEMPLATE] = None
        vision.matches[INVENTORY_BOW_EQUIPPED_TEMPLATE] = self.equipped
        self.assertTrue(bot.handle_resist_soldier(self.screen))
        self.assertTrue(bot._resist_bow_ready)
        last_x, last_y = device.taps[-1]
        self.assertLessEqual(abs(last_x - BACK_ARROW_POINT[0]), 5)
        self.assertLessEqual(abs(last_y - BACK_ARROW_POINT[1]), 5)

    def test_replace_requires_stable_button_score(self) -> None:
        # ปุ่ม "แทนที่" ระหว่างแอนิเมชันมีคะแนนต่ำ ต้องไม่กด (กดไม่ติด)
        fading = Match(INVENTORY_EQUIP_REPLACE_TEMPLATE, 0.85, 975, 130, 200, 62)
        bot, device, _vision = _make_bot(
            self._matches(
                **{
                    INVENTORY_BOW_TEMPLATE: self.bow_selected,
                    INVENTORY_EQUIP_REPLACE_TEMPLATE: fading,
                }
            )
        )
        bot._resist_bow_tap_at = time.time() - 4.0
        self.assertTrue(bot.handle_resist_soldier(self.screen))
        self.assertEqual(device.taps, [])
        self.assertNotEqual(self.replace.center, INVENTORY_GEAR_TAB_POINT)
        self.assertGreaterEqual(RESIST_REPLACE_MIN_SCORE, 0.95)


if __name__ == "__main__":
    unittest.main()
