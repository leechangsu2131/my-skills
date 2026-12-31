import sys
import types
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import clova  # noqa: E402


class QuietChromeTests(unittest.TestCase):
    def test_background_launch_is_offscreen_and_keeps_renderer_running(self):
        args = clova.chrome_launch_args(object())
        self.assertIn("--window-position=-32000,-32000", args)
        self.assertIn("--disable-backgrounding-occluded-windows", args)
        self.assertIn("--disable-renderer-backgrounding", args)
        self.assertIn("--window-size=1100,850", args)

    def test_without_window_control_keeps_login_chrome_visible(self):
        self.assertNotIn("--window-position=-32000,-32000", clova.chrome_launch_args(None))

    def test_reveal_moves_offscreen_window_into_primary_work_area(self):
        api = types.SimpleNamespace(GetMonitorInfo=lambda _m: {"Work": (1920, 40, 3840, 1040)},
                                    MonitorFromPoint=lambda *_a: 1)
        con = types.SimpleNamespace(MONITOR_DEFAULTTOPRIMARY=1, SWP_NOACTIVATE=0x10, SWP_NOZORDER=0x4)
        gui = types.SimpleNamespace(SetWindowPos=MagicMock())
        quiet = types.SimpleNamespace(win32gui=gui, win32con=con, reveal=MagicMock())
        with patch.dict(sys.modules, {"win32api": api, "win32con": con}):
            clova.reveal_window(quiet, 77)
        gui.SetWindowPos.assert_called_once_with(77, 0, 2330, 115, 1100, 850, 0x14)
        quiet.reveal.assert_called_once_with(77)


if __name__ == "__main__":
    unittest.main()
