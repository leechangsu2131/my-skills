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
import org.opencv.core.TermCriteria
import org.opencv.imgproc.Imgproc
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * 책 여러 권을 바닥에 펼쳐 놓고 위에서 찍은 사진 한 장에서 표지를 하나씩 찾는다.
 * 엉뚱한 조각을 내놓는 것보다 못 찾는 쪽이 낫다(못 찾은 책은 다시 찍으면 된다).
 *
 * 줄인 사진(긴 쪽 [LONG_SIDE])에서 여러 방법(경계 세기·바닥색과 다른 곳)으로 덩어리를 만들고,
 * 덩어리마다 네 변을 맞춘 뒤 '책 한 권'이라는 근거를 모두 통과한 것만 남긴다.
 * 경계 세기는 바닥의 잡음 크기로 나눈 값이라, 나뭇결처럼 거친 바닥에서는 문턱이 저절로 올라간다.
 */
object SheetSplitter {
    /** 표지 네 모서리. 사진 속 자리(픽셀), 왼쪽 위부터 시계 방향. */
    data class Quad(val corners: List<Point>) { init { require(corners.size == 4) } }

    private const val LONG_SIDE = 1008
    /** [cut] 결과의 긴 쪽 한계. CoverMatcher 는 1000 으로 줄여 쓴다. */
    private const val CUT_MAX_SIDE = 1600
    /** 긴 변/짧은 변. 책 두 권이 붙은 덩어리는 대개 이보다 길쭉하다(A4 1.41 은 통과). */
    private const val MAX_ASPECT = 1.45

    /** 한 화소에 값 하나인 그림. */
    private class Plane(val w: Int, val h: Int, val v: FloatArray) {
        fun at(x: Double, y: Double) = v[y.roundToInt().coerceIn(0, h - 1) * w + x.roundToInt().coerceIn(0, w - 1)]
        fun mat() = Mat(h, w, CvType.CV_32F).also { it.put(0, 0, v) }
        /** 가장자리 4% 띠의 값 — 바닥이 어떤지 여기서 잰다. */
        fun border(): FloatArray {
            val b = max(4, (min(w, h) * .04).toInt())
            val out = FloatArray(w * h - max(0, w - 2 * b) * max(0, h - 2 * b))
            var n = 0
            for (y in 0 until h) for (x in 0 until w) if (y < b || y >= h - b || x < b || x >= w - b) out[n++] = v[y * w + x]
            return out
        }
        companion object {
            fun of(m: Mat) = Plane(m.cols(), m.rows(), FloatArray(m.cols() * m.rows()).also { m.get(0, 0, it) })
        }
    }

    /** 덩어리를 검사할 때 보는 그림들. */
    private class Scene(
        /** 경계 세기(바닥 잡음 = 1). */ val edge: Plane,
        /** 더 뭉갠 것 — 흰 바닥 위 흰 책처럼 흐린 테두리용. */ val faint: Plane,
        /** 바닥색에서 떨어진 정도. */ val color: Plane, val colorFloor: Float,
        /** 나누지 않은 경계 세기. */ val texture: Plane, val textureFloor: Float,
        /** 나뭇결·이불처럼 거친 바닥인가. */ val textured: Boolean,
    )

    private class Candidate(val area: Double, val strength: Double, val corners: Array<Point>)

    /** [photo] 는 BGR 컬러. 윗줄 왼쪽부터 차례로. 없으면 빈 목록. */
    fun find(photo: Mat): List<Quad> {
        val longest = max(photo.cols(), photo.rows())
        if (longest < 200) return emptyList()
        val scale = LONG_SIDE.toDouble() / longest
        val small = Mat()
        Imgproc.resize(photo, small, Size((photo.cols() * scale).roundToInt().toDouble(), (photo.rows() * scale).roundToInt().toDouble()), 0.0, 0.0, Imgproc.INTER_AREA)
        val scene = analyze(small)
        small.release()

        val found = ArrayList<Candidate>()
        for (mask in masks(scene)) {
            found += candidates(mask, scene)
            mask.release()
        }
        // 통과한 것만 테두리에 붙인다 — 무엇을 책으로 볼지는 바꾸지 않는다.
        val tight = pick(found).map { snap(scene.edge, it) ?: it }
        return rows(tight).map { c -> Quad(c.map { Point((it.x + .5) / scale - .5, (it.y + .5) / scale - .5) }) }
    }

