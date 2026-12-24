"""ทดสอบการบันทึก/โหลด accounts และ config (ไม่ต้องใช้ MuMu/ADB)"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.accounts import Account, load_accounts, save_accounts  # noqa: E402
from bot.config import Config  # noqa: E402


class AccountsSaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_txt_round_trip(self) -> None:
        path = self.dir / "accounts.txt"
        accounts = [
            Account(name="a@x.com", id="a@x.com", password="p1", note="main"),
            Account(name="b@x.com", id="b@x.com", password="p2", note=""),
        ]
        save_accounts(accounts, path)
        self.assertEqual(
            path.read_text(encoding="utf-8").splitlines(),
            ["a@x.com,p1,main", "b@x.com,p2"],
        )
        loaded = load_accounts(path)
        self.assertEqual([(a.id, a.password, a.note) for a in loaded],
                         [("a@x.com", "p1", "main"), ("b@x.com", "p2", "")])

    def test_txt_preserves_leading_comments(self) -> None:
        path = self.dir / "accounts.txt"
        path.write_text("# header 1\n# header 2\nold,pass,note\n", encoding="utf-8")
        accounts = [Account(name="new", id="new", password="pw", note="n")]
        save_accounts(accounts, path)
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# header 1\n# header 2\nnew,pw,n\n"))
        self.assertNotIn("old,pass", text)

    def test_json_round_trip(self) -> None:
        path = self.dir / "accounts.json"
        accounts = [Account(name="main", id="id1", password="pw1", note="nk")]
        save_accounts(accounts, path)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(
            data,
            {"accounts": [{"name": "main", "id": "id1", "password": "pw1", "note": "nk"}]},
        )
        loaded = load_accounts(path)
        self.assertEqual(loaded[0].name, "main")
        self.assertEqual(loaded[0].note, "nk")

    def test_rejects_comma_and_newline_in_credentials(self) -> None:
        path = self.dir / "accounts.txt"
        for bad in (
            Account(name="x", id="a,b", password="p"),
            Account(name="x", id="a", password="p,q"),
            Account(name="x", id="a\nb", password="p"),
        ):
            with self.assertRaises(ValueError):
                save_accounts([bad], path)

    def test_rejects_empty_list_or_missing_fields(self) -> None:
        path = self.dir / "accounts.txt"
        with self.assertRaises(ValueError):
            save_accounts([], path)
        with self.assertRaises(ValueError):
            save_accounts([Account(name="x", id="", password="p")], path)
        with self.assertRaises(ValueError):
            save_accounts([Account(name="x", id="a", password="")], path)

    def test_does_not_leave_temp_files(self) -> None:
        path = self.dir / "accounts.txt"
        save_accounts([Account(name="a", id="a", password="p")], path)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["accounts.txt"])


class ConfigSaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_save_preserves_unknown_keys(self) -> None:
        path = self.dir / "config.json"
        path.write_text(
            json.dumps({"instance": 3, "custom_key": {"a": 1}}, ensure_ascii=False),
            encoding="utf-8",
        )
        cfg = Config.load(path)
        cfg.instance = 5
        cfg.server_tabs = ["A", "B"]
        cfg.save(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["instance"], 5)
        self.assertEqual(data["custom_key"], {"a": 1})
        self.assertEqual(data["server_tabs"], ["A", "B"])
        self.assertEqual(data["package"], cfg.package)
        self.assertEqual(Config.load(path).instance, 5)

    def test_save_creates_new_file(self) -> None:
        path = self.dir / "new" / "config.json"
        cfg = Config()
        cfg.instance = 2
        cfg.save(path)
        self.assertTrue(path.exists())
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["instance"], 2)

    def test_save_recovers_from_corrupt_json(self) -> None:
        path = self.dir / "config.json"
        path.write_text("{not json", encoding="utf-8")
        cfg = Config()
        cfg.save(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["package"], cfg.package)


class GuiSettingsValidationTests(unittest.TestCase):
    def _valid_values(self) -> dict[str, str]:
        from gui import values_from_config

        return values_from_config(Config())

    def test_values_and_parse_round_trip(self) -> None:
        from gui import settings_from_values, values_from_config

        cfg = Config()
        cfg.adb_port = None
        cfg.quest_click_point = [230, 285]
        cfg.server_tabs = ["Prontera", "Morroc"]
        raw = values_from_config(cfg)
        self.assertEqual(raw["adb_port"], "")
        self.assertEqual(raw["quest_click_point"], "230, 285")
        parsed = settings_from_values(raw, base=cfg)
        self.assertEqual(parsed.quest_click_point, [230, 285])
        self.assertEqual(parsed.server_tabs, ["Prontera", "Morroc"])
        self.assertIsNone(parsed.adb_port)
        self.assertEqual(parsed.mumu_dir, cfg.mumu_dir)

    def test_invalid_values_raise_value_error(self) -> None:
        from gui import settings_from_values

        cases = [
            ("mumu_dir", ""),
            ("instance", "-1"),
            ("instance", "abc"),
            ("adb_port", "70000"),
            ("adb_port", "x"),
            ("server_tabs", " , "),
            ("match_threshold", "0"),
            ("match_threshold", "1.5"),
            ("sleep_scale", "0.01"),
            ("delay_min", "-1"),
            ("delay_max", "-0.5"),
            ("check_interval", "0"),
            ("stuck_timeout", "-1"),
            ("quest_click_point", "1,2,3"),
            ("quest_click_point", "a,b"),
            ("dialogue_skip_point", "10"),
            ("screenshots_max_files", "-1"),
            ("screenshots_max_age_days", "-1"),
        ]
        for key, bad in cases:
            with self.subTest(key=key, bad=bad):
                raw = self._valid_values()
                raw[key] = bad
                with self.assertRaises(ValueError):
                    settings_from_values(raw)

    def test_delay_max_must_be_at_least_delay_min(self) -> None:
        from gui import settings_from_values

        raw = self._valid_values()
        raw["delay_min"] = "2.0"
        raw["delay_max"] = "1.0"
        with self.assertRaises(ValueError):
            settings_from_values(raw)


if __name__ == "__main__":
    unittest.main()
