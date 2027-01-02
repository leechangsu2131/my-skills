package com.mystorybook.reader.core

/** 고치며 읽기의 [◀ 5초 뒤로]·[5초 앞으로 ▶]. 넘어갈 곳을 다시 듣고 맞추려는 것(교사 2027-01-02, ISSUE-014). */
object Skip {
    const val STEP_MS = 5000L

    /** 앞으로 건너뛸 때 남겨 두는 끝부분. 바로 끝나 버리면 '고치며 읽기'가 꺼진다. */
    const val END_KEEP_MS = 1000L

    /** [nowMs] 에서 [deltaMs] 만큼 옮길 자리. 처음보다 앞으로는 안 가고, 앞으로 누른 것이 뒤로 밀리지도 않는다. */
    fun target(nowMs: Long, deltaMs: Long, durationMs: Long): Long =
        if (deltaMs < 0) maxOf(0L, nowMs + deltaMs)
        else maxOf(nowMs, minOf(nowMs + deltaMs, durationMs - END_KEEP_MS))
}
