package com.mystorybook.reader.core

import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfInt
import org.opencv.core.MatOfPoint
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Rect
import org.opencv.core.Scalar
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * 가운데에 놓고 찍은 책 한 권에서 표지만 찾는다. 뒤에 보이는 바닥·옷까지 표지로 기억하면
 * 같은 바닥에 놓인 다른 책을 이 책으로 안다(ISSUE-018).
 *
 * 가운데는 책, 가장자리는 바닥이라 보고 색으로 둘을 가른 뒤(grabCut) 네 변을 맞춘다.
 * 책 한 권 모양이 아니면 null — 부르는 쪽은 네모 그대로 쓴다. 여러 권은 [SheetSplitter].
 */
object CoverCutter {
    private const val SIDE = 320.0
    private const val ROUNDS = 3
    /** 책이 사진 끝에 닿으면 그쪽 가장자리는 바닥이 아니다. (양옆이 바닥, 위아래가 바닥) */
    private val FLOORS = listOf(true to true, false to true, true to false)

    /** [photo] 는 BGR 컬러. 네 귀퉁이는 왼쪽 위부터 시계 방향, [photo] 의 픽셀. */
    fun find(photo: Mat): SheetSplitter.Quad? {
        val longest = max(photo.cols(), photo.rows())
        if (longest < 200) return null
        val scale = SIDE / longest
        val small = Mat()
        Imgproc.resize(photo, small, Size((photo.cols() * scale).roundToInt().toDouble(), (photo.rows() * scale).roundToInt().toDouble()), 0.0, 0.0, Imgproc.INTER_AREA)
        Imgproc.GaussianBlur(small, small, Size(0.0, 0.0), 1.0)
        try {
            for ((sides, ends) in FLOORS) {
                val outline = outline(small, sides, ends) ?: continue
                val corners = corners(outline, small.cols(), small.rows()) ?: continue
                return SheetSplitter.Quad(corners.map { Point(it.x / scale, it.y / scale) })
            }
            return null
        } finally { small.release() }
    }

    /** 표지만 반듯하게 편 그림(BGR). 못 찾으면 null. 다 쓰면 release. */
    fun cut(photo: Mat): Mat? = find(photo)?.let { SheetSplitter.cut(photo, it) }

    /** 책으로 갈라진 덩어리의 테두리 점들. */
    private fun outline(small: Mat, sides: Boolean, ends: Boolean): List<Point>? {
        val w = small.cols(); val h = small.rows()
        val mask = Mat(h, w, CvType.CV_8U, Scalar(Imgproc.GC_PR_BGD.toDouble()))
        fun fill(x0: Int, y0: Int, x1: Int, y1: Int, kind: Int) =
            mask.submat(Rect(x0, y0, x1 - x0, y1 - y0)).let { it.setTo(Scalar(kind.toDouble())); it.release() }
        val left = if (sides) (w * .10).toInt() else 0
        val top = if (ends) (h * .12).toInt() else 0
        fill(left, top, w - left, h - top, Imgproc.GC_PR_FGD)
        val edge = max(2, (min(w, h) * .03).roundToInt())
        if (ends) { fill(0, 0, w, edge, Imgproc.GC_BGD); fill(0, h - edge, w, h, Imgproc.GC_BGD) }
        if (sides) { fill(0, 0, edge, h, Imgproc.GC_BGD); fill(w - edge, 0, w, h, Imgproc.GC_BGD) }
        fill((w * .32).toInt(), (h * .38).toInt(), (w * .68).toInt(), (h * .62).toInt(), Imgproc.GC_FGD)

        val floor = Mat(); val book = Mat(); val tree = Mat(); val padded = Mat()
        val brush = Imgproc.getStructuringElement(Imgproc.MORPH_ELLIPSE, Size(9.0, 9.0))
        val found = ArrayList<MatOfPoint>()
        try {
            Core.setRNGSeed(1)   // 같은 사진이면 늘 같은 답
            Imgproc.grabCut(small, mask, Rect(), floor, book, ROUNDS, Imgproc.GC_INIT_WITH_MASK)
            val kinds = ByteArray(w * h).also { mask.get(0, 0, it) }
            mask.put(0, 0, ByteArray(w * h) { (kinds[it].toInt() and 1).toByte() })   // 책(1)·아마 책(3) → 1
            Core.copyMakeBorder(mask, padded, PAD, PAD, PAD, PAD, Core.BORDER_CONSTANT, Scalar(0.0))
            Imgproc.morphologyEx(padded, padded, Imgproc.MORPH_CLOSE, brush)
            Imgproc.morphologyEx(padded, padded, Imgproc.MORPH_OPEN, brush)
            Imgproc.findContours(padded, found, tree, Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_NONE)
            return found.maxByOrNull { Imgproc.contourArea(it) }?.toArray()
                ?.map { Point((it.x - PAD).coerceIn(0.0, w - 1.0), (it.y - PAD).coerceIn(0.0, h - 1.0)) }
        } finally { (found + listOf(mask, floor, book, tree, padded, brush)).forEach { it.release() } }
    }

