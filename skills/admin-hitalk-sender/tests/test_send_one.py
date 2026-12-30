import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "send_one.py"
spec = importlib.util.spec_from_file_location("send_one", MODULE)
send_one = importlib.util.module_from_spec(spec)
spec.loader.exec_module(send_one)


class Element:
    def __init__(self, text="", tag="div", children=None, selectors=None, enabled=True):
        self.text = text
        self.tag_name = tag
        self.children = children or {}
        self.selectors = selectors or {}
        self.enabled = enabled
        self.clicked = False
        self.attrs = {}

    def is_displayed(self):
        return True

    def find_elements(self, by, selector):
        return self.selectors.get(selector, [])

    def get_attribute(self, name):
        return self.attrs.get(name)

    def is_enabled(self):
        return self.enabled

    def click(self):
        self.clicked = True


class FakeDriver:
    def __init__(self, rows, headers, initial_body=""):
        self.rows = rows
        self.headers = headers
        self.active_header = headers[0] if headers else ""
        self.box = Element(tag="div")
        self.box.attrs["contenteditable"] = "true"
        self.box.value = initial_body
        self.sent_text = []
        self.button = Element("보내기", tag="button", enabled=False)
        self.button.click = self._send

    def find_elements(self, by, selector):
        if selector == "ul li":
            return self.rows
        if selector.startswith("p.") or selector in (".chatting-top-wrap .chatting-opponent-info p", ".chatting-opponent-info p"):
            return self.headers
        if selector == "[contenteditable='true']" or selector == "div[contenteditable='true']":
            return [self.box]
        if selector == "//button[contains(., '보내기')]":
            return [self.button]
        return []

    def execute_script(self, script, *args):
        if script.startswith("return arguments[0].innerText"):
            return args[0].value
        if script.startswith("const box = arguments[0]; box.focus()"):
            self.box.value = args[1]
            self.button.enabled = True
            return None
        if script.startswith("const box = arguments[0]; box.focus(); if (document.activeElement"):
            self.box.value = ""
            return None
        if "document.body.innerText" in script:
            return "\n".join(self.sent_text + [self.box.value])
        return None

    def _send(self):
        self.sent_text.append(self.box.value)
        self.box.value = ""
        self.button.enabled = False


def make_row(*lines, nested=False):
    selectors = {"li": [Element("nested")] if nested else []}
    return Element("\n".join(lines), tag="li", selectors=selectors)


class SendOneScreenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.patches = [
            patch.object(send_one, "folder", return_value=self.folder),
            patch.object(send_one, "SETTLE", 0),
            patch.object(send_one, "POLL", 0),
            patch.object(send_one, "WAIT_HEADER", 0),
            patch.object(send_one.Screen, "search", return_value=True),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def screen(self, rows=None, headers=None, initial_body=""):
        return send_one.Screen(FakeDriver(rows or [make_row("17", "학생A 학부모(별명A)")],
                                          headers or [Element("학생A 학부모 (별명A)")], initial_body))

    def test_tailwind_leaf_rows_fill_and_send(self):
        driver = FakeDriver([
            make_row("학부모", nested=True),
            make_row("17", "학생A 학부모(별명A)"),
        ], [Element("학생A 학부모 (별명A)")])
        screen = send_one.Screen(driver)
        filled = send_one.fill(screen, "학생A", "확인 부탁드립니다")
        sent = send_one.send(screen, send_one.CONFIRM)
        self.assertEqual(filled["status"], "filled")
        self.assertEqual(sent["status"], "sent")
        self.assertEqual(driver.sent_text, ["확인 부탁드립니다"])

    def test_9222_precedes_configured_port(self):
        with patch.object(send_one, "remote_port", return_value=9333):
            self.assertEqual(send_one.candidate_ports(), [9222, 9333])
        with patch.object(send_one, "remote_port", return_value=9222):
            self.assertEqual(send_one.candidate_ports(), [9222])

    def test_open_screen_uses_9222_and_selects_only_hitalk_target(self):
        class Switch:
            def __init__(self):
                self.selected = None

            def window(self, handle):
                self.selected = handle

        class Driver:
            window_handles = ["CDwindow-other", "CDwindow-hitalk"]
            current_window_handle = "CDwindow-other"
            current_url = "https://example.invalid/other"

            def __init__(self):
                self.switch_to = Switch()

            def execute_cdp_cmd(self, command, args):
                return {"targetInfos": [{"type": "page", "targetId": "hitalk", "url": "https://app.hitalk.example/"}]}

        driver = Driver()
        attempts = []

        def attach(port):
            attempts.append(port)
            return driver

        class Connected:
            def close(self):
                pass

        with patch.object(send_one, "remote_port", return_value=9333), \
             patch.object(send_one.hs, "attach", side_effect=attach), \
             patch.object(send_one.socket, "create_connection", return_value=Connected()):
            screen = send_one.open_screen()
        self.assertEqual(attempts, [9222])
        self.assertIs(screen.d, driver)
        self.assertEqual(driver.switch_to.selected, "CDwindow-hitalk")

    def test_partial_name_blocks_without_send(self):
        driver = FakeDriver([make_row("17", "학생A2 학부모(별명A)")], [Element("학생A2 학부모 (별명A)")])
        with self.assertRaises(send_one.Blocked):
            send_one.fill(send_one.Screen(driver), "학생A", "확인")
        self.assertFalse(driver.button.clicked)

    def test_two_parent_aliases_block_without_send(self):
        driver = FakeDriver([
            make_row("17", "학생A 학부모(별명A)"),
            make_row("18", "학생A 학부모(별명B)"),
        ], [Element("학생A 학부모 (별명A)")])
        with self.assertRaises(send_one.Blocked):
            send_one.fill(send_one.Screen(driver), "학생A", "확인")
        self.assertFalse(driver.button.clicked)

    def test_header_mismatch_blocks_and_does_not_send(self):
        driver = FakeDriver([make_row("17", "학생A 학부모(별명A)")], [Element("학생A 학부모 (별명B)")])
        with self.assertRaises(send_one.Blocked):
            send_one.fill(send_one.Screen(driver), "학생A", "확인")
        self.assertFalse(driver.button.clicked)

    def test_two_title_shaped_header_candidates_block(self):
        driver = FakeDriver([make_row("17", "학생A 학부모(별명A)")], [
            Element("학생A 학부모 (별명A)"), Element("학생A 학부모 (별명B)")])
        with self.assertRaises(send_one.Blocked):
            send_one.fill(send_one.Screen(driver), "학생A", "확인")
        self.assertFalse(driver.button.clicked)

    def test_duplicate_text_in_two_header_elements_still_blocks(self):
        driver = FakeDriver([make_row("17", "학생A 학부모(별명A)")], [
            Element("학생A 학부모 (별명A)"), Element("학생A 학부모 (별명A)")])
        with self.assertRaises(send_one.Blocked):
            send_one.fill(send_one.Screen(driver), "학생A", "확인")
        self.assertFalse(driver.button.clicked)

    def test_two_title_shaped_lines_in_row_block(self):
        driver = FakeDriver([make_row("17", "학생A 학부모(별명A)", "학생A 학부모(별명B)")],
                            [Element("학생A 학부모 (별명A)")])
        with self.assertRaises(send_one.Blocked):
            send_one.fill(send_one.Screen(driver), "학생A", "확인")
        self.assertFalse(driver.button.clicked)

    def test_old_selectors_still_work(self):
        row = Element("fallback", selectors={".name": [Element("학생A 학부모(별명A)")]})
        driver = FakeDriver([], [Element("학생A 학부모 (별명A)")])
        driver.find_elements = lambda by, selector: ([row] if selector == ".profile-info-wrap" else
                                                       [Element("학생A 학부모 (별명A)")] if selector == ".chatting-top-wrap .chatting-opponent-info p" else
                                                       [] if selector == ".chatting-opponent-info p" else
                                                       [driver.box] if selector in ("div[contenteditable='true']", "[contenteditable='true']") else
                                                       [driver.button] if selector == "//button[contains(., '보내기')]" else [])
        screen = send_one.Screen(driver)
        self.assertEqual(screen.rooms("학생A")[0][0], "학생A 학부모(별명A)")
        self.assertEqual(screen.header("학생A 학부모(별명A)"), "학생A 학부모 (별명A)")
        self.assertEqual(send_one.fill(screen, "학생A", "옛 화면 확인")["status"], "filled")
        self.assertEqual(send_one.send(screen, send_one.CONFIRM)["status"], "sent")

    def test_send_rechecks_header_and_does_not_press_on_change(self):
        driver = FakeDriver([make_row("17", "학생A 학부모(별명A)")], [Element("학생A 학부모 (별명A)")])
        screen = send_one.Screen(driver)
        send_one.fill(screen, "학생A", "다시 확인")
        driver.headers = [Element("학생A 학부모 (별명B)")]
        with self.assertRaises(send_one.Blocked):
            send_one.send(screen, send_one.CONFIRM)
        self.assertEqual(driver.sent_text, [])
        self.assertEqual(driver.box.value, "다시 확인")


if __name__ == "__main__":
    unittest.main()
