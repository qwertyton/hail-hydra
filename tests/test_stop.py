"""ทดสอบว่า request_stop() หยุด sleep_human ได้เร็ว (ไม่ต้องใช้ MuMu/ADB)"""

from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.automation import RagnarokBot  # noqa: E402
from bot.config import Config  # noqa: E402


class _StubBot(RagnarokBot):
    """ข้าม __init__ ที่ต้องใช้ device/vision/state"""

    def __init__(self) -> None:
        self.cfg = Config()
        self.cfg.delay_min = 5.0
        self.cfg.delay_max = 5.0
        self.cfg.sleep_scale = 1.0
        self.running = True
        self._stop_requested = False


class StopTests(unittest.TestCase):
    def test_request_stop_interrupts_sleep_human_quickly(self) -> None:
        bot = _StubBot()
        timer = threading.Timer(0.15, bot.request_stop)
        timer.start()
        start = time.time()
        bot.sleep_human()  # normally sleeps 5s
        elapsed = time.time() - start
        timer.join()
        self.assertLess(elapsed, 1.0)
        self.assertFalse(bot.running)
        self.assertTrue(bot._stop_requested)

    def test_sleep_human_respects_zero_delay(self) -> None:
        bot = _StubBot()
        bot.cfg.delay_min = 0.0
        bot.cfg.delay_max = 0.0
        start = time.time()
        bot.sleep_human()
        self.assertLess(time.time() - start, 0.2)

    def test_run_loop_does_not_start_when_stop_requested_before_start(self) -> None:
        bot = _StubBot()
        bot.running = False
        bot.request_stop()
        # ต้อง return ทันทีโดยไม่แตะ device/task
        bot.run_loop("quest")
        self.assertFalse(bot.running)


if __name__ == "__main__":
    unittest.main()
