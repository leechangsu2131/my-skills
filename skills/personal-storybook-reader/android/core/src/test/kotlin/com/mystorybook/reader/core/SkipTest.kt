package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class SkipTest {
    private val length = 60_000L

    @Test fun `5초 뒤로와 앞으로`() {
        assertEquals(25_000, Skip.target(30_000, -Skip.STEP_MS, length))
        assertEquals(35_000, Skip.target(30_000, Skip.STEP_MS, length))
    }

    @Test fun `처음보다 앞으로는 안 간다`() {
        assertEquals(0, Skip.target(2_000, -Skip.STEP_MS, length))
        assertEquals(0, Skip.target(0, -Skip.STEP_MS, length))
    }

    @Test fun `앞으로 눌러 바로 끝나 버리지 않는다`() {
        assertEquals(59_000, Skip.target(57_000, Skip.STEP_MS, length))
    }

    @Test fun `끝 1초 안에서 앞으로를 눌러도 뒤로 밀리지 않는다`() {
        assertEquals(59_500, Skip.target(59_500, Skip.STEP_MS, length))
    }

    @Test fun `아주 짧은 녹음에서도 음수가 되지 않는다`() {
        assertEquals(300, Skip.target(300, Skip.STEP_MS, 800))
        assertEquals(0, Skip.target(300, -Skip.STEP_MS, 800))
    }

    @Test fun `되감은 뒤 다시 시작하면 같은 표시가 또 울린다`() {
        val cue = PageCue(listOf(30_000)).apply { start(0) }
        assertTrue(cue.reached(30_050))
        val back = Skip.target(31_000, -Skip.STEP_MS, length)
        cue.start(back)
        assertFalse(cue.reached(back))
        assertTrue(cue.reached(30_000))
    }

    @Test fun `앞으로 건너뛴 표시는 울리지 않는다`() {
        val cue = PageCue(listOf(30_000, 40_000)).apply { start(0) }
        val ahead = Skip.target(28_000, Skip.STEP_MS, length)
        cue.start(ahead)
        assertFalse(cue.reached(ahead + 100))
        assertTrue(cue.reached(40_000))
    }
}
