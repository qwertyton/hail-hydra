"""ทดสอบ flow เริ่ม/หยุดบอทของ GUI โดยใช้ device/bot จำลอง (ไม่ต้องมี MuMu)"""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import tkinter as tk

    _probe = tk.Tk()
    _probe.destroy()
    TK_OK = True
except Exception:  # noqa: BLE001
    TK_OK = False

if TK_OK:
    import gui
    from bot.accounts import load_accounts


class _FakeDevice:
    def __init__(self, cfg):
        self.cfg = cfg
        self.serial = "127.0.0.1:7555"

    def connect(self, wait=15.0):
        return self.serial

    def display_size(self):
        return (1600, 900)


_FAKE_BOTS: list = []


class _FakeBot:
    def __init__(self, dev, vision, cfg):
        self.dev = dev
        self.vision = vision
        self.cfg = cfg
        self.running = False
        self._stop_requested = False
        self.stop_calls = 0
        self.run_calls: list[tuple[str, int | None]] = []
        self.switch_calls: list[int] = []
        _FAKE_BOTS.append(self)

    def start_account_switch(self, target_index=None, reason=""):
        self.switch_calls.append(target_index)
        return True

    def request_stop(self):
        self.stop_calls += 1
        self._stop_requested = True
        self.running = False

    def run_loop(self, task="quest", max_cycles=None):
        self.run_calls.append((task, max_cycles))
        self.running = True
        remaining = max_cycles if max_cycles is not None else 10**9
        sentinel = 0
        # ทีละ ~0.02 วินาที; ถ้ามี max_cycles ให้จบเองเหมือนบอทจริง
        while self.running and not self._stop_requested and sentinel < remaining:
            sentinel += 1
            time.sleep(0.02)


class _FakeVision:
    def __init__(self, *args, **kwargs):
        pass

    def template_names(self):
        return ["t1"]