    /** 비스듬한 표지를 반듯하게 편 그림(BGR). 다 쓰면 release. */
    fun cut(photo: Mat, quad: Quad): Mat {
        val c = quad.corners
        var w = (dist(c[0], c[1]) + dist(c[3], c[2])) / 2
        var h = (dist(c[1], c[2]) + dist(c[0], c[3])) / 2
        val r = min(1.0, CUT_MAX_SIDE / max(w, h))
        w = max(1.0, (w * r).roundToInt().toDouble()); h = max(1.0, (h * r).roundToInt().toDouble())
        val from = MatOfPoint2f(*c.toTypedArray())
        val to = MatOfPoint2f(Point(0.0, 0.0), Point(w, 0.0), Point(w, h), Point(0.0, h))
        val m = Imgproc.getPerspectiveTransform(from, to)
        val out = Mat()
        Imgproc.warpPerspective(photo, out, m, Size(w, h), Imgproc.INTER_LINEAR, Core.BORDER_REPLICATE)
        from.release(); to.release(); m.release()
        return out
    }

    // ── 그림 준비 ────────────────────────────────────────────

    private fun analyze(small: Mat): Scene {
        // 소수 Lab: 8비트로 바꾸면 흰색끼리의 옅은 차이가 뭉개진다.
        val scaled = Mat(); small.convertTo(scaled, CvType.CV_32F, 1.0 / 255)
        val lab = Mat(); Imgproc.cvtColor(scaled, lab, Imgproc.COLOR_BGR2Lab)
        val channels = ArrayList<Mat>(); Core.split(lab, channels)
        channels[0].convertTo(channels[0], CvType.CV_32F, 2.55)

        fun blurred(sigma: Double) = channels.map { c -> Mat().also { Imgproc.GaussianBlur(c, it, Size(0.0, 0.0), sigma) } }
        val near = blurred(1.0); val far = blurred(2.2)
        val (gx, gy) = gradients(near)
        val tx = max(.8f, percentile(gx.border(), 97.0)); val ty = max(.8f, percentile(gy.border(), 97.0))
        val edge = normalized(gx, gy, tx, ty)
        val texture = Plane(gx.w, gx.h, FloatArray(gx.v.size) { hypot(gx.v[it], gy.v[it]) })
        val (fx, fy) = gradients(far)
        val faint = normalized(fx, fy, max(.35f, percentile(fx.border(), 97.0)), max(.35f, percentile(fy.border(), 97.0)))
        (channels + near + far + listOf(scaled, lab)).forEach { it.release() }

        val color = floorDistance(small)
        return Scene(
            edge, faint, color, percentile(color.border(), 97.0),
            texture, percentile(texture.border(), 50.0), max(tx, ty) > 4f,
        )
    }

    /** 채널마다 가로·세로 변화를 구해 가장 큰 것. 나뭇결은 한 방향만 거칠어 둘을 따로 둔다. */
    private fun gradients(channels: List<Mat>): Pair<Plane, Plane> {
        fun one(dx: Int, dy: Int): Plane {
            var best: Mat? = null
            for (c in channels) {
                val d = Mat(); Imgproc.Sobel(c, d, CvType.CV_32F, dx, dy, 3, .25)
                Core.absdiff(d, Scalar(0.0), d)
                best = best?.also { Core.max(it, d, it); d.release() } ?: d
            }
            return Plane.of(best!!).also { best.release() }
        }
        return one(1, 0) to one(0, 1)
    }

    private fun normalized(gx: Plane, gy: Plane, tx: Float, ty: Float) =
        Plane(gx.w, gx.h, FloatArray(gx.v.size) { hypot(gx.v[it] / tx, gy.v[it] / ty) })

