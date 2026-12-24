"""파이썬 청소(gc)를 화면 스레드에서만 돌린다 (ISSUE-235).

파이썬은 청소를 아무 스레드에서나 시작한다. 뒤 스레드가 창 읽기를 하다 청소를 시작하면 닫힌 Qt 창의 삭제가 엇갈려
매니저가 통째로 죽을 수 있다(`test_side_bar.py` 뒤에 뒤 스레드에서 gc.collect() 하면 늘 죽었다). 그래서 저절로 도는
청소를 끄고, 화면 스레드의 타이머가 같은 기준으로 대신 돌린다.
전체 청소는 켜 둔 매니저에서 1초가 걸렸다 → 첫 번째 뒤에 그때까지 있던 것을 빼 두어(gc.freeze) 다음부터 짧게 하고, 드물게 돌린다.
"""
from __future__ import annotations

import gc
import time

EVERY_MS = 1000
SLOW_MS = 100.0          # 이보다 오래 걸리면 시각과 함께 적는다
FIRST_FULL_SEC = 90.0   # 켠 뒤 첫 바퀴를 다 읽었을 때
FULL_EVERY_SEC = 300.0
FULL_IDLE_SEC = 30.0    # 전체 청소는 손을 이만큼 뗐을 때 — 쓰는 중에 멈칫하지 않게
FULL_MAX_SEC = 1800.0   # 계속 쓰고 있어도 이만큼 지나면 한 번


class MainThreadGc:
    def __init__(self, idle_seconds, now=time.monotonic, on_slow=lambda _text: None):
        self.idle_seconds, self.now, self.on_slow = idle_seconds, now, on_slow
        self.last_full = now()
        self.full_ms: list[float] = []
        self.small_ms = 0.0   # 작은 청소 가운데 가장 오래 걸린 것

    def start(self) -> None:
        """켜며 만든 것은 끝까지 쓰므로 처음부터 빼 둔다 — 첫 청소가 이것까지 훑느라 0.7~1초 걸렸다(ISSUE-236)."""
        gc.disable()
        gc.freeze()

    def _full_due(self) -> bool:
        since = self.now() - self.last_full
        if since >= FULL_MAX_SEC:
            return True
        return since >= (FULL_EVERY_SEC if self.full_ms else FIRST_FULL_SEC) and self.idle_seconds() >= FULL_IDLE_SEC

    def tick(self) -> int | None:
        """돌린 세대(0~2), 안 돌렸으면 None."""
        if self._full_due():
            gen = 2
        else:
            (young, middle, _), (young_max, middle_max, _) = gc.get_count(), gc.get_threshold()
            if young <= young_max:
                return None
            gen = 1 if middle > middle_max else 0
        young = gc.get_count()[0]
        started = time.perf_counter()
        freed = gc.collect(gen)
        took = (time.perf_counter() - started) * 1000
        if took >= SLOW_MS:
            self.on_slow(f"gc {gen}세대 {took:.0f}ms (쌓인 것 {young} · 치운 것 {freed})")
        if gen < 2:
            self.small_ms = max(self.small_ms, took)
            return gen
        if not self.full_ms:
            gc.freeze()
        self.full_ms = [*self.full_ms[-20:], took]
        self.last_full = self.now()
        return gen

    def summary(self) -> str:
        return f"전체 {' · '.join(f'{ms:.0f}' for ms in self.full_ms) or '아직'}ms, 작은 것 최대 {self.small_ms:.0f}ms"
