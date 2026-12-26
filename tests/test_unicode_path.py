"""ทดสอบโหลด template จากโฟลเดอร์ที่มีอักษรไทย/Unicode ใน path (เช่น Downloads\\bot เกาอั๊ปเกรดเสื้อ)"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.imgio import imread, imwrite  # noqa: E402
from bot.vision import Vision  # noqa: E402

THAI_DIR = "bot เกาอั๊ปเกรดเสื้อ"


class UnicodePathTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp(prefix="hail_unicode_"))
        self.base = self._tmp / THAI_DIR / "hail-hydra"
        (self.base / "templates").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_imread_imwrite_round_trip(self) -> None:
        img = np.zeros((12, 20, 3), dtype=np.uint8)
        img[:, :, 2] = 255
        path = self.base / "ทดสอบ.png"
        self.assertTrue(imwrite(path, img))
        loaded = imread(path)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.shape, img.shape)

    def test_vision_loads_template_in_thai_path(self) -> None:
        tpl_dir = self.base / "templates"
        shutil.copyfile(ROOT / "templates" / "auto_label_on.png", tpl_dir / "auto_label_on.png")
        shutil.copyfile(ROOT / "templates" / "auto_label_on.json", tpl_dir / "auto_label_on.json")
        vision = Vision(tpl_dir, 0.82)
        info = vision._load("auto_label_on")
        self.assertEqual((info["w"], info["h"]), (35, 11))
        self.assertEqual(info["mode"], "white_text")
        self.assertIsNone(vision.find(np.zeros((200, 300, 3), dtype=np.uint8), "auto_label_on"))


if __name__ == "__main__":
    unittest.main()