    /** 가장자리에서 바닥색 세 가지를 뽑고, 화소마다 가장 가까운 바닥색과의 거리. */
    private fun floorDistance(small: Mat): Plane {
        val soft = Mat(); Imgproc.GaussianBlur(small, soft, Size(0.0, 0.0), 1.0)
        val lab = Mat(); Imgproc.cvtColor(soft, lab, Imgproc.COLOR_BGR2Lab)
        val w = lab.cols(); val h = lab.rows()
        val bytes = ByteArray(w * h * 3); lab.get(0, 0, bytes)
        soft.release(); lab.release()
        // 밝기는 반만 친다(그림자·조명).
        fun value(i: Int, c: Int) = (bytes[i * 3 + c].toInt() and 0xff) * if (c == 0) .5f else 1f

        val b = max(4, (min(w, h) * .04).toInt())
        val picks = ArrayList<Int>()
        var n = 0
        for (y in 0 until h) for (x in 0 until w) if (y < b || y >= h - b || x < b || x >= w - b) if (n++ % 7 == 0) picks += y * w + x
        val data = Mat(picks.size, 3, CvType.CV_32F)
        data.put(0, 0, FloatArray(picks.size * 3) { value(picks[it / 3], it % 3) })
        val labels = Mat(); val centers = Mat()
        Core.setRNGSeed(1)
        Core.kmeans(data, 3, labels, TermCriteria(TermCriteria.MAX_ITER, 10, 1.0), 2, Core.KMEANS_PP_CENTERS, centers)
        val c = FloatArray(9); centers.get(0, 0, c)
        data.release(); labels.release(); centers.release()

        return Plane(w, h, FloatArray(w * h) { i ->
            val l = value(i, 0); val a = value(i, 1); val bb = value(i, 2)
            var best = Float.MAX_VALUE
            for (k in 0 until 3) {
                val d0 = l - c[k * 3]; val d1 = a - c[k * 3 + 1]; val d2 = bb - c[k * 3 + 2]
                best = min(best, d0 * d0 + d1 * d1 + d2 * d2)
            }
            sqrt(best)
        })
    }

    /** 책일 것 같은 곳을 칠한 그림 여러 가지. 문턱 하나로는 바닥마다 다 맞지 않는다. */
    private fun masks(s: Scene): List<Mat> {
        fun mask(on: (Int) -> Boolean): Mat {
            val bytes = ByteArray(s.edge.v.size) { if (on(it)) -1 else 0 }
            return Mat(s.edge.h, s.edge.w, CvType.CV_8U).also { it.put(0, 0, bytes) }
        }
        val pd = s.colorFloor
        fun colorLimit(k: Float, add: Float) = max(pd * k, pd + add)
        val mid = colorLimit(2f, 12f)
        return listOf(1.3f, 2.2f, 4.5f).map { k -> mask { s.edge.v[it] > k } } +
            listOf(1.2f, 2f).map { k -> mask { s.faint.v[it] > k } } +
            listOf(colorLimit(1.2f, 3f), mid, colorLimit(3f, 28f)).map { t -> mask { s.color.v[it] > t } } +
            listOf(mask { s.edge.v[it] > 1.3f || s.color.v[it] > mid })
    }

    // ── 덩어리 → 네모 ────────────────────────────────────────

