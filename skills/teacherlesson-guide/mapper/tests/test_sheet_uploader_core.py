import unittest
from unittest.mock import patch

from sheet_uploader import core


class FakeWorksheet:
    def __init__(self, rows):
        self.rows = [list(row) for row in rows]

    def row_values(self, index):
        return list(self.rows[index - 1])

    def get_all_values(self):
        return [list(row) for row in self.rows]

    def get_all_records(self, default_blank=""):
        headers = self.rows[0]
        records = []
        for row in self.rows[1:]:
            padded = list(row) + [default_blank] * max(0, len(headers) - len(row))
            records.append(
                {
                    str(header).strip(): (padded[idx] if idx < len(padded) else default_blank)
                    for idx, header in enumerate(headers)
                    if str(header).strip()
                }
            )
        return records

    def delete_rows(self, start, end=None):
        end = start if end is None else end
        del self.rows[start - 1 : end]

    def append_rows(self, new_rows, value_input_option=None):
        del value_input_option
        self.rows.extend([list(row) for row in new_rows])


class SheetUploaderCoreTests(unittest.TestCase):
    def test_upload_rows_to_sheet_replace_subjects_deletes_matching_subject_rows(self):
        ws = FakeWorksheet(
            [
                ["과목", "차시", "수업내용", "대단원", "계획일", "실행여부"],
                ["국어", "1", "기존 국어", "1단원", "", ""],
                ["미술", "1", "기존 미술", "1단원", "", ""],
                ["사회", "1", "기존 사회", "1단원", "", ""],
            ]
        )
        rows = [
            {
                "과목": "미술",
                "차시": "2",
                "수업내용": "새 미술",
                "대단원": "1단원",
                "계획일": "",
                "실행여부": False,
            }
        ]

        with patch.object(core, "get_sheet", return_value=(None, ws)):
            uploaded = core.upload_rows_to_sheet(rows, replace_mode=core.REPLACE_SUBJECTS, print_fn=lambda *_a, **_k: None)

        self.assertEqual(uploaded, 1)
        self.assertEqual([row[0] for row in ws.rows[1:]], ["국어", "사회", "미술"])
        self.assertEqual(ws.rows[-1][:4], ["미술", "2", "새 미술", "1단원"])

    def test_upload_rows_to_sheet_replace_all_clears_existing_rows(self):
        ws = FakeWorksheet(
            [
                ["과목", "차시", "수업내용", "대단원", "계획일", "실행여부"],
                ["국어", "1", "기존 국어", "1단원", "", ""],
                ["미술", "1", "기존 미술", "1단원", "", ""],
            ]
        )
        rows = [
            {
                "과목": "음악",
                "차시": "3",
                "수업내용": "새 음악",
                "대단원": "1단원",
                "계획일": "",
                "실행여부": False,
            }
        ]

        with patch.object(core, "get_sheet", return_value=(None, ws)):
            uploaded = core.upload_rows_to_sheet(rows, replace_mode=core.REPLACE_ALL, print_fn=lambda *_a, **_k: None)

        self.assertEqual(uploaded, 1)
        self.assertEqual(len(ws.rows), 2)
        self.assertEqual(ws.rows[1][:4], ["음악", "3", "새 음악", "1단원"])


class FailingAppendWorksheet(FakeWorksheet):
    """새 행 붙이기만 한 번 실패하는 가짜 시트(Google 오류 흉내). fail_restore 면 되돌리기도 실패."""

    def __init__(self, rows, fail_restore=False):
        super().__init__(rows)
        self.fail_restore, self.append_calls = fail_restore, 0

    def append_rows(self, new_rows, value_input_option=None):
        self.append_calls += 1
        if self.append_calls == 1 or self.fail_restore:
            raise RuntimeError("붙이기 실패")
        super().append_rows(new_rows, value_input_option)


HEADER = ["과목", "차시", "수업내용", "대단원", "계획일", "실행여부"]
NEW_ROW = {"과목": "미술", "차시": "2", "수업내용": "새 미술", "대단원": "1단원", "계획일": "", "실행여부": False}


class RestoreOnFailureTests(unittest.TestCase):
    def _run(self, ws, mode, logs=None):
        logs = [] if logs is None else logs
        with patch.object(core, "get_sheet", return_value=(None, ws)):
            with self.assertRaises(RuntimeError):
                core.upload_rows_to_sheet([NEW_ROW], replace_mode=mode, print_fn=logs.append)
        return logs

    def test_replace_subjects_failure_puts_deleted_rows_back(self):
        ws = FailingAppendWorksheet([HEADER, ["국어", "1", "국어", "1단원", "", ""], ["미술", "1", "옛 미술", "1단원", "", ""],
                                     ["사회", "1", "사회", "1단원", "", ""], ["미술", "3", "옛 미술3", "2단원", "", ""]])
        self._run(ws, core.REPLACE_SUBJECTS)
        self.assertEqual(sorted(r[2] for r in ws.rows[1:]), ["국어", "사회", "옛 미술", "옛 미술3"])  # 4행 모두 남음, 새 행은 없음

    def test_replace_all_failure_puts_all_rows_back_in_order(self):
        before = [HEADER, ["국어", "1", "국어", "1단원", "", ""], ["사회", "1", "사회", "1단원", "", ""]]
        ws = FailingAppendWorksheet(before)
        self._run(ws, core.REPLACE_ALL)
        self.assertEqual(ws.rows, before)

    def test_failed_restore_is_reported_not_hidden(self):
        ws = FailingAppendWorksheet([HEADER, ["미술", "1", "옛 미술", "1단원", "", ""]], fail_restore=True)
        logs = self._run(ws, core.REPLACE_SUBJECTS)
        self.assertTrue(any("되돌리기도 실패" in line for line in logs))

    def test_append_mode_failure_adds_nothing_back(self):
        ws = FailingAppendWorksheet([HEADER, ["미술", "1", "옛 미술", "1단원", "", ""]])
        self._run(ws, core.REPLACE_APPEND)
        self.assertEqual(len(ws.rows), 2)
        self.assertEqual(ws.append_calls, 1)


if __name__ == "__main__":
    unittest.main()