@unittest.skipUnless(TK_OK, "Tkinter ใช้งานไม่ได้ในสภาพแวดล้อมนี้")
class GuiFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        _FAKE_BOTS.clear()
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.accounts_path = self.dir / "accounts.txt"
        self.accounts_path.write_text(
            "user1,pass1,หลัก\nuser2,pass2,สำรอง\n", encoding="utf-8"
        )

        self._patches = [
            mock.patch.object(gui, "MumuDevice", _FakeDevice),
            mock.patch.object(gui, "RagnarokBot", _FakeBot),
            mock.patch.object(gui, "Vision", _FakeVision),
            mock.patch.object(gui, "prune_screenshots", lambda cfg: 0),
            mock.patch.object(gui, "resolve_accounts_path", lambda path=None: self.accounts_path),
            mock.patch.object(gui, "load_accounts", lambda path=None: load_accounts(self.accounts_path)),
            mock.patch.object(gui.messagebox, "showerror"),
            mock.patch.object(gui.messagebox, "showwarning"),
            mock.patch.object(gui.messagebox, "showinfo"),
            mock.patch.object(gui.messagebox, "askyesno", return_value=True),
            mock.patch.object(gui.messagebox, "askyesnocancel", return_value=True),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

        self.root = tk.Tk()
        self.root.withdraw()
        self.app = gui.HailHydraApp(self.root)
        self.pump(0.15)

    def tearDown(self) -> None:
        try:
            self.app._shutdown()
        except Exception:  # noqa: BLE001
            try:
                self.root.destroy()
            except Exception:  # noqa: BLE001
                pass
        self._tmp.cleanup()

    def pump(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            self.root.update_idletasks()
            self.root.update()
            time.sleep(0.01)

    def _wait_until(self, predicate, timeout: float = 5.0) -> None:
        end = time.time() + timeout
        while time.time() < end:
            self.root.update_idletasks()
            self.root.update()
            if predicate():
                return
            time.sleep(0.02)
        self.fail("หมดเวลารอเงื่อนไข")

    def test_start_and_stop_continuous(self) -> None:
        self.assertEqual(self.app.status, "idle")
        self.app.on_start()
        self._wait_until(lambda: bool(_FAKE_BOTS) and bool(_FAKE_BOTS[0].run_calls))
        bot = _FAKE_BOTS[0]
        self.assertEqual(self.app.status, "running")
        self.assertEqual(bot.run_calls, [("quest", None)])
        self.assertEqual(bot.switch_calls, [])
        self.assertEqual(self.app.start_btn.cget("state"), "disabled")
        self.assertEqual(self.app.stop_btn.cget("state"), "normal")
        self.assertTrue(self.app.settings_save_btn.instate(["disabled"]))

        self.app.on_stop()
        self.assertEqual(self.app.status, "stopping")
        self._wait_until(lambda: self.app.status == "idle")
        self.assertEqual(bot.stop_calls, 1)
        self.assertIsNone(self.app.worker)
        self.assertEqual(self.app.start_btn.cget("state"), "normal")
        self.assertEqual(self.app.stop_btn.cget("state"), "disabled")
        self.assertFalse(self.app.settings_save_btn.instate(["disabled"]))
        gui.messagebox.showerror.assert_not_called()
        gui.messagebox.showwarning.assert_not_called()

    def test_cycles_mode_passes_max_cycles(self) -> None:
        self.app.run_mode_var.set("cycles")
        self.app.cycles_var.set("3")
        self.app.on_start()
        self._wait_until(lambda: bool(_FAKE_BOTS) and bool(_FAKE_BOTS[0].run_calls))
        self.assertEqual(_FAKE_BOTS[0].run_calls, [("quest", 3)])

    def test_invalid_cycles_shows_error_and_does_not_start(self) -> None:
        self.app.run_mode_var.set("cycles")
        self.app.cycles_var.set("0")
        self.app.on_start()
        self.assertEqual(_FAKE_BOTS, [])
        self.assertEqual(self.app.status, "idle")
        gui.messagebox.showerror.assert_called_once()

    def test_invalid_cycles_text_shows_error(self) -> None:
        self.app.run_mode_var.set("cycles")
        self.app.cycles_var.set("abc")
        self.app.on_start()
        self.assertEqual(_FAKE_BOTS, [])
        gui.messagebox.showerror.assert_called_once()

    def test_switch_account_starts_switch_then_quest(self) -> None:
        self.app.switch_combo.current(1)
        self.app.tool_switch_account()
        self._wait_until(lambda: bool(_FAKE_BOTS) and bool(_FAKE_BOTS[0].run_calls))
        bot = _FAKE_BOTS[0]
        self.assertEqual(bot.switch_calls, [1])
        self.assertEqual(bot.run_calls, [("quest", None)])
        self.app.on_stop()
        self._wait_until(lambda: self.app.status == "idle")

    def test_accounts_edit_save_roundtrip(self) -> None:
        self.app.accounts.append(gui.Account(name="user3", id="user3", password="pass3", note="ใหม่"))
        self.app.accounts_dirty = True
        self.app._refresh_accounts_tree()
        self.app._update_accounts_header()
        self.assertIn("ยังไม่บันทึก", self.app.var_accounts_dirty.get())
        self.assertTrue(self.app.on_account_save())
        self.assertFalse(self.app.accounts_dirty)
        self.assertEqual(self.app.var_accounts_dirty.get(), "")
        lines = self.accounts_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[-1], "user3,pass3,ใหม่")
        loaded = load_accounts(self.accounts_path)
        self.assertEqual([a.id for a in loaded], ["user1", "user2", "user3"])

    def test_cannot_save_empty_accounts(self) -> None:
        self.app.accounts = []
        self.app.accounts_dirty = True
        self.assertFalse(self.app._save_accounts())
        gui.messagebox.showerror.assert_called_once()

    def test_tool_reset_state_worker_updates_ui(self) -> None:
        with mock.patch.object(gui, "STATE_PATH", self.dir / "state.json"):
            (self.dir / "state.json").write_text("{}", encoding="utf-8")
            self.app.tool_reset_state()
            self._wait_until(lambda: not self.app.tool_busy)
            self.assertFalse((self.dir / "state.json").exists())
            self.assertIn("ลบ state", self.app.tool_result.get("1.0", "end"))
        gui.messagebox.askyesno.assert_called()

    def test_buttons_locked_while_running(self) -> None:
        self.app.on_start()
        self._wait_until(lambda: bool(_FAKE_BOTS) and bool(_FAKE_BOTS[0].run_calls))
        for b in self.app.acc_buttons.values():
            self.assertIn("disabled", b.state())
        for b in self.app.tool_buttons:
            self.assertIn("disabled", b.state())
        self.assertIn("disabled", self.app.switch_combo.state())
        self.assertIn("disabled", self.app.cycles_spin.state())
        self.app.on_stop()
        self._wait_until(lambda: self.app.status == "idle")


if __name__ == "__main__":
    unittest.main()
