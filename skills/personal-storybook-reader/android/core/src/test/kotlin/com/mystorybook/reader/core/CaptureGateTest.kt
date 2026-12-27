package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals

class CaptureGateTest {
    private val gate = CaptureGate()
    private var now = 0L

    /** 200ms 마다 한 장씩 [ms] 동안 넣고 저장한 횟수를 센다. */
    private fun show(ms: Long, features: Int = 500, motion: Double = 2.0, known: Boolean = false, busy: Boolean = false): Int {
        var shots = 0
        val end = now + ms
        while (now < end) {
            if (gate.onFrame(now, known, features, motion, busy)) shots++
            now += 200
        }
        return shots
    }

    private fun bringIn() = show(400, motion = 60.0)

    @Test fun heldBookIsSavedOnce() {
        bringIn()
        assertEquals(0, show(1200))
        assertEquals(1, show(1000))
        assertEquals(0, show(20_000))
    }

    @Test fun sceneThatWasAlwaysThereIsNotSaved() = assertEquals(0, show(10_000))

    @Test fun emptyFloorIsNotSaved() {
        bringIn()
        assertEquals(0, show(5000, features = 20))
    }

    @Test fun shakingBookIsNotSaved() {
        bringIn()
        assertEquals(0, show(5000, motion = 15.0))
    }

    @Test fun shortStopsBetweenShakesDoNotAddUp() {
        bringIn()
        repeat(5) { assertEquals(0, show(1000) + show(200, motion = 15.0)) }
    }

    @Test fun takenAwayAndBroughtAgainIsSavedAgain() {
        bringIn(); assertEquals(1, show(3000))
        bringIn(); show(4000, features = 20)
        bringIn(); assertEquals(1, show(3000))
    }

    @Test fun quickSwapsWaitForCooldown() {
        bringIn(); assertEquals(1, show(2000))
        bringIn(); assertEquals(0, show(1800))
        assertEquals(1, show(3000))
    }

    @Test fun knownBookIsNotSaved() {
        bringIn()
        assertEquals(0, show(5000, known = true))
        assertEquals(0, show(5000))
    }

    @Test fun pagesAreNotSavedWhileReading() {
        repeat(3) { assertEquals(0, show(600, motion = 60.0, busy = true) + show(3000, busy = true)) }
        assertEquals(0, show(5000))
    }

    @Test fun twoSlowFramesAreNotEnough() {
        assertEquals(false, gate.onFrame(0, false, 500, 60.0, false))
        assertEquals(false, gate.onFrame(100, false, 500, 2.0, false))
        assertEquals(false, gate.onFrame(2000, false, 500, 2.0, false))
        assertEquals(true, gate.onFrame(2200, false, 500, 2.0, false))
    }
}