    private fun candidates(mask: Mat, s: Scene): List<Candidate> {
        val pad = 8
        val padded = Mat(); Core.copyMakeBorder(mask, padded, pad, pad, pad, pad, Core.BORDER_CONSTANT, Scalar(0.0))
        val small = Imgproc.getStructuringElement(Imgproc.MORPH_ELLIPSE, Size(5.0, 5.0))
        val wide = Imgproc.getStructuringElement(Imgproc.MORPH_ELLIPSE, Size(11.0, 11.0))
        Imgproc.morphologyEx(padded, padded, Imgproc.MORPH_CLOSE, small)
        // 바깥 테두리만 칠한 뒤 가는 선(마룻바닥 틈·결)은 지운다.
        val outer = contours(padded, Imgproc.CHAIN_APPROX_SIMPLE)
        val filled = Mat.zeros(padded.size(), CvType.CV_8U)
        Imgproc.drawContours(filled, outer, -1, Scalar(255.0), -1)
        Imgproc.morphologyEx(filled, filled, Imgproc.MORPH_OPEN, wide)
        val inner = filled.submat(Rect(pad, pad, mask.cols(), mask.rows()))
        val shapes = contours(inner, Imgproc.CHAIN_APPROX_NONE)

        val w = mask.cols(); val h = mask.rows(); val whole = (w * h).toDouble()
        val out = ArrayList<Candidate>()
        for (shape in shapes) {
            val area = Imgproc.contourArea(shape)
            if (area < .012 * whole || area > .3 * whole) continue
            val box = Imgproc.boundingRect(shape)
            // 사진 가장자리에 닿으면 잘린 책.
            if (box.x <= 2 || box.y <= 2 || box.x + box.width >= w - 2 || box.y + box.height >= h - 2) continue
            val points = shape.toArray()
            val hull = hull(points)
            if (area / polygonArea(hull) < .94) continue
            val q = fitQuad(points, hull) ?: continue
            if (!bookShaped(q)) continue
            val fill = area / polygonArea(q)
            if (fill < .93 || fill > 1.04) continue
            val quadArea = polygonArea(q)
            if (q.any { it.x < 2 || it.y < 2 || it.x > w - 3 || it.y > h - 3 }) continue
            val strength = verify(s, q) ?: continue
            if (twoBooks(s, q)) continue
            out += Candidate(quadArea, strength, q)
        }
        (outer + shapes).forEach { it.release() }
        listOf(padded, small, wide, inner, filled).forEach { it.release() }
        return out
    }

    private fun contours(mask: Mat, method: Int): List<MatOfPoint> {
        val list = ArrayList<MatOfPoint>(); val hierarchy = Mat()
        Imgproc.findContours(mask, list, hierarchy, Imgproc.RETR_EXTERNAL, method)
        hierarchy.release()
        return list
    }

    private fun hull(points: Array<Point>): Array<Point> {
        val m = MatOfPoint(*points); val index = MatOfInt()
        Imgproc.convexHull(m, index)
        val out = index.toArray().map { points[it] }.toTypedArray()
        m.release(); index.release()
        return out
    }

    /** 네 변마다 가운데 부분의 점에 직선을 맞춰 교점을 모서리로 — 둥근 모서리에 끌려가지 않는다. */
    private fun fitQuad(points: Array<Point>, hull: Array<Point>): Array<Point>? {
        val curve = MatOfPoint2f(*hull); val approx = MatOfPoint2f()
        val length = Imgproc.arcLength(curve, true)
        var rough: Array<Point>? = null
        var k = .01
        while (k < .12) {
            Imgproc.approxPolyDP(curve, approx, k * length, true)
            val found = approx.toArray()
            if (found.size == 4) { rough = found; break }
            if (found.size < 4) break
            k += .005
        }
        if (rough == null) rough = Array(4) { Point() }.also { Imgproc.minAreaRect(curve).points(it) }
        curve.release(); approx.release()
        val start = clockwise(rough)

        val lines = ArrayList<Pair<Point, Point>>()
        for (i in 0 until 4) {
            val a = start[i]; val b = start[(i + 1) % 4]
            val len = dist(a, b)
            if (len < 1) return null
            val d = Point((b.x - a.x) / len, (b.y - a.y) / len)
            val near = points.filter { p ->
                val t = ((p.x - a.x) * d.x + (p.y - a.y) * d.y) / len
                t > .15 && t < .85 && abs(-(p.x - a.x) * d.y + (p.y - a.y) * d.x) < max(4.0, .06 * len)
            }
            if (near.size < 8) return null
            val cloud = MatOfPoint2f(*near.toTypedArray()); val line = Mat()
            Imgproc.fitLine(cloud, line, Imgproc.DIST_HUBER, 0.0, .01, .01)
            val v = FloatArray(4); line.get(0, 0, v)
            cloud.release(); line.release()
            lines += Point(v[2].toDouble(), v[3].toDouble()) to Point(v[0].toDouble(), v[1].toDouble())
        }
        return corners(lines)
    }

