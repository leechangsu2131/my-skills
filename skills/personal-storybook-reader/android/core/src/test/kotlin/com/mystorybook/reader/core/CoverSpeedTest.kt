package com.mystorybook.reader.core

import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Rect
import org.opencv.core.Scalar
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/**
 * 책이 많을 때: 먼저 추려 보는 방식이 모두 끝까지 보는 방식과 같은 답을 내고, 더 빠른가.
 * 가짜 표지는 진짜 표지처럼 특징점이 600개 가까이 나오도록 작은 도형을 많이 그린다.
 */
class CoverSpeedTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }

    private fun draw(m: Mat, r: Random, shapes: Int) = repeat(shapes) {
        val p = Point(r.nextDouble(m.cols().toDouble()), r.nextDouble(m.rows().toDouble())); val c = Scalar(r.nextDouble(255.0))
        if (r.nextBoolean()) Imgproc.circle(m, p, r.nextInt(4, 30), c, -1)
        else Imgproc.rectangle(m, p, Point(p.x + r.nextInt(8, 55), p.y + r.nextInt(8, 55)), c, -1)
    }

    private fun cover(seed: Int): Mat {
        val r = Random(seed); val m = Mat(800, 600, CvType.CV_8U, Scalar(r.nextDouble(90.0, 160.0)))
        draw(m, r, 260)
        return m
    }

    /** 시리즈 책처럼 그림 대부분이 같고 아래 [changed] 만큼만 다른 표지. */
    private fun sequel(seed: Int, changed: Double): Mat = cover(seed).also { m ->
        val part = m.submat(Rect(0, (800 * (1 - changed)).toInt(), 600, (800 * changed).toInt()))
        part.setTo(Scalar(128.0))
        draw(part, Random(seed + 5000), (260 * changed).toInt())
        part.release()
    }

    /** 비스듬히 들고, 한쪽을 손으로 가리고, 흐린 사진. [blur] 가 클수록 어려운 사진. */
    private fun photo(cover: Mat, seed: Int, blur: Double): Mat {
        val r = Random(seed); val out = Mat(960, 1280, CvType.CV_8U, Scalar(120.0)); val masked = cover.clone()
        Imgproc.rectangle(masked, Rect(0, 560, 210, 240), Scalar(170.0), -1)
        fun j() = r.nextDouble(-45.0, 45.0)
        val from = MatOfPoint2f(Point(0.0, 0.0), Point(600.0, 0.0), Point(600.0, 800.0), Point(0.0, 800.0))
        val to = MatOfPoint2f(Point(420 + j(), 140 + j()), Point(900 + j(), 180 + j()), Point(860 + j(), 830 + j()), Point(380 + j(), 790 + j()))
        val h = Imgproc.getPerspectiveTransform(from, to)
        Imgproc.warpPerspective(masked, out, h, out.size(), Imgproc.INTER_LINEAR, Core.BORDER_CONSTANT, Scalar(120.0))
        Imgproc.GaussianBlur(out, out, Size(0.0, 0.0), blur)
        masked.release(); from.release(); to.release(); h.release()
        return out
    }

    @Test fun `120권에서 추려 보아도 답이 같고 빨라진다`() {
        // 1~100 은 서로 다른 책, 101~120 은 1~20 의 후속편(닮은 표지).
        val books = (1..100).map { "책 $it" to cover(it) } +
            (1..20).map { "후속 $it" to sequel(it, if (it <= 10) .5 else .25) }
        val matcher = CoverMatcher(books.map { (title, m) -> title to CoverMatcher.extract(m) })
        assertEquals(120, matcher.size)

        // 아는 책 60장(후속편이 있는 책과 후속편 20권 포함), 모르는 책 60장(그중 20장은 아는 책과 닮은 표지).
        val known = ((1..20) + (31..50) + (101..120)).mapIndexed { n, i -> photo(books[i - 1].second, n, if (n % 3 == 0) 2.2 else 1.2) }
        val unknown = (1..40).map { photo(cover(900 + it), it, 1.2) } +
            (41..60).map { photo(sequel(it, .5), it, 1.2) }

        matcher.identify(known[0]); matcher.identify(known[0], prefilter = false)   // 첫 실행 준비 시간은 빼고 잰다
        var fullMs = 0L; var fastMs = 0L; var extractMs = 0L; var found = 0
        val different = ArrayList<String>()
        for ((n, shot) in (known + unknown).withIndex()) {
            val start = System.nanoTime()
            CoverMatcher.extract(shot, CoverMatcher.QUERY_FEATURES) // 추리기와 상관없이 늘 드는 시간
            extractMs += (System.nanoTime() - start) / 1_000_000
            val full = matcher.identify(shot, prefilter = false); val fast = matcher.identify(shot)
            fullMs += full.elapsedMs; fastMs += fast.elapsedMs
            if (fast.title != null) found++
            if (full.title != fast.title) different += "사진 $n: 모두 보기 ${full.title} / 추리기 ${fast.title}"
        }
        println("120권 · 한 장 평균: 모두 보기 ${fullMs / 120}ms → 추리기 ${fastMs / 120}ms (${"%.1f".format(fullMs.toDouble() / fastMs)}배) · 그중 사진 특징점 뽑기 ${extractMs / 120}ms · 찾은 책 $found")
        assertEquals(emptyList<String>(), different)
        // 전체 시간 비율은 PC·OpenCV 빌드마다 특징점 뽑는 속도가 달라 흔들린다(교사 PC 2.1배, 2026-12-26).
        // 그래서 뽑는 시간을 뺀 '책 고르기'가 2배 넘게 빨라졌는지를 막고, 전체 값은 위에 찍는다.
        assertTrue(fullMs - extractMs >= (fastMs - extractMs) * 2, "추리기가 충분히 빠르지 않음: $fullMs → $fastMs ms (뽑기 $extractMs ms)")
    }
}
