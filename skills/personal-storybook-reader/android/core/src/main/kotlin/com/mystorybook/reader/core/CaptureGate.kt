package com.mystorybook.reader.core

/**
 * 모르는 책을 언제 한 장 저장할지 정한다. 카메라를 모르므로 시간과 숫자만 받는다.
 *
 * 저장하는 때: 화면에 큰 변화가 있은 뒤(책을 가져다 댐) → 모르는 것이 [stillMs] 동안 가만히 있음.
 * - 처음부터 가만히 있는 방·무늬 이불은 찍지 않는다(변화가 먼저 있어야 함).
 * - 한 번 저장하면 다시 큰 변화가 있을 때까지 안 찍는다. 그래도 잇달아 찍지 않게 [cooldownMs] 를 둔다.
 * - 읽는 중(busy)이나 아는 책(known)일 때는 안 찍고, 그 뒤에도 새 변화가 있어야 한다.
 *
 * 숫자들은 처음 값이다. 진짜 폰에서 보고 다시 정한다(T277).
 */
class CaptureGate(
    private val stillMs: Long = 1500,
    private val cooldownMs: Long = 5000,
    /** 이보다 특징점이 적으면 책이 없는 것(빈 바닥). */
    private val minFeatures: Int = 150,
    /** 앞 사진과의 차이(작게 줄인 흑백의 평균 밝기 차, 0~255). 이하면 가만히 있음. */
    private val stillMotion: Double = 8.0,
    /** 이 이상이면 무엇이 새로 들어오거나 치워진 것. */
    private val changeMotion: Double = 25.0,
) {
    private var armed = false
    private var stillSince: Long? = null
    private var stillFrames = 0
    private var lastShot: Long? = null

    /** true 면 지금 사진을 한 장 저장한다. */
    fun onFrame(nowMs: Long, known: Boolean, features: Int, motion: Double, busy: Boolean): Boolean {
        if (known || busy) { reset(); return false }
        if (motion >= changeMotion) armed = true
        if (features < minFeatures || motion > stillMotion) { stillSince = null; stillFrames = 0; return false }
        val since = stillSince ?: nowMs.also { stillSince = it }
        stillFrames++
        if (!armed || stillFrames < MIN_STILL_FRAMES || nowMs - since < stillMs) return false
        if (lastShot?.let { nowMs - it < cooldownMs } == true) return false
        armed = false
        lastShot = nowMs
        return true
    }

    /** 어른 화면에 다녀올 때 등. 다시 큰 변화가 있어야 찍는다. 잇달아 찍기 막는 시간은 남긴다. */
    fun reset() { armed = false; stillSince = null; stillFrames = 0 }

    private companion object {
        /** 사진이 뜸하게 올 때 두 장만 보고 '가만히'라고 하지 않게. */
        const val MIN_STILL_FRAMES = 3
    }
}