    /**
     * 덩어리에 그림자가 붙으면 네모가 커진다: 변마다 조금 안쪽에 훨씬 또렷하고 **끊기지 않는** 경계가 있으면 거기로 옮긴다.
     * 끊기지 않는지(아래 20% 값)를 보는 까닭: 가운데 값만 보면 표지 가장자리의 그림에 끌려간다.
     */
    private fun snap(edge: Plane, q: Array<Point>): Array<Point>? {
        val reach = max(9.0, .04 * sides(q).minOrNull()!!).toInt()
        val offsets = DoubleArray(4)
        for (i in 0 until 4) {
            fun values(off: Int) = FloatArray(40) { edge.beside(q, i, .1 + .8 * it / 39, off.toDouble()) }
            val here = (-1..1).maxOf { percentile(values(it), 50.0) }
            val best = (-reach..-3).maxByOrNull { percentile(values(it), 20.0) } ?: continue
            if (percentile(values(best), 20.0) > max(here * 1.3f, 2f)) offsets[i] = best.toDouble()
        }
        return corners((0 until 4).map { shifted(q, it, offsets[it]) })
    }

    /** 변 [i] 를 [d] 화소 바깥으로 옮긴 직선(점, 방향). */
    private fun shifted(q: Array<Point>, i: Int, d: Double): Pair<Point, Point> {
        val a = q[i]; val b = q[(i + 1) % 4]
        val len = dist(a, b)
        val u = Point((b.x - a.x) / len, (b.y - a.y) / len)
        return Point(a.x + u.y * d, a.y - u.x * d) to u
    }

    /** 이웃한 두 직선(점, 방향)의 교점 넷. */
    private fun corners(lines: List<Pair<Point, Point>>): Array<Point>? {
        val out = Array(4) { Point() }
        for (i in 0 until 4) {
            val (p1, d1) = lines[(i + 3) % 4]; val (p2, d2) = lines[i]
            val det = d1.x * -d2.y - -d2.x * d1.y
            if (abs(det) < .2) return null
            val t = ((p2.x - p1.x) * -d2.y - -d2.x * (p2.y - p1.y)) / det
            out[i] = Point(p1.x + t * d1.x, p1.y + t * d1.y)
        }
        return out
    }

    private fun clockwise(q: Array<Point>): Array<Point> {
        val cx = q.sumOf { it.x } / 4; val cy = q.sumOf { it.y } / 4
        val turned = q.sortedBy { atan2(it.y - cy, it.x - cx) }
        val first = turned.indices.minByOrNull { turned[it].x + turned[it].y }!!
        return Array(4) { turned[(first + it) % 4] }
    }

    private fun dist(a: Point, b: Point) = hypot(a.x - b.x, a.y - b.y)
    private fun sides(q: Array<Point>) = DoubleArray(4) { dist(q[it], q[(it + 1) % 4]) }

    private fun polygonArea(p: Array<Point>): Double {
        var sum = 0.0
        for (i in p.indices) { val a = p[i]; val b = p[(i + 1) % p.size]; sum += a.x * b.y - b.x * a.y }
        return abs(sum) / 2
    }

    private fun bookShaped(q: Array<Point>): Boolean {
        val s = sides(q)
        if (s.minOrNull()!! < 60) return false
        if (min(s[0], s[2]) / max(s[0], s[2]) < .82 || min(s[1], s[3]) / max(s[1], s[3]) < .82) return false
        val w = (s[0] + s[2]) / 2; val h = (s[1] + s[3]) / 2
        if (max(w, h) / min(w, h) > MAX_ASPECT) return false
        return (0 until 4).all { i ->
            val p = q[i]; val a = q[(i + 3) % 4]; val b = q[(i + 1) % 4]
            val cos = ((a.x - p.x) * (b.x - p.x) + (a.y - p.y) * (b.y - p.y)) / (dist(p, a) * dist(p, b))
            Math.toDegrees(acos(cos.coerceIn(-1.0, 1.0))) in 70.0..110.0
        }
    }

    // ── 책 한 권이 맞는가 ────────────────────────────────────

    /** 변 [i] 위의 [t](0~1) 자리에서 바깥으로 [off] 화소 떨어진 점의 값. */
    private fun Plane.beside(q: Array<Point>, i: Int, t: Double, off: Double): Float {
        val a = q[i]; val b = q[(i + 1) % 4]
        val len = dist(a, b)
        return at(a.x + (b.x - a.x) * t + (b.y - a.y) / len * off, a.y + (b.y - a.y) * t - (b.x - a.x) / len * off)
    }