    /** 테두리 점에 네 변을 맞춰 귀퉁이 넷(둥근 귀퉁이는 빼고 잰다). 책 한 권 모양이 아니면 null. */
    private fun corners(outline: List<Point>, w: Int, h: Int): List<Point>? {
        val hull = hull(outline)
        val size = area(hull)
        if (size < .15 * w * h || size > .97 * w * h || area(outline) / size < .92) return null
        val rough = fourSides(hull) ?: return null
        val lines = rough.indices.map { side(outline, rough[it], rough[(it + 1) % 4]) ?: return null }
        val c = lines.indices.map { cross(lines[(it + 3) % 4], lines[it]) ?: return null }

        val out = .03 * w
        if (c.any { it.x < -out || it.y < -out || it.x > w + out || it.y > h + out }) return null
        if (size / area(c) !in .92..1.08) return null
        val turns = c.indices.map { i ->
            val a = c[i]; val b = c[(i + 1) % 4]; val d = c[(i + 2) % 4]
            (b.x - a.x) * (d.y - b.y) - (b.y - a.y) * (d.x - b.x)
        }
        val clockwise = when { turns.all { it > 0 } -> c; turns.all { it < 0 } -> c.reversed(); else -> return null }
        val e = clockwise.indices.map { i -> clockwise[(i + 1) % 4].let { hypot(it.x - clockwise[i].x, it.y - clockwise[i].y) } }
        if (min(e[0], e[2]) < .75 * max(e[0], e[2]) || min(e[1], e[3]) < .75 * max(e[1], e[3])) return null
        if (max(e[0] + e[2], e[1] + e[3]) > 1.9 * min(e[0] + e[2], e[1] + e[3])) return null
        val first = clockwise.indices.minByOrNull { clockwise[it].x + clockwise[it].y }!!
        return clockwise.indices.map { clockwise[(first + it) % 4] }
            .map { Point(it.x.coerceIn(0.0, w - 1.0), it.y.coerceIn(0.0, h - 1.0)) }
    }

    private fun hull(points: List<Point>): List<Point> {
        val all = MatOfPoint(*points.toTypedArray()); val at = MatOfInt()
        try { Imgproc.convexHull(all, at); return at.toArray().map { points[it] } } finally { all.release(); at.release() }
    }

    private fun area(points: List<Point>): Double {
        val m = MatOfPoint2f(*points.toTypedArray())
        try { return Imgproc.contourArea(m) } finally { m.release() }
    }

    /** 볼록한 테두리를 점 넷으로 줄인다. */
    private fun fourSides(hull: List<Point>): List<Point>? {
        val m = MatOfPoint2f(*hull.toTypedArray()); val less = MatOfPoint2f()
        try {
            val round = Imgproc.arcLength(m, true)
            for (step in 0 until 20) {
                Imgproc.approxPolyDP(m, less, (.02 + .005 * step) * round, true)
                if (less.rows() == 4) return less.toList()
                if (less.rows() < 4) return null
            }
            return null
        } finally { m.release(); less.release() }
    }

    /** 변 하나의 가운데 토막에 맞춘 곧은 줄 (방향 x·y, 지나는 점 x·y). */
    private fun side(outline: List<Point>, a: Point, b: Point): DoubleArray? {
        val long = hypot(b.x - a.x, b.y - a.y)
        if (long < 1) return null
        val dx = (b.x - a.x) / long; val dy = (b.y - a.y) / long
        val near = outline.filter { p ->
            val along = (p.x - a.x) * dx + (p.y - a.y) * dy
            along > .12 * long && along < .88 * long && abs((p.x - a.x) * -dy + (p.y - a.y) * dx) < .06 * long
        }
        if (near.size < 10) return null
        val m = MatOfPoint2f(*near.toTypedArray()); val line = Mat()
        try {
            Imgproc.fitLine(m, line, Imgproc.DIST_HUBER, 0.0, .01, .01)
            return DoubleArray(4) { line.get(it, 0)[0] }
        } finally { m.release(); line.release() }
    }

    private fun cross(a: DoubleArray, b: DoubleArray): Point? {
        val det = b[0] * a[1] - a[0] * b[1]
        if (abs(det) < .3) return null   // 거의 나란한 두 변
        val t = (b[0] * (b[3] - a[3]) - b[1] * (b[2] - a[2])) / det
        return Point(a[2] + a[0] * t, a[3] + a[1] * t)
    }

    private const val PAD = 12
}
