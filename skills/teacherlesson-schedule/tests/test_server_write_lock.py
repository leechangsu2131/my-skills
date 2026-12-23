"""server.py 의 쓰기 경로 7개가 `_SCHEDULE_WRITE_LOCK` 하나를 함께 쓰는지 시험 (T77).

Flask test client 로 부르고, 시트 연결·읽기·수업배치 변경은 모두 가짜로 바꾼다.
네트워크·비밀값·실제 시트 없이 돈다.
"""

import threading
import unittest
from unittest.mock import patch

import schedule
import server


WRITE_ROUTES = (
    ("done", "mark_done", {"subject": "수학"}),
    ("push", "push_schedule", {"subject": "수학", "days": 2}),
    ("extend", "extend_lesson", {"subject": "수학"}),
    ("pull", "pull_bridge_slot", {"subject": "수학", "bridge_row": 2}),
    ("catch-up", "catch_up_to_lesson", {"subject": "수학", "bridge_row": 2}),
    ("move", "move_bridge_slot", {"subject": "수학", "bridge_row": 2, "direction": "up"}),
    (
        "swap",
        "swap_bridge_slots",
        {"subject": "수학", "first_bridge_row": 2, "second_bridge_row": 3},
    ),
)

THREAD_TIMEOUT = 3.0


def _run_post(route, payload, results, key, started_event=None):
    try:
        if started_event is not None:
            started_event.set()
        with server.app.test_client() as client:
            results[key] = client.post(f"/api/{route}", json=payload)
    except Exception as exc:  # 스레드 안에서 난 오류를 메인 스레드에서 실패로 드러낸다
        results[f"{key}_error"] = exc


