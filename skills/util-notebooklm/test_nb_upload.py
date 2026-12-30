import argparse
import os
import sys
import tempfile
from types import SimpleNamespace
from pathlib import Path
import unittest
from unittest.mock import patch

import nb_upload


class FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True

    def js(self, _expression):
        return {"ready": "complete", "text": 100}


class NotebookUploadTests(unittest.TestCase):
    def test_check_uses_fake_cdp_and_only_reports_four_sources(self):
        client = FakeClient()
        args = argparse.Namespace(
            title="가짜 노트북", account_env="UTIL_NOTEBOOKLM__ACCOUNT", check=True, files=[]
        )
        with (
            patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
            patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
            patch.object(nb_upload, "PORTS", [9222]),
            patch.object(nb_upload, "_json_url", return_value={}),
            patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
            patch.object(nb_upload, "_account", return_value="fake-account"),
            patch.object(nb_upload, "_go_to_title", return_value="https://notebooklm.google.com/notebook/fake"),
            patch.object(nb_upload, "_snapshot", return_value={"title": "가짜 노트북", "sources": ["one", "two", "three", "four"], "spinners": 0}),
            patch.object(nb_upload, "_share_is_restricted", return_value=True),
            patch.object(nb_upload, "_close_target") as close_target,
        ):
            self.assertEqual(0, nb_upload.run(args))
        self.assertTrue(client.closed)
        close_target.assert_called_once_with(9222, "target")

    def test_check_stops_when_source_count_is_not_four(self):
        client = FakeClient()
        args = argparse.Namespace(title="가짜 노트북", account_env="UTIL_NOTEBOOKLM__ACCOUNT", check=True, files=[])
        with (
            patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
            patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
            patch.object(nb_upload, "PORTS", [9222]),
            patch.object(nb_upload, "_json_url", return_value={}),
            patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
            patch.object(nb_upload, "_account", return_value="fake-account"),
            patch.object(nb_upload, "_go_to_title", return_value="https://notebooklm.google.com/notebook/fake"),
            patch.object(nb_upload, "_snapshot", return_value={"title": "가짜 노트북", "sources": ["one"], "spinners": 0}),
            patch.object(nb_upload, "_share_is_restricted", return_value=True),
            patch.object(nb_upload, "_close_target"),
        ):
            with self.assertRaisesRegex(RuntimeError, "소스 1개"):
                nb_upload.run(args)

    def test_upload_stops_on_same_named_source_without_setting_files(self):
        client = FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "report.md"
            source.write_text("fake source", encoding="utf-8")
            args = argparse.Namespace(title="가짜 노트북", account_env="UTIL_NOTEBOOKLM__ACCOUNT", account=None, check=False, files=[str(source)])
            with (
                patch.dict(os.environ, {"UTIL_NOTEBOOKLM__ACCOUNT": "fake-account"}),
                patch.dict(sys.modules, {"skill_env": SimpleNamespace(load_env=lambda: None)}),
                patch.object(nb_upload, "PORTS", [9222]),
                patch.object(nb_upload, "_json_url", return_value={}),
                patch.object(nb_upload, "_new_background_tab", return_value=("target", client)),
                patch.object(nb_upload, "_account", return_value="fake-account"),
                patch.object(nb_upload, "_go_to_title", return_value="https://notebooklm.google.com/notebook/fake"),
                patch.object(nb_upload, "_snapshot", return_value={"title": "가짜 노트북", "sources": ["report.md"], "spinners": 0}),
                patch.object(nb_upload, "_share_is_restricted", return_value=True),
                patch.object(nb_upload, "_file_inputs") as set_files,
                patch.object(nb_upload, "_close_target"),
            ):
                with self.assertRaisesRegex(RuntimeError, "같은 이름의 소스"):
                    nb_upload.run(args)
            set_files.assert_not_called()
        self.assertTrue(client.closed)


if __name__ == "__main__":
    unittest.main()
