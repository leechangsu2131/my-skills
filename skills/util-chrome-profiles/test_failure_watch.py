import unittest
from datetime import datetime, timezone
import failure_watch as fw

class FailureWatchTests(unittest.TestCase):
    def setUp(self): fw.reset()
    def test_name_without_mail(self):
        fw.note("맡기기", ["실패 187 (user@example.com) — 오류"], 100)
        self.assertEqual(fw.active(100)[0]["names"], ["187"])
    def test_permission_button_not_found(self):
        fw.permission_failed("172 (a@b.com)", "단추 못 찾음", "근처 단추 없음", 100)
        self.assertEqual(fw.active(100), [])   # 한 번은 안 띄움
        fw.permission_failed("172 (a@b.com)", "단추 못 찾음", "근처 단추 없음", 120)
        self.assertEqual(fw.active(120), [])   # 60초 안은 같은 실패
        fw.permission_failed("172 (a@b.com)", "단추 못 찾음", "근처 단추 없음", 170)
        self.assertEqual(fw.active(170)[0]["names"], ["172"])
    def test_permission_success_clears(self):
        for now in (100, 170):
            fw.permission_failed("172 (a@b.com)", "오류 COMError", "", now)
        fw.note("권한 요청 자동 허용", ["172 (a@b.com) — gitlab · Get merge request → 항상 허용"], 171)
        self.assertEqual(fw.active(171), [])
    def test_permission_word_in_chat_is_not_failure(self):
        for now in (100, 170, 240):   # 12-22 20:55 실제 꼴: 대화 글에 '허용', 단추는 다른 것
            fw.permission_failed("반지 (a@b.com)", "문구 못 읽음", "주소를 허용 목록에 두지 않아 | 단추: 허용 도메인 보기", now)
        self.assertEqual(fw.active(240), [])
        for now in (300, 370):
            fw.permission_failed("반지 (a@b.com)", "문구 못 읽음", "사용하려고 합니다 | 단추: 항상 허용, 한 번 허용", now)
        self.assertEqual(len(fw.active(370)), 1)
    def test_scanner_counts_with_account_name_before_log_filter(self):
        import chrome_profiles as cp
        from unittest import mock
        s = cp.TextScanner(); s.window_names = {7: "172 (a@b.com)"}
        with mock.patch.object(cp, "automation_log") as log, mock.patch.object(cp.win32gui, "GetWindowText", return_value="T12 다음 할일 - Claude"), \
                mock.patch.object(fw.time, "time", side_effect=[1000.0, 1070.0]):
            s._log_allow_diagnostic(7, "x", "단추 못 찾음", "근처 단추 없음")
            s._log_allow_diagnostic(7, "x", "단추 못 찾음", "근처 단추 없음")
        self.assertEqual(log.call_count, 1)
        self.assertEqual(fw.active(1070)[0]["names"], ["172"])
    def test_deferred_is_not_failure(self):
        fw.note("권한 요청 — 쓰는 중이라 미룸 (ISSUE-157)", ["172"], 100)
        self.assertEqual(fw.active(100), [])
    def test_idle_wait_cleared_by_reply(self):
        fw.note("유휴 대기 건너뜀", ["실패 직장 (a@b.com) — 1분 동안 사용 중"], 100)
        fw.note("현황판 답 보내기", ["성공 직장 (a@b.com)"], 101)
        self.assertEqual(fw.active(101), [])
    def test_nothing_to_resume_clears(self):
        fw.note("소진으로 연 창 이어서 못 함", ["187 (a@b.com) — 다른 까닭"], 100)
        fw.note("소진 이어서 — 187: 열림 → 이어 갈 것 없음", [], 101)
        self.assertEqual(fw.active(101), [])
    def test_scheduled_tasks(self):
        future=datetime.fromtimestamp(10000,timezone.utc).isoformat()
        fw.check_tasks([{"name":"daily (a@b.com)","result":1,"last":"","next":future}], now=10000)
        self.assertEqual(fw.active(10000)[0]["feature"], "예약 작업")
        fw.check_tasks([{"name":"daily (a@b.com)","result":0,"last":"","next":future}], now=10001)
        self.assertEqual(fw.active(10001), [])
    def test_threads(self):
        import threading
        ts=[threading.Thread(target=fw.note,args=("맡기기",["실패 187 — 오류"],100+i*61)) for i in range(2)]
        [x.start() for x in ts]; [x.join() for x in ts]
        self.assertEqual(fw.active(222)[0]["count"],2)
if __name__ == "__main__": unittest.main()
