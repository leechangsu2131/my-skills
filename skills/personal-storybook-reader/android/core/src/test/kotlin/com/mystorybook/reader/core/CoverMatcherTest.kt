package com.mystorybook.reader.core

import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Rect
import org.opencv.core.Scalar
import org.opencv.core.Size
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import java.nio.file.Files
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** 진짜 표지는 저작물이라 저장소에 두지 않는다. 도형으로 가짜 표지를 그려 시험한다. */
class CoverMatcherTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }

    private fun cover(seed: Int, w: Int = 600, h: Int = 800): Mat {
        val r = Random(seed); val m = Mat(h, w, CvType.CV_8U, Scalar(r.nextDouble(90.0, 160.0)))
        repeat(70) {
            val p = Point(r.nextDouble(w.toDouble()), r.nextDouble(h.toDouble())); val c = Scalar(r.nextDouble(255.0))
            if (r.nextBoolean()) Imgproc.circle(m, p, r.nextInt(8, 60), c, -1)
            else Imgproc.rectangle(m, p, Point(p.x + r.nextInt(15, 110), p.y + r.nextInt(15, 110)), c, -1)
        }
        return m
    }

    /** 비스듬히 들고, 한쪽을 손으로 가리고, 조금 흐린 사진. */
    private fun photo(cover: Mat, seed: Int): Mat {
        val r = Random(seed); val out = Mat(960, 1280, CvType.CV_8U, Scalar(120.0)); val masked = cover.clone()
        Imgproc.rectangle(masked, Rect(0, (cover.rows() * .7).toInt(), (cover.cols() * .35).toInt(), (cover.rows() * .3).toInt()), Scalar(170.0), -1)
        val w = cover.cols().toDouble(); val h = cover.rows().toDouble()
        fun j() = r.nextDouble(-45.0, 45.0)
        val from = MatOfPoint2f(Point(0.0, 0.0), Point(w, 0.0), Point(w, h), Point(0.0, h))
        val to = MatOfPoint2f(Point(420 + j(), 140 + j()), Point(900 + j(), 180 + j()), Point(860 + j(), 830 + j()), Point(380 + j(), 790 + j()))
        Imgproc.warpPerspective(masked, out, Imgproc.getPerspectiveTransform(from, to), out.size(), Imgproc.INTER_LINEAR, Core.BORDER_CONSTANT, Scalar(120.0))
        Imgproc.GaussianBlur(out, out, Size(0.0, 0.0), 1.2)
        return out
    }

    private fun jpeg(m: Mat) = MatOfByte().also { Imgcodecs.imencode(".jpg", m, it) }.toArray()

    @Test fun `기울고 가려진 표지를 찾고 모르는 책은 모름`() {
        val matcher = CoverMatcher((1..12).map { "책 $it" to CoverMatcher.extract(cover(it)) })
        for (i in 1..12) assertEquals("책 $i", matcher.identify(photo(cover(i), i)).title)
        for (i in 101..112) assertNull(matcher.identify(photo(cover(i), i)).title)
    }

    @Test fun `빈 화면과 표지가 없는 목록은 모름`() {
        val blank = Mat(960, 1280, CvType.CV_8U, Scalar(128.0))
        assertNull(CoverMatcher(listOf("책" to CoverMatcher.extract(cover(1)))).identify(blank).title)
        assertNull(CoverMatcher(emptyList()).identify(cover(1)).title)
    }

    @Test fun `거울에 비친 표지는 그 책으로 보지 않는다`() {
        val flipped = Mat(); Core.flip(cover(3), flipped, 1)
        assertNull(CoverMatcher(listOf("책" to CoverMatcher.extract(cover(3)))).identify(flipped).title)
    }

    @Test fun `큰 사진으로 등록해도 찾는다`() {
        val big = Mat(); Imgproc.resize(cover(4), big, Size(3000.0, 4000.0), 0.0, 0.0, Imgproc.INTER_CUBIC)
        val f = CoverMatcher.extract(big)
        assertEquals(1000, f.height)
        assertEquals("책", CoverMatcher(listOf("책" to f)).identify(photo(cover(4), 4)).title)
    }

    @Test fun `옛 판 특징점 파일은 읽지 않아 사진에서 다시 뽑는다`() {
        val bytes = java.io.ByteArrayOutputStream().also { CoverMatcher.extract(cover(6)).write(it) }.toByteArray()
        assertNotNull(CoverFeatures.read(bytes.inputStream()))
        bytes[3] = 1 // 판 번호 1 — 특징점이 센 순서가 아니어서 앞쪽만 추려 볼 수 없다
        assertNull(CoverFeatures.read(bytes.inputStream()))
    }

    @Test fun `등록하고 껐다 켜도 남고, 다시 찍거나 지울 수 있다`() {
        val dir = Files.createTempDirectory("표지").toFile()
        val store = CoverStore(dir)
        assertNull(store.add("빈 표지", jpeg(Mat(800, 600, CvType.CV_8U, Scalar(128.0)))))
        assertNotNull(store.add("사과가 쿵", jpeg(cover(5))))
        assertEquals("사과가 쿵", CoverStore(dir).matcher().identify(photo(cover(5), 5)).title)

        store.add("달님 안녕", jpeg(cover(5)))          // 같은 사진 → 새 제목으로 옮김
        assertEquals(listOf("달님 안녕"), store.covers().map { it.title })

        dir.listFiles()!!.first { it.extension == "feat" }.writeText("깨진 파일")
        assertEquals("달님 안녕", CoverStore(dir).matcher().identify(photo(cover(5), 5)).title)

        store.remove("달님안녕")
        assertTrue(store.covers().isEmpty()); assertEquals(0, store.matcher().size)
        dir.deleteRecursively()
    }
}
