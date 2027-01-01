package com.mystorybook.reader.core

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.sin

/** 아이가 화면을 연달아 두드려도 한 번만 받는다. 마지막 두드림부터 [quietMs] 가 지나야 다음 것을 받는다. */
class TapGuard(private val quietMs: Long = 800) {
    private var last: Long? = null

    fun accept(nowMs: Long): Boolean {
        val before = last
        last = nowMs
        return before == null || nowMs - before >= quietMs
    }
}

/**
 * ⚙ 는 왼쪽으로 밀어야 설정 창이 열린다. 누른 시간으로 가르면 몇 초가 지났는지 안 보여 어색했다(교사 2026-12-29, ISSUE-019).
 * 아이가 스치거나 두드리는 것으로는 열리지 않게, 거의 옆으로 [OPEN_DP] 이상 밀어야 한다.
 */
object GearSwipe {
    const val OPEN_DP = 80f

    /** [dxDp] 는 누른 자리에서 오른쪽(+)·왼쪽(-)으로, [dyDp] 는 위아래로 움직인 거리(dp). */
    fun opens(dxDp: Float, dyDp: Float): Boolean = dxDp <= -OPEN_DP && abs(dyDp) <= -dxDp / 2
}

/** 글을 못 읽는 아이에게 지금 상태를 알리는 짧은 소리. 파일 없이 만든다(16비트, 한 채널). */
enum class ToddlerSound(private val notes: List<Double>) {
    /** 쉼: 내려가는 두 음. */
    PAUSE(listOf(659.25, 440.0)),
    /** 이어 읽기: 올라가는 두 음. */
    RESUME(listOf(440.0, 659.25)),
    /** 다 읽음: 올라가는 세 음. */
    FINISHED(listOf(523.25, 659.25, 783.99)),
    /** 틀 수 없음: 낮은 음 두 번. */
    FAILED(listOf(220.0, 220.0));

    fun samples(): ShortArray {
        val length = Chime.SAMPLE_RATE * NOTE_MS / 1000
        return ShortArray(length * notes.size) { i ->
            val t = (i % length).toDouble() / Chime.SAMPLE_RATE
            val left = NOTE_MS / 1000.0 - t
            val envelope = minOf(1.0, t / 0.015) * exp(-t * 9) * minOf(1.0, left / 0.02)
            (sin(2 * PI * notes[i / length] * t) * envelope * 0.18 * Short.MAX_VALUE).toInt().toShort()
        }
    }

    private companion object { const val NOTE_MS = 180 }
}
