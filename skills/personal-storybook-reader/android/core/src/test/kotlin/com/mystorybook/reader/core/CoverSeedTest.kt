package com.mystorybook.reader.core

import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.core.Point
import org.opencv.core.Scalar
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class CoverSeedTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }
    private fun art(seed: Int): ByteArray {
        val m = Mat(800, 600, CvType.CV_8U, Scalar(100.0 + seed))
        repeat(90) { i -> Imgproc.circle(m, Point(((i * 71 + seed * 13) % 590).toDouble(), ((i * 97 + seed * 19) % 790).toDouble()), 7 + (i % 25), Scalar((i * 29 + seed * 7) % 255.0), -1) }
        return MatOfByte().also { Imgcodecs.imencode(".jpg", m, it) }.toArray()
    }

    @Test fun `미리 넣은 표지는 한 번만 처리하고 지워도 되살아나지 않는다`() {
        val dir = Files.createTempDirectory("seed-cover").toFile(); val store = CoverStore(dir); val jpeg = art(1)
        assertEquals(CoverStore.SeedResult.ADDED, store.seed("사과", jpeg))
        assertEquals(CoverStore.SeedResult.ALREADY_SEEN, store.seed("사과", jpeg))
        store.remove("사과")
        assertEquals(CoverStore.SeedResult.ALREADY_SEEN, store.seed("사과", jpeg)); assertTrue(store.covers().isEmpty())
        dir.deleteRecursively()
    }

    @Test fun `직접 찍은 표지는 지키고 미리 넣은 표지는 새 그림으로 바꾼다`() {
        val dir = Files.createTempDirectory("seed-cover").toFile(); val store = CoverStore(dir)
        val user = art(2); val seed = art(3); val next = art(4)
        store.add("직접", user)
        assertEquals(CoverStore.SeedResult.KEPT, store.seed("직접", seed)); assertEquals(1, store.covers().size)
        store.seed("미리", art(7)); assertEquals(CoverStore.SeedResult.REPLACED, store.seed("미리", next))
        assertEquals(2, store.covers().size)
        dir.deleteRecursively()
    }

    @Test fun `밋밋한 표지도 id를 기록하고 직접 찍으면 미리 넣은 것이 지워진다`() {
        val dir = Files.createTempDirectory("seed-cover").toFile(); val store = CoverStore(dir)
        val plain = Mat(800, 600, CvType.CV_8U, Scalar(128.0)); val bytes = MatOfByte().also { Imgcodecs.imencode(".jpg", plain, it) }.toArray()
        assertEquals(CoverStore.SeedResult.UNUSABLE, store.seed("빈", bytes)); assertEquals(CoverStore.SeedResult.ALREADY_SEEN, store.seed("빈", bytes))
        store.seed("바꿈", art(5)); assertEquals(1, store.covers().size)
        store.add("바꿈", art(6)); assertEquals(1, store.covers().size)
        store.add("바꿈", art(8)); assertEquals(2, store.covers().size)   // 직접 찍은 것끼리는 지우지 않는다
        dir.deleteRecursively()
    }
}
