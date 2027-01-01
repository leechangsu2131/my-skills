package com.mystorybook.reader.core

import org.opencv.core.Point

/**
 * 찍은 사진 위에서 표지 귀퉁이 넷을 맞추는 규칙(→ ISSUE-018). 좌표는 사진의 픽셀, 차례는 왼쪽 위부터 시계 방향.
 * 저절로 자르기가 못 찾았는데 네모 사진이 몰래 저장되지 않게, 화면은 [CropState.canCut] 일 때만 '자르고 저장'을 연다.
 */
object CropQuad {
    /** 이보다 좁으면(사진 넓이의 3%) 잘못 끈 것으로 본다. */
    private const val MIN_AREA = .03

    /** 화면의 네모(가운데 [guide] 만큼)의 귀퉁이. 저절로 찾기 전과 못 찾았을 때 여기서 시작한다. */
    fun box(width: Int, height: Int, guide: Double): List<Point> {
        val w = (width * guide).toInt(); val h = (height * guide).toInt()
        val left = (width - w) / 2; val top = (height - h) / 2
        return rect(left, top, left + w, top + h)
    }

    /** 사진 전체. 이미 저장한 표지를 다시 자를 때 여기서 시작한다. */
    fun full(width: Int, height: Int): List<Point> = rect(0, 0, width, height)

    /** 펼 수 있는 네모인가: 볼록하고, 점이 엇갈리지 않았고(시계 방향), 너무 좁지 않다. */
    fun usable(corners: List<Point>, width: Int, height: Int): Boolean {
        if (corners.size != 4) return false
        var twice = 0.0
        for (i in 0 until 4) {
            val a = corners[i]; val b = corners[(i + 1) % 4]; val c = corners[(i + 2) % 4]
            if ((b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x) <= 0) return false
            twice += a.x * b.y - b.x * a.y
        }
        return twice / 2 >= width.toDouble() * height * MIN_AREA
    }

    private fun rect(left: Int, top: Int, right: Int, bottom: Int) = listOf(
        Point(left.toDouble(), top.toDouble()), Point(right.toDouble(), top.toDouble()),
        Point(right.toDouble(), bottom.toDouble()), Point(left.toDouble(), bottom.toDouble()),
    )
}

/** 귀퉁이를 맞추는 화면 하나의 상태. */
class CropState(val width: Int, val height: Int, start: List<Point>) {
    var corners: List<Point> = start.map(::inside)
        private set
    /** 저절로 찾은 네모를 쓰고 있는가. */
    var found = false
        private set
    /** 손으로 점을 옮겼는가. */
    var moved = false
        private set

    val usable: Boolean get() = CropQuad.usable(corners, width, height)

    /** '자르고 저장'을 열어도 되는가: 저절로 찾았거나 손으로 맞춘, 펼 수 있는 네모. */
    val canCut: Boolean get() = (found || moved) && usable

    /** 저절로 자르기 결과(못 찾으면 null). 늦게 왔는데 이미 손으로 맞추는 중이면 버린다. */
    fun detected(quad: List<Point>?) {
        if (quad == null || moved) return
        corners = quad.map(::inside)
        found = true
    }

    /** [index] 번째 점을 옮긴다. 사진 밖으로는 나가지 않는다. */
    fun move(index: Int, to: Point) {
        corners = corners.mapIndexed { i, old -> if (i == index) inside(to) else old }
        moved = true
    }

    private fun inside(p: Point) = Point(p.x.coerceIn(0.0, width.toDouble()), p.y.coerceIn(0.0, height.toDouble()))
}
