package com.mystorybook.reader.core

import org.opencv.calib3d.Calib3d
import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfDMatch
import org.opencv.core.MatOfKeyPoint
import org.opencv.core.MatOfPoint
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Size
import org.opencv.features2d.BFMatcher
import org.opencv.features2d.SIFT
import org.opencv.imgproc.Imgproc
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.util.stream.Collectors
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * 표지 한 장의 특징점. SIFT 값은 0~255 정수라 바이트로 담아 저장·메모리를 4분의 1로 줄인다.
 * [width]·[height] 는 특징점을 뽑은(줄인) 그림의 크기.
 */
class CoverFeatures(val width: Int, val height: Int, val xy: FloatArray, val desc: ByteArray) {
    val count get() = xy.size / 2

    fun write(out: OutputStream) = DataOutputStream(out.buffered()).run {
        writeInt(VERSION); writeInt(width); writeInt(height); writeInt(count)
        xy.forEach(::writeFloat)
        write(desc)
        flush()
    }

    internal fun descMat(): Mat {
        val floats = FloatArray(desc.size) { (desc[it].toInt() and 0xff).toFloat() }
        return Mat(count, DIM, CvType.CV_32F).also { if (count > 0) it.put(0, 0, floats) }
    }

    companion object {
        const val VERSION = 1
        const val DIM = 128

        /** 다른 판이거나 깨진 파일이면 null — 부르는 쪽이 사진에서 다시 뽑는다. */
        fun read(input: InputStream): CoverFeatures? = try {
            DataInputStream(input.buffered()).run {
                if (readInt() != VERSION) return null
                val w = readInt(); val h = readInt(); val n = readInt()
                if (n !in 0..5000) return null
                CoverFeatures(w, h, FloatArray(n * 2) { readFloat() }, ByteArray(n * DIM).also(::readFully))
            }
        } catch (_: java.io.IOException) { null }
    }
}

/** 표지 하나의 점수. [coverage] 는 일치점이 퍼진 4×4 칸 수, [spreadX]·[spreadY] 는 표지 너비·높이에서 차지한 비율(0~1). */
data class Score(val title: String, val inliers: Int, val coverage: Int, val spreadX: Float, val spreadY: Float)

data class Recognition(val title: String?, val candidates: List<Score>, val elapsedMs: Long)

/**
 * 등록된 표지 안에서만 책을 찾는다. 확실하지 않으면 title = null('모름').
 * 엉뚱한 책을 트는 것이 '모름'보다 나쁘다 — 문턱을 낮추기 전에 reader.py evaluate 로 다시 잰다.
 * 문턱과 순서는 reader.py 의 identify_image·decide 와 같다.
 */
class CoverMatcher(covers: List<Pair<String, CoverFeatures>>) {
    private class Entry(val title: String, val key: String, val f: CoverFeatures, val desc: Mat)

    private val entries = covers.filter { it.second.count >= 8 }
        .map { (title, f) -> Entry(title, Titles.key(title), f, f.descMat()) }
    val size get() = entries.size

    fun identify(gray: Mat): Recognition {
        val start = System.nanoTime()
        val query = extract(gray, QUERY_FEATURES)
        val scores = if (query.count < 8) emptyList() else {
            val desc = query.descMat()
            try { entries.parallelStream().map { it.key to score(it, query, desc) }.collect(Collectors.toList()) } finally { desc.release() }
        }
        // 한 책에 표지가 여럿이면 가장 잘 맞은 것 하나만 남긴다.
        val best = scores.groupBy({ it.first }, { it.second })
            .map { (_, list) -> list.maxBy { it.inliers } }.sortedByDescending { it.inliers }
        return Recognition(decide(best), best.take(3), (System.nanoTime() - start) / 1_000_000)
    }

    private fun decide(best: List<Score>): String? {
        val top = best.firstOrNull() ?: return null
        val second = max(1, best.getOrNull(1)?.inliers ?: 0)
        val sure = top.inliers >= MIN_MATCHES &&
            top.coverage >= MIN_COVERAGE_CELLS &&
            top.spreadY >= .25f && top.spreadX >= .20f &&
            top.inliers.toDouble() / second >= MIN_WIN_RATIO
        return if (sure) top.title else null
    }