class ServerWriteLockTests(unittest.TestCase):
    def setUp(self):
        server._clear_dashboard_cache()

    def tearDown(self):
        server._clear_dashboard_cache()

    def _join_or_fail(self, thread, label):
        thread.join(timeout=THREAD_TIMEOUT)
        self.assertFalse(thread.is_alive(), f"{label} 스레드가 제한 시간 안에 끝나지 않았어요")

    def test_all_write_routes_share_one_lock(self):
        for route, fn_name, payload in WRITE_ROUTES:
            with self.subTest(route=route):
                started = threading.Event()
                connect_called = threading.Event()
                results = {}

                def fake_connect():
                    connect_called.set()
                    return object()

                held = server._SCHEDULE_WRITE_LOCK.acquire(timeout=THREAD_TIMEOUT)
                self.assertTrue(held, "시험 시작 시 잠금이 풀려 있어야 해요")
                thread = threading.Thread(
                    target=_run_post,
                    args=(route, payload, results, "response", started),
                )
                try:
                    with (
                        patch.object(server.schedule, "connect", side_effect=fake_connect),
                        patch.object(server.schedule, "load_all", return_value=[]),
                        patch.object(server.schedule, fn_name, return_value={"message": "ok"}),
                        patch.object(server, "log_action"),
                        patch.object(server, "_clear_dashboard_cache"),
                    ):
                        thread.start()
                        self.assertTrue(started.wait(timeout=THREAD_TIMEOUT))
                        self.assertFalse(
                            connect_called.wait(timeout=0.05),
                            f"/api/{route} 가 잠금이 잡힌 동안 schedule.connect 를 불렀어요",
                        )
                        self.assertTrue(thread.is_alive())
                        server._SCHEDULE_WRITE_LOCK.release()
                        held = False
                        self._join_or_fail(thread, f"/api/{route}")
                finally:
                    if held:
                        server._SCHEDULE_WRITE_LOCK.release()
                    if thread.is_alive():
                        self._join_or_fail(thread, f"/api/{route}")

                self.assertNotIn("response_error", results)
                self.assertTrue(connect_called.is_set())
                self.assertEqual(results["response"].status_code, 200)

    def test_catch_up_and_push_do_not_overlap(self):
        state = {"version": 0}
        first_entered = threading.Event()
        release_first = threading.Event()
        second_started = threading.Event()
        second_entered = threading.Event()
        guard = threading.Lock()
        active = 0
        max_active = 0
        order = []
        seen = {}
        results = {}

        def fake_load_all(_ws):
            with guard:
                return [dict(state)]

        def fake_catch_up(_ws, records, *_args, **_kwargs):
            nonlocal active, max_active
            with guard:
                active += 1
                max_active = max(max_active, active)
                order.append(("enter", "catch-up"))
                seen["catch-up"] = records[0]["version"]
            try:
                first_entered.set()
                if not release_first.wait(timeout=THREAD_TIMEOUT):
                    raise AssertionError("catch-up 해제 대기 시간 초과")
                with guard:
                    state["version"] = 1
                return {"message": "catch-up done"}
            finally:
                with guard:
                    order.append(("exit", "catch-up"))
                    active -= 1

        def fake_push(_ws, records, *_args, **_kwargs):
            nonlocal active, max_active
            with guard:
                active += 1
                max_active = max(max_active, active)
                order.append(("enter", "push"))
                seen["push"] = records[0]["version"]
                state["version"] = 2
            try:
                second_entered.set()
                return {"message": "push done"}
            finally:
                with guard:
                    order.append(("exit", "push"))
                    active -= 1

        t1 = threading.Thread(
            target=_run_post,
            args=("catch-up", {"subject": "수학", "bridge_row": 2}, results, "first"),
        )
        t2 = threading.Thread(
            target=_run_post,
            args=("push", {"subject": "수학", "days": 7}, results, "second", second_started),
        )
        with (
            patch.object(server.schedule, "connect", return_value=object()),
            patch.object(server.schedule, "load_all", side_effect=fake_load_all),
            patch.object(server.schedule, "catch_up_to_lesson", side_effect=fake_catch_up),
            patch.object(server.schedule, "push_schedule", side_effect=fake_push),
            patch.object(server, "log_action"),
            patch.object(server, "_clear_dashboard_cache"),
        ):
            t1.start()
            self.assertTrue(first_entered.wait(timeout=THREAD_TIMEOUT))
            t2.start()
            self.assertTrue(second_started.wait(timeout=THREAD_TIMEOUT))
            self.assertFalse(
                second_entered.wait(timeout=0.05),
                "catch-up 작업 중에 push 가 같이 들어가면 안 돼요",
            )
            release_first.set()
            self._join_or_fail(t1, "catch-up")
            self._join_or_fail(t2, "push")

        self.assertNotIn("first_error", results)
        self.assertNotIn("second_error", results)
        self.assertEqual(results["first"].status_code, 200)
        self.assertEqual(results["second"].status_code, 200)
        self.assertEqual(max_active, 1)
        self.assertEqual(
            order,
            [
                ("enter", "catch-up"),
                ("exit", "catch-up"),
                ("enter", "push"),
                ("exit", "push"),
            ],
        )
        self.assertEqual(seen, {"catch-up": 0, "push": 1})
        self.assertEqual(state["version"], 2)

    def test_lock_released_after_error(self):
        cases = (
            (ValueError("값 문제"), 400),
            (schedule.SheetFormatError("머리글 문제"), 500),
        )
        for route, fn_name, payload in WRITE_ROUTES:
            for exc, expected_status in cases:
                with self.subTest(route=route, error=type(exc).__name__):
                    results = {}
                    with (
                        patch.object(server.schedule, "connect", return_value=object()),
                        patch.object(server.schedule, "load_all", return_value=[]),
                        patch.object(server.schedule, fn_name, side_effect=exc),
                        patch.object(server, "log_action"),
                        patch.object(server, "_clear_dashboard_cache"),
                    ):
                        t_err = threading.Thread(
                            target=_run_post,
                            args=(route, payload, results, "err"),
                        )
                        t_err.start()
                        self._join_or_fail(t_err, f"/api/{route} error")

                    self.assertNotIn("err_error", results)
                    self.assertEqual(results["err"].status_code, expected_status)
                    self.assertEqual(results["err"].get_json()["status"], "error")
                    self.assertFalse(server._SCHEDULE_WRITE_LOCK.locked())

                    with (
                        patch.object(server.schedule, "connect", return_value=object()),
                        patch.object(server.schedule, "load_all", return_value=[]),
                        patch.object(server.schedule, fn_name, return_value={"message": "ok"}),
                        patch.object(server, "log_action"),
                        patch.object(server, "_clear_dashboard_cache"),
                    ):
                        t_ok = threading.Thread(
                            target=_run_post,
                            args=(route, payload, results, "ok"),
                        )
                        t_ok.start()
                        self._join_or_fail(t_ok, f"/api/{route} follow-up")

                    self.assertNotIn("ok_error", results)
                    self.assertEqual(results["ok"].status_code, 200)
                    self.assertEqual(results["ok"].get_json()["status"], "success")

    def test_read_routes_not_blocked(self):
        built = threading.Event()
        results = {}

        def fake_build_dashboard(board_date=None):
            built.set()
            return {"status": "ok", "items": []}

        def run_get():
            try:
                with server.app.test_client() as client:
                    results["response"] = client.get("/api/dashboard")
            except Exception as exc:
                results["error"] = exc

        held = server._SCHEDULE_WRITE_LOCK.acquire(timeout=THREAD_TIMEOUT)
        self.assertTrue(held)
        thread = threading.Thread(target=run_get)
        try:
            with patch.object(
                server, "_build_dashboard_payload", side_effect=fake_build_dashboard
            ):
                thread.start()
                self._join_or_fail(thread, "/api/dashboard")
        finally:
            if held:
                server._SCHEDULE_WRITE_LOCK.release()

        self.assertNotIn("error", results)
        self.assertTrue(built.is_set())
        self.assertEqual(results["response"].status_code, 200)
        self.assertEqual(results["response"].get_json(), {"status": "ok", "items": []})

    def test_activity_log_keeps_both_entries(self):
        orig_load_logs = server.load_logs
        first_in_log = threading.Event()
        release_first_log = threading.Event()
        second_started = threading.Event()
        second_in_log = threading.Event()
        guard = threading.Lock()
        in_log = 0
        max_in_log = 0
        load_calls = 0
        results = {}

        def wrapped_load_logs():
            nonlocal in_log, max_in_log, load_calls
            data = orig_load_logs()
            with guard:
                load_calls += 1
                call_no = load_calls
                in_log += 1
                max_in_log = max(max_in_log, in_log)
            try:
                if call_no == 1:
                    first_in_log.set()
                    if not release_first_log.wait(timeout=THREAD_TIMEOUT):
                        raise AssertionError("첫 번째 기록 읽기 해제 대기 시간 초과")
                else:
                    second_in_log.set()
                return data
            finally:
                with guard:
                    in_log -= 1

        t1 = threading.Thread(
            target=_run_post,
            args=("catch-up", {"subject": "수학", "bridge_row": 2}, results, "first"),
        )
        t2 = threading.Thread(
            target=_run_post,
            args=("push", {"subject": "국어", "days": 1}, results, "second", second_started),
        )
        with (
            patch.object(server.schedule, "connect", return_value=object()),
            patch.object(server.schedule, "load_all", return_value=[]),
            patch.object(
                server.schedule, "catch_up_to_lesson", return_value={"message": "catch-up ok"}
            ),
            patch.object(server.schedule, "push_schedule", return_value={"message": "push ok"}),
            patch.object(server, "load_logs", side_effect=wrapped_load_logs),
            patch.object(server, "_clear_dashboard_cache"),
        ):
            t1.start()
            self.assertTrue(first_in_log.wait(timeout=THREAD_TIMEOUT))
            t2.start()
            self.assertTrue(second_started.wait(timeout=THREAD_TIMEOUT))
            self.assertFalse(
                second_in_log.wait(timeout=0.05),
                "기록 파일 읽기·쓰기 구간에 두 요청이 동시에 들어가면 안 돼요",
            )
            release_first_log.set()
            self._join_or_fail(t1, "catch-up")
            self._join_or_fail(t2, "push")

        self.assertNotIn("first_error", results)
        self.assertNotIn("second_error", results)
        self.assertEqual(results["first"].status_code, 200)
        self.assertEqual(results["second"].status_code, 200)
        self.assertEqual(max_in_log, 1)

        logs = server.load_logs()
        actions = {entry["action"] for entry in logs}
        self.assertEqual(len(logs), 2)
        self.assertEqual(actions, {"catch_up_to_lesson", "push_schedule"})


if __name__ == "__main__":
    unittest.main()
