import argparse
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import nb_upload


class FakeClient:
    def __init__(self):
        self.closed = False
        self.calls: list[tuple[str, dict]] = []

    def close(self):
        self.closed = True

    def call(self, method, params=None, timeout=20.0):
        self.calls.append((method, params or {}))
        return {}

    def call_and_wait_event(self, method, params, event_name, timeout=10.0):
        self.calls.append((method, params or {}))
        return {}, {"backendNodeId": 77, "mode": "selectSingle"}

    def js(self, _expression):
        return {"ready": "complete", "text": 100}


class NotebookUploadTests(unittest.TestCase):
    def _base_args(self, **overrides):
        defaults = dict(
            title="가짜 노트북",
            account_env="UTIL_NOTEBOOKLM__ACCOUNT",
            account=None,
            create=False,
            check=False,
            expect_sources=None,
            files=[],
        )
        defaults.update(overrides)
        return argparse.Namespace(**defaults)

    def test_find_target_matches_only_title_and_rejects_duplicates(self):
        client = FakeClient()
        cards = [
            {"title": "KB 리서치 2026-12", "href": "https://notebook.google.com/notebook/one"},
            {"title": "다른 노트북", "href": "https://notebook.google.com/notebook/two"},
        ]
        with patch.object(nb_upload, "_list_home_cards", return_value=cards):
            found = nb_upload._find_target(client, "KB 리서치 2026-12")
            self.assertEqual("https://notebook.google.com/notebook/one", found["href"])
            self.assertIsNone(nb_upload._find_target(client, "KB 리서치"))

        dup_cards = [
            {"title": "중복 노트북", "href": "https://notebook.google.com/notebook/a"},
            {"title": "중복 노트북", "href": "https://notebook.google.com/notebook/b"},
        ]
        with patch.object(nb_upload, "_list_home_cards", return_value=dup_cards):
            with self.assertRaisesRegex(RuntimeError, "2개 있어 멈췄습니다"):
                nb_upload._find_target(client, "중복 노트북")

    def test_check_without_expect_sources_reports_any_count(self):
        client = FakeClient()
        args = self._base_args(check=True)
        buf = io.StringIO()
        with (
            patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
            patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
            patch.object(nb_upload, "PORTS", [9222]),
            patch.object(nb_upload, "_json_url", return_value={}),
            patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
            patch.object(nb_upload, "_account", return_value="fake-account"),
            patch.object(nb_upload, "_go_to_title", return_value=("https://notebook.google.com/notebook/fake", ["가짜 노트북"])),
            patch.object(nb_upload, "_open_sources_tab"),
            patch.object(nb_upload, "_snapshot", return_value={"title": "가짜 노트북", "sources": ["one", "two"], "spinners": 0}),
            patch.object(nb_upload, "_share_is_restricted", return_value=True),
            patch.object(nb_upload, "_close_target") as close_target,
            redirect_stdout(buf),
        ):
            self.assertEqual(0, nb_upload.run(args))
        payload = json.loads(buf.getvalue().strip())
        self.assertEqual(2, payload["sources"])
        self.assertTrue(payload["restricted"])
        self.assertTrue(client.closed)
        close_target.assert_called_once_with(9222, "target")

    def test_check_stops_when_source_count_differs_from_expect_sources(self):
        client = FakeClient()
        args = self._base_args(check=True, expect_sources=4)
        with (
            patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
            patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
            patch.object(nb_upload, "PORTS", [9222]),
            patch.object(nb_upload, "_json_url", return_value={}),
            patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
            patch.object(nb_upload, "_account", return_value="fake-account"),
            patch.object(nb_upload, "_go_to_title", return_value=("https://notebook.google.com/notebook/fake", ["가짜 노트북"])),
            patch.object(nb_upload, "_open_sources_tab"),
            patch.object(nb_upload, "_snapshot", return_value={"title": "가짜 노트북", "sources": ["one"], "spinners": 0}),
            patch.object(nb_upload, "_share_is_restricted", return_value=True),
            patch.object(nb_upload, "_close_target"),
        ):
            with self.assertRaisesRegex(RuntimeError, "소스 1개 \\(기대 4개\\)"):
                nb_upload.run(args)

    def test_missing_notebook_stops_without_create_and_lists_home_titles(self):
        client = FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "report.md"
            source.write_text("fake source", encoding="utf-8")
            args = self._base_args(create=False, files=[str(source)])
            with (
                patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
                patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
                patch.object(nb_upload, "PORTS", [9222]),
                patch.object(nb_upload, "_json_url", return_value={}),
                patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
                patch.object(nb_upload, "_account", return_value="fake-account"),
                patch.object(nb_upload, "_go_to_title", return_value=("", ["KB 리서치 2026-12", "투자 시황"])),
                patch.object(nb_upload, "_create_notebook") as create_nb,
                patch.object(nb_upload, "_close_target"),
            ):
                with self.assertRaisesRegex(RuntimeError, "투자 시황"):
                    nb_upload.run(args)
            create_nb.assert_not_called()

    def test_missing_notebook_creates_only_when_create_flag_is_set(self):
        client = FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "report.md"
            source.write_text("fake source", encoding="utf-8")
            args = self._base_args(create=True, files=[str(source)])
            snaps = [
                {"title": "가짜 노트북", "sources": [], "spinners": 0},
                {"title": "자동 바뀐 제목", "sources": ["report.md"], "spinners": 0},
                {"title": "가짜 노트북", "sources": ["report.md"], "spinners": 0},
            ]
            with (
                patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
                patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
                patch.object(nb_upload, "PORTS", [9222]),
                patch.object(nb_upload, "_json_url", return_value={}),
                patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
                patch.object(nb_upload, "_account", return_value="fake-account"),
                patch.object(nb_upload, "_go_to_title", return_value=("", [])),
                patch.object(nb_upload, "_create_notebook", return_value="https://notebook.google.com/notebook/new") as create_nb,
                patch.object(nb_upload, "_open_sources_tab"),
                patch.object(nb_upload, "_snapshot", side_effect=snaps),
                patch.object(nb_upload, "_set_title", return_value=True) as set_title,
                patch.object(nb_upload, "_share_is_restricted", return_value=True),
                patch.object(nb_upload, "_click_upload_and_set_files") as upload,
                patch.object(nb_upload, "_wait_sources", return_value={"title": "자동 바뀐 제목", "sources": ["report.md"], "spinners": 0}),
                patch.object(nb_upload, "_close_target"),
                patch.object(nb_upload.time, "sleep"),
            ):
                self.assertEqual(0, nb_upload.run(args))
            create_nb.assert_called_once()
            upload.assert_called_once()
            set_title.assert_called_once_with(client, "가짜 노트북")

    def test_upload_stops_on_same_named_source_without_setting_files(self):
        client = FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "report.md"
            source.write_text("fake source", encoding="utf-8")
            args = self._base_args(files=[str(source)])
            with (
                patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
                patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
                patch.object(nb_upload, "PORTS", [9222]),
                patch.object(nb_upload, "_json_url", return_value={}),
                patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
                patch.object(nb_upload, "_account", return_value="fake-account"),
                patch.object(nb_upload, "_go_to_title", return_value=("https://notebook.google.com/notebook/fake", ["가짜 노트북"])),
                patch.object(nb_upload, "_open_sources_tab"),
                patch.object(nb_upload, "_snapshot", return_value={"title": "가짜 노트북", "sources": ["report.md"], "spinners": 0}),
                patch.object(nb_upload, "_share_is_restricted", return_value=True),
                patch.object(nb_upload, "_click_upload_and_set_files") as set_files,
                patch.object(nb_upload, "_close_target"),
            ):
                with self.assertRaisesRegex(RuntimeError, "같은 이름의 소스"):
                    nb_upload.run(args)
            set_files.assert_not_called()
        self.assertTrue(client.closed)

    def test_click_upload_uses_file_chooser_intercept_and_cleans_up(self):
        client = FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "a.md"
            source.write_text("content", encoding="utf-8")
            with (
                patch.object(nb_upload, "_open_add_source_modal", return_value={"x": 100.0, "y": 200.0}),
                patch.object(nb_upload, "_upload_button_rect", return_value={"x": 100.0, "y": 200.0}),
                patch.object(nb_upload.time, "sleep"),
            ):
                nb_upload._click_upload_and_set_files(client, [source])
        methods = [m for m, _ in client.calls]
        self.assertEqual(
            [
                "Page.setInterceptFileChooserDialog",
                "Page.captureScreenshot",
                "Input.dispatchMouseEvent",
                "Input.dispatchMouseEvent",
                "DOM.setFileInputFiles",
                "Page.setInterceptFileChooserDialog",
            ],
            methods,
        )
        self.assertTrue(client.calls[0][1]["enabled"])
        self.assertFalse(client.calls[-1][1]["enabled"])
        self.assertEqual(77, client.calls[4][1]["backendNodeId"])

    def test_click_upload_stops_and_disables_intercept_when_event_missing(self):
        class NoEventClient(FakeClient):
            def call_and_wait_event(self, method, params, event_name, timeout=10.0):
                self.calls.append((method, params or {}))
                return {}, None

        client = NoEventClient()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "a.md"
            source.write_text("content", encoding="utf-8")
            with (
                patch.object(nb_upload, "_open_add_source_modal", return_value={"x": 10.0, "y": 20.0}),
                patch.object(nb_upload, "_upload_button_rect", return_value={"x": 10.0, "y": 20.0}),
                patch.object(nb_upload.time, "sleep"),
            ):
                with self.assertRaisesRegex(RuntimeError, "Page.fileChooserOpened"):
                    nb_upload._click_upload_and_set_files(client, [source])
        self.assertEqual("Page.setInterceptFileChooserDialog", client.calls[-1][0])
        self.assertFalse(client.calls[-1][1]["enabled"])


class EnsureTitleTest(unittest.TestCase):
    def _run(self, after):
        client = unittest.mock.Mock()
        client.js.return_value = {}
        with patch.object(nb_upload, "_snapshot", side_effect=[{"title": "자동 제목", "docTitle": "자동 제목"}, after]), \
             patch.object(nb_upload, "_set_title", return_value=False), \
             patch.object(nb_upload, "_wait_notebook_ready"), patch.object(nb_upload.time, "sleep"):
            nb_upload._ensure_title_after_upload(client, "KB")
        client.call.assert_called_once_with("Page.reload")

    def test_reload_shows_title_was_saved(self):
        self._run({"title": "KB", "docTitle": "KB - Gemini Notebook"})

    def test_still_wrong_after_reload_stops(self):
        with self.assertRaises(RuntimeError):
            self._run({"title": "자동 제목", "docTitle": "자동 제목"})


if __name__ == "__main__":
    unittest.main()
