package com.mystorybook.reader.core

import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Scalar
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import kotlin.math.abs
import kotlin.math.max
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** 폰이 주는 크기(768×1024)의 가짜 바닥에 도형 표지 한 권. 진짜 표지·사진은 저장소에 두지 않는다. */
class CoverCutterTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }

    private fun floor(r: Random): Mat {
        val small = Mat(170, 4, CvType.CV_32F); Core.randn(small, 0.0, 9.0)
        val grain = Mat(); Imgproc.resize(small, grain, Size(768.0, 1024.0), 0.0, 0.0, Imgproc.INTER_CUBIC)
        val three = Mat(); Core.merge(listOf(grain, grain, grain), three)
        val m = Mat(1024, 768, CvType.CV_32FC3, Scalar(165.0, 170.0, 175.0)); Core.add(m, three, m)
        var y = r.nextInt(40, 160)
        while (y < 1024) { Imgproc.line(m, Point(0.0, y.toDouble()), Point(768.0, y + 12.0), Scalar(110.0, 115.0, 120.0), 2); y += 190 }
        return Mat().also { m.convertTo(it, CvType.CV_8UC3); listOf(small, grain, three, m).forEach(Mat::release) }
    }

    private fun cover(r: Random): Mat {
        val m = Mat(700, 700, CvType.CV_8UC3, Scalar(30.0, r.nextInt(120, 200).toDouble(), r.nextInt(200, 245).toDouble()))
        repeat(60) {
            val p = Point(r.nextInt(60, 640).toDouble(), r.nextInt(60, 640).toDouble())
            Imgproc.circle(m, p, r.nextInt(12, 50), Scalar(r.nextInt(255).toDouble(), r.nextInt(255).toDouble(), r.nextInt(255).toDouble()), -1)
        }
        return m
    }

    private fun put(floor: Mat, cover: Mat, at: List<Point>) {
        val s = cover.size()
        val from = MatOfPoint2f(Point(0.0, 0.0), Point(s.width, 0.0), Point(s.width, s.height), Point(0.0, s.height))
        val to = MatOfPoint2f(*at.toTypedArray()); val h = Imgproc.getPerspectiveTransform(from, to)
        val art = Mat(); val mask = Mat(); val full = Mat(cover.size(), CvType.CV_8U, Scalar(255.0))
        Imgproc.warpPerspective(cover, art, h, floor.size()); Imgproc.warpPerspective(full, mask, h, floor.size(), Imgproc.INTER_NEAREST)
        art.copyTo(floor, mask)
        listOf(from, to, h, art, mask, full).forEach { it.release() }
    }

    private fun off(found: SheetSplitter.Quad, at: List<Point>) =
        found.corners.zip(at).maxOf { (a, b) -> max(abs(a.x - b.x), abs(a.y - b.y)) }

    @Test fun `비스듬히 놓인 네모난 책에서 바닥을 잘라 낸다`() {
        repeat(8) { seed ->
            val r = Random(seed); val photo = floor(r); val art = cover(r)
            fun j() = r.nextDouble(-18.0, 18.0)
            val at = listOf(Point(100 + j(), 230 + j()), Point(660 + j(), 215 + j()), Point(670 + j(), 790 + j()), Point(95 + j(), 800 + j()))
            put(photo, art, at)
            val found = assertNotNull(CoverCutter.find(photo), "씨앗 $seed")
            assertTrue(off(found, at) < 20, "씨앗 $seed 귀퉁이 ${off(found, at)}px")
            photo.release(); art.release()
        }
    }

    @Test fun `양옆이 사진 끝에 닿은 책은 위아래 바닥만 잘라 낸다`() {
        val r = Random(4); val photo = floor(r); val art = cover(r)
        put(photo, art, listOf(Point(-6.0, 170.0), Point(775.0, 165.0), Point(778.0, 860.0), Point(-4.0, 870.0)))
        val c = assertNotNull(CoverCutter.find(photo)).corners
        assertTrue(abs(c[0].y - 170) < 20 && abs(c[2].y - 860) < 20, "$c")
        assertTrue(c[0].x < 20 && c[1].x > 748, "$c")
        assertTrue(c.all { it.x in 0.0..768.0 && it.y in 0.0..1024.0 }, "$c")
        photo.release(); art.release()
    }

    /** 가운데를 책으로 보고 시작하므로 빈 바닥은 가려내지 못한다. 찍은 사진은 어른이 보고 저장한다. */
    @Test fun `책 모양이 아니면 자르지 않는다`() {
        val photo = floor(Random(2))
        Imgproc.circle(photo, Point(384.0, 512.0), 290, Scalar(40.0, 60.0, 200.0), -1)
        assertNull(CoverCutter.find(photo))
        photo.release()
    }

    @Test fun `같은 사진은 늘 같게 자르고 편 그림은 책 모양이다`() {
        val r = Random(1); val photo = floor(r); val art = cover(r)
        put(photo, art, listOf(Point(110.0, 240.0), Point(650.0, 230.0), Point(660.0, 780.0), Point(100.0, 790.0)))
        assertEquals(CoverCutter.find(photo), CoverCutter.find(photo))
        val cut = assertNotNull(CoverCutter.cut(photo))
        assertTrue(cut.cols().toDouble() / cut.rows() in .95..1.05, "${cut.size()}")
        listOf(photo, art, cut).forEach { it.release() }
    }
}
