package com.mystorybook.reader.core

import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ToddlerRulesTest {
    @Test fun `연달아 두드리면 첫 번만 받는다`() {
        val guard = TapGuard()
        assertTrue(guard.accept(0))
        for (t in 1..20) assertFalse(guard.accept(t * 300L))
    }

    @Test fun `잠깐 쉬었다 누르면 다시 받는다`() {
        val guard = TapGuard()
        assertTrue(guard.accept(1000))
        assertFalse(guard.accept(1799))
        assertTrue(guard.accept(2599))
    }

    @Test fun `톱니는 그냥 누르거나 조금 움직여서는 안 열린다`() {
        for (dx in listOf(0f, -1f, -40f, -79.9f)) assertFalse(GearSwipe.opens(dx, 0f), "$dx")
    }

    @Test fun `톱니를 왼쪽으로 80 이상 밀면 열린다`() {
        for (dx in listOf(-80f, -120f, -400f)) assertTrue(GearSwipe.opens(dx, 0f), "$dx")
        assertTrue(GearSwipe.opens(-80f, 40f))
        assertTrue(GearSwipe.opens(-100f, -50f))
    }

    @Test fun `오른쪽이나 위아래나 비스듬히 그으면 안 열린다`() {
        assertFalse(GearSwipe.opens(120f, 0f))
        assertFalse(GearSwipe.opens(0f, 300f))
        assertFalse(GearSwipe.opens(-80f, 41f))
        assertFalse(GearSwipe.opens(-100f, -51f))
    }

    @Test fun `상태 소리는 서로 다르고 1초보다 짧다`() {
        val all = ToddlerSound.entries.map { it.samples() }
        for (samples in all) {
            assertTrue(samples.size in 1 until Chime.SAMPLE_RATE)
            assertTrue(samples.any { abs(it.toInt()) > 1000 })
            assertTrue(abs(samples.first().toInt()) < 100 && abs(samples.last().toInt()) < 1000)
        }
        for (i in all.indices) for (j in i + 1 until all.size) assertFalse(all[i].contentEquals(all[j]))
    }
}