    /** 통과하면 테두리의 뚜렷함, 아니면 null. */
    private fun verify(s: Scene, q: Array<Point>): Double? {
        // 1) 네 변 모두 따라가며 실제 경계가 있다.
        var strength = 0.0
        for (i in 0 until 4) {
            var on = 0
            for (n in 0 until 50) {
                val t = .1 + .8 * n / 49
                var best = 0f
                for (off in -3..3) best = max(best, s.edge.beside(q, i, t, off.toDouble()))
                // 결 따라 놓인 변은 결 잡음에 묻힌다: 안은 바닥색이 아니고 밖은 바닥색이어도 경계로 친다.
                if (best > 1.1f || s.color.beside(q, i, t, -5.0) - s.color.beside(q, i, t, 5.0) > max(s.colorFloor, 8f)) on++
                strength += min(best, 20f) / 50.0
            }
            if (on < 35) return null
        }

        // 2) 둘레 바깥 띠는 바닥이다: 조용하고, 바닥색이고, 거친 바닥이면 거칠다.
        //    표지 안의 네모 그림만 잡으면 띠에 표지 글씨·테두리·매끈한 여백이 걸린다.
        val side = sides(q).minOrNull()!!
        val outer = expand(q, .12 * side) ?: return null
        val inner = expand(q, max(7.0, .04 * side)) ?: return null
        val x0 = floor(outer.minOf { it.x }).toInt().coerceIn(0, s.edge.w - 1)
        val y0 = floor(outer.minOf { it.y }).toInt().coerceIn(0, s.edge.h - 1)
        val x1 = ceil(outer.maxOf { it.x }).toInt().coerceIn(0, s.edge.w - 1)
        val y1 = ceil(outer.maxOf { it.y }).toInt().coerceIn(0, s.edge.h - 1)
        val ring = Mat.zeros(y1 - y0 + 1, x1 - x0 + 1, CvType.CV_8U)
        for ((poly, value) in listOf(outer to 255.0, inner to 0.0)) {
            val p = MatOfPoint(*poly.map { Point((it.x - x0).roundToInt().toDouble(), (it.y - y0).roundToInt().toDouble()) }.toTypedArray())
            Imgproc.fillPoly(ring, listOf(p), Scalar(value))
            p.release()
        }
        val width = ring.cols()
        val bytes = ByteArray(width * ring.rows()); ring.get(0, 0, bytes)
        ring.release()
        val colors = FloatArray(bytes.size); val textures = FloatArray(bytes.size)
        var count = 0; var busy = 0
        for (k in bytes.indices) if (bytes[k] != 0.toByte()) {
            val at = (y0 + k / width) * s.edge.w + x0 + k % width
            if (s.edge.v[at] > 1.7f) busy++
            colors[count] = s.color.v[at]; textures[count] = s.texture.v[at]; count++
        }
        if (count == 0) return null
        if (busy > count * if (s.textured) .1 else .05) return null
        if (percentile(colors.copyOf(count), 50.0) > max(s.colorFloor * 1.3f, s.colorFloor + 8f)) return null
        if (s.textured) {
            if (percentile(textures.copyOf(count), 50.0) < .4f * s.textureFloor) return null
        } else if (faintOutline(s.faint, q)) return null
        return strength / 4
    }

    /**
     * 매끈한 바닥에서: 어느 변과 나란히 조금 바깥에 흐린 선이 있고 그 선이 변과 함께 끝나면,
     * 지금 네모는 흰 표지 안의 그림이다(바깥 선 = 표지 끝).
     */
    private fun faintOutline(faint: Plane, q: Array<Point>): Boolean {
        val side = sides(q).minOrNull()!!
        fun share(i: Int, ts: DoubleArray, d: Double) = ts.count { t ->
            faint.beside(q, i, t, d - 1) > 1f || faint.beside(q, i, t, d) > 1f || faint.beside(q, i, t, d + 1) > 1f
        }.toDouble() / ts.size
        val along = DoubleArray(60) { .08 + .84 * it / 59 }
        val beyond = DoubleArray(30) { if (it < 15) -.6 + .35 * it / 14 else 1.25 + .35 * (it - 15) / 14 }
        for (i in 0 until 4) {
            var d = max(8.0, .05 * side)
            while (d < .34 * side) {
                // 마룻바닥 틈처럼 변을 지나서도 이어지는 선은 표지 끝이 아니다.
                if (share(i, along, d) > .7 && share(i, beyond, d) < .4) return true
                d += 2.0
            }
        }
        return false
    }

