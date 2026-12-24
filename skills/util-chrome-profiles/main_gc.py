"""파이썬 청소(gc)를 화면 스레드에서만 돌린다 (ISSUE-235).

파이썬은 청소를 아무 스레드에서나 시작한다. 뒤 스레드가 창 읽기를 하다 청소를 시작하면 닫힌 Qt 창의 삭제가 엇갈려
매니저가 통째로 죽을 수 있다(`test_side_bar.py` 뒤에 뒤 스레드에서 gc.collect() 하면 늘 죽었다). 그래서 저절로 도는
청소를 끄고, 화면 스레드의 타이머가 같은 기준으로 대신 돌린다.
"""
from __future__ import annotations

import gc
import time

EVERY_MS = 1000
FULL_IDLE_SEC = 5.0     # 전체 청소는 손을 이만큼 뗐을 때 — 쓰는 중에 멈칫하지 않게
FULL_EVERY_SEC = 60.0
FULL_MAX_SEC = 600.0    # 계속 쓰고 있어도 이만큼 지나면 한 번


class MainThreadGc:
    def __init__(self, idle_seconds, now=time.monotonic):
        self.idle_seconds, self.now = idle_seconds, now
        self.last_full = now()
        self.slowest_ms = 0.0

    def start(self) -> None:
        gc.disable()

    def tick(self) -> int | None:
        """돌린 세대(0~2), 안 돌렸으면 None."""
        since = self.now() - self.last_full
        if since >= FULL_MAX_SEC or (since >= FULL_EVERY_SEC and self.idle_seconds() >= FULL_IDLE_SEC):
            gen = 2
        else:
            (young, middle, _), (young_max, middle_max, _) = gc.get_count(), gc.get_threshold()
            if young <= young_max:
                return None
            gen = 1 if middle > middle_max else 0
        started = time.perf_counter()
        gc.collect(gen)
        self.slowest_ms = max(self.slowest_ms, (time.perf_counter() - started) * 1000)
        if gen == 2:
            self.last_full = self.now()
        return gen
