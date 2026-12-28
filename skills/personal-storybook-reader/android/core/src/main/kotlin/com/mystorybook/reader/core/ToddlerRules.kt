package com.mystorybook.reader.core

import kotlin.math.PI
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

/** ⚙ 를 누른 결과. */
enum class GearPress { NOTHING, TOGGLE_FIX, OPEN_PARENT }

/** 아이가 스치듯 누른 ⚙ 는 무시한다. [FIX_MS] 이상 누르면 '고치며 읽기'를 켜고 끄고, [PARENT_MS] 에 닿으면 어른 화면. */
object GearHold {
    const val FIX_MS = 1000L
    const val PARENT_MS = 3000L

    /** [cancelled] 는 밖으로 끌었거나 누르기가 끊긴 것. */
    fun decide(heldMs: Long, cancelled: Boolean): GearPress = when {
        cancelled || heldMs < FIX_MS -> GearPress.NOTHING
        heldMs < PARENT_MS -> GearPress.TOGGLE_FIX
        else -> GearPress.OPEN_PARENT
    }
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