    /** 네 변을 [d] 화소씩 바깥으로. */
    private fun expand(q: Array<Point>, d: Double): Array<Point>? = corners((0 until 4).map { shifted(q, it, d) })

    /** 길쭉한 네모의 가운데를 끝에서 끝까지 가로지르는 선이 있으면 붙은 두 권으로 본다. */
    private fun twoBooks(s: Scene, q: Array<Point>): Boolean {
        val len = sides(q)
        var w = (len[0] + len[2]).toInt() / 2; var h = (len[1] + len[3]).toInt() / 2
        if (max(w, h).toDouble() / min(w, h) < 1.3) return false
        val from = MatOfPoint2f(*q)
        val to = MatOfPoint2f(Point(0.0, 0.0), Point(w.toDouble(), 0.0), Point(w.toDouble(), h.toDouble()), Point(0.0, h.toDouble()))
        val m = Imgproc.getPerspectiveTransform(from, to)
        val edge = s.edge.mat(); var flat = Mat()
        Imgproc.warpPerspective(edge, flat, m, Size(w.toDouble(), h.toDouble()))
        if (h > w) flat = flat.t().also { flat.release(); w = h.also { h = w } }
        val v = Plane.of(flat)
        listOf(from, to, m, edge, flat).forEach { it.release() }
        return ((w * .35).toInt() until (w * .65).toInt()).any { x ->
            var on = 0
            for (y in 4 until h - 4) if ((-2..2).any { v.v[y * w + (x + it).coerceIn(0, w - 1)] > 1.5f }) on++
            on > (h - 8) * .93
        }
    }

    // ── 고르기 ───────────────────────────────────────────────

    /** 겹치는 것끼리 묶어 바깥 것(표지 전체)을, 크기가 비슷하면 테두리가 뚜렷한 것을 남긴다. */
    private fun pick(found: List<Candidate>): List<Array<Point>> {
        val groups = ArrayList<ArrayList<Candidate>>()
        for (c in found.sortedByDescending { it.area }) {
            val group = groups.firstOrNull { overlap(it[0].corners, c.corners) > .3 * min(it[0].area, c.area) }
            if (group == null) groups.add(arrayListOf(c)) else group.add(c)
        }
        return groups.map { g -> g.filter { it.area > .9 * g[0].area }.maxByOrNull { it.strength }!!.corners }
    }

    private fun overlap(a: Array<Point>, b: Array<Point>): Double {
        val x = MatOfPoint2f(*a); val y = MatOfPoint2f(*b); val out = Mat()
        val area = Imgproc.intersectConvexConvex(x, y, out).toDouble()
        x.release(); y.release(); out.release()
        return area
    }

    /** 윗줄 왼쪽부터. */
    private fun rows(quads: List<Array<Point>>): List<Array<Point>> {
        if (quads.isEmpty()) return quads
        fun cx(q: Array<Point>) = q.sumOf { it.x } / 4
        fun cy(q: Array<Point>) = q.sumOf { it.y } / 4
        val heights = quads.map { q -> q.maxOf { it.y } - q.minOf { it.y } }.sorted()
        val gap = heights[heights.size / 2] / 2
        val out = ArrayList<Array<Point>>()
        var row = ArrayList<Array<Point>>()
        for (q in quads.sortedBy { cy(it) }) {
            if (row.isNotEmpty() && cy(q) - cy(row[0]) > gap) { out += row.sortedBy { cx(it) }; row = ArrayList() }
            row.add(q)
        }
        out += row.sortedBy { cx(it) }
        return out
    }

    private fun percentile(values: FloatArray, p: Double): Float {
        if (values.isEmpty()) return 0f
        val sorted = values.copyOf().also { it.sort() }
        return sorted[((sorted.size - 1) * p / 100).roundToInt()]
    }
}
