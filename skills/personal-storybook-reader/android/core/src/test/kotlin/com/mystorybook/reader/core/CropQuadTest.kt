package com.mystorybook.reader.core

import org.opencv.core.Point
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class CropQuadTest {
    private val found = listOf(Point(100.0, 200.0), Point(800.0, 210.0), Point(790.0, 1000.0), Point(110.0, 990.0))

    @Test fun `화면 네모의 귀퉁이는 폰 사진에서 가운데 80퍼센트`() {
        assertEquals(listOf(Point(96.0, 128.0), Point(864.0, 128.0), Point(864.0, 1152.0), Point(96.0, 1152.0)),
            CropQuad.box(960, 1280, .8f.toDouble()))
    }

    @Test fun `저절로 못 찾으면 점을 맞추기 전에는 자를 수 없다`() {
        val state = CropState(960, 1280, CropQuad.box(960, 1280, .8))
        state.detected(null)
        assertTrue(state.usable)
        assertFalse(state.canCut)   // 네모 사진이 '자른 것'으로 저장되지 않게
        state.move(0, Point(150.0, 220.0))
        assertTrue(state.moved && state.canCut)
        assertEquals(Point(150.0, 220.0), state.corners[0])
    }

    @Test fun `저절로 찾으면 바로 저장할 수 있다`() {
        val state = CropState(960, 1280, CropQuad.box(960, 1280, .8))
        state.detected(found)
        assertTrue(state.found && state.canCut && !state.moved)
        assertEquals(found, state.corners)
    }

    @Test fun `손으로 맞추는 중에 늦게 온 자동 결과는 버린다`() {
        val state = CropState(960, 1280, CropQuad.box(960, 1280, .8))
        state.move(1, Point(850.0, 100.0))
        val mine = state.corners
        state.detected(found)
        assertEquals(mine, state.corners)
        assertFalse(state.found)
    }

    @Test fun `점은 사진 밖으로 나가지 않는다`() {
        val state = CropState(960, 1280, CropQuad.full(960, 1280))
        state.move(0, Point(-30.0, 5000.0))
        assertEquals(Point(0.0, 1280.0), state.corners[0])
    }

    @Test fun `점이 엇갈리거나 오목하거나 너무 좁으면 펼 수 없다`() {
        fun usable(vararg p: Pair<Int, Int>) = CropQuad.usable(p.map { Point(it.first.toDouble(), it.second.toDouble()) }, 960, 1280)
        assertTrue(usable(100 to 100, 800 to 100, 800 to 1100, 100 to 1100))
        assertFalse(usable(800 to 100, 100 to 100, 800 to 1100, 100 to 1100))    // 위의 두 점이 서로 바뀜
        assertFalse(usable(100 to 100, 100 to 1100, 800 to 1100, 800 to 100))    // 거꾸로 돎(뒤집힌 그림)
        assertFalse(usable(100 to 100, 800 to 100, 300 to 300, 100 to 1100))     // 오목
        assertFalse(usable(100 to 100, 250 to 100, 250 to 250, 100 to 250))      // 3% 보다 작음
        assertTrue(usable(100 to 100, 400 to 100, 400 to 400, 100 to 400))       // 작은 책(7%)은 됨
    }

    @Test fun `다시 자르기는 사진 전체에서 시작하고 점을 옮겨야 저장한다`() {
        val state = CropState(600, 800, CropQuad.full(600, 800))
        assertFalse(state.canCut)
        state.move(2, Point(560.0, 760.0))
        assertTrue(state.canCut)
    }
}