    private fun score(entry: Entry, query: CoverFeatures, queryDesc: Mat): Score {
        val none = Score(entry.title, 0, 0, 0f, 0f)
        val pairs = ArrayList<MatOfDMatch>()
        BFMatcher.create(Core.NORM_L2, false).knnMatch(entry.desc, queryDesc, pairs, 2)
        val src = ArrayList<Point>(); val dst = ArrayList<Point>()
        for (pair in pairs) {
            val m = pair.toArray(); pair.release()
            if (m.size < 2 || m[0].distance >= .75f * m[1].distance) continue
            src += entry.f.point(m[0].queryIdx); dst += query.point(m[0].trainIdx)
        }
        if (src.size < 6) return none

        val a = MatOfPoint2f(*src.toTypedArray()); val b = MatOfPoint2f(*dst.toTypedArray()); val mask = Mat()
        val h = Calib3d.findHomography(a, b, Calib3d.RANSAC, 4.0, mask)
        try {
            if (h.empty() || !plausible(h, entry.f)) return none
            val hits = src.filterIndexed { i, _ -> mask.get(i, 0)[0] != 0.0 }
            if (hits.isEmpty()) return none
            val cells = hits.map { p -> cell(p.x, entry.f.width) to cell(p.y, entry.f.height) }.toSet().size
            return Score(
                entry.title, hits.size, cells,
                ((hits.maxOf { it.x } - hits.minOf { it.x }) / entry.f.width).toFloat(),
                ((hits.maxOf { it.y } - hits.minOf { it.y }) / entry.f.height).toFloat(),
            )
        } finally { a.release(); b.release(); mask.release(); h.release() }
    }

    /** 찾은 자리가 정말 책 한 권 모양인가: 볼록하고, 너무 작지 않고, 뒤집히지 않았다. */
    private fun plausible(h: Mat, f: CoverFeatures): Boolean {
        val w = f.width.toDouble(); val t = f.height.toDouble()
        val from = MatOfPoint2f(Point(0.0, 0.0), Point(w, 0.0), Point(w, t), Point(0.0, t)); val to = MatOfPoint2f()
        Core.perspectiveTransform(from, to, h)
        val corners = MatOfPoint(*to.toArray())
        val det = h.get(0, 0)[0] * h.get(1, 1)[0] - h.get(0, 1)[0] * h.get(1, 0)[0]
        val ok = det > 0 && Imgproc.isContourConvex(corners) && abs(Imgproc.contourArea(to)) > 8000
        from.release(); to.release(); corners.release()
        return ok
    }

    companion object {
        const val MIN_MATCHES = 15
        const val MIN_WIN_RATIO = 1.5
        const val MIN_COVERAGE_CELLS = 5
        const val COVER_FEATURES = 600
        const val QUERY_FEATURES = 1200
        private const val MAX_SIDE = 1000

        private fun CoverFeatures.point(i: Int) = Point(xy[i * 2].toDouble(), xy[i * 2 + 1].toDouble())
        private fun cell(v: Double, size: Int) = (v / max(1, size) * 4).toInt().coerceIn(0, 3)

        /** 회색 그림에서 특징점을 뽑는다. 큰 그림은 긴 쪽 1000 으로 줄인다. */
        fun extract(gray: Mat, features: Int = COVER_FEATURES): CoverFeatures {
            val longest = max(gray.cols(), gray.rows())
            val work = if (longest <= MAX_SIDE) gray else Mat().also {
                val r = MAX_SIDE.toDouble() / longest
                Imgproc.resize(gray, it, Size((gray.cols() * r).roundToInt().toDouble(), (gray.rows() * r).roundToInt().toDouble()), 0.0, 0.0, Imgproc.INTER_AREA)
            }
            val points = MatOfKeyPoint(); val desc = Mat(); val noMask = Mat()
            SIFT.create(features, 3, .02, 10.0, 1.6).detectAndCompute(work, noMask, points, desc)
            val kp = points.toArray()
            val floats = FloatArray(kp.size * CoverFeatures.DIM)
            if (kp.isNotEmpty()) desc.get(0, 0, floats)
            val result = CoverFeatures(
                work.cols(), work.rows(),
                FloatArray(kp.size * 2) { val p = kp[it / 2].pt; (if (it % 2 == 0) p.x else p.y).toFloat() },
                ByteArray(floats.size) { floats[it].roundToInt().coerceIn(0, 255).toByte() },
            )
            points.release(); desc.release(); noMask.release()
            if (work !== gray) work.release()
            return result
        }
    }
}
