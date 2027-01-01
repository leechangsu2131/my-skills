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
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** 어른 화면 [다시 자르기]: 그 표지의 사진만 바뀐다. */
class CoverReplaceTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }

    private fun art(seed: Int): ByteArray {
        val m = Mat(800, 600, CvType.CV_8U, Scalar(100.0 + seed))
        repeat(90) { i -> Imgproc.circle(m, Point(((i * 71 + seed * 13) % 590).toDouble(), ((i * 97 + seed * 19) % 790).toDouble()), 7 + (i % 25), Scalar((i * 29 + seed * 7) % 255.0), -1) }
        return MatOfByte().also { Imgcodecs.imencode(".jpg", m, it) }.toArray()
    }

    @Test fun `같은 책의 다른 사진과 차례는 그대로이고 옛 파일은 지운다`() {
        val dir = Files.createTempDirectory("replace-cover").toFile(); val store = CoverStore(dir)
        val first = store.add("콩", art(1))!!; val second = store.add("콩", art(2))!!; val other = store.add("사과", art(3))!!
        assertTrue(store.replace(first.id, art(4)))
        val now = store.covers()
        assertEquals(listOf("콩", "콩", "사과"), now.map { it.title })
        assertEquals(listOf(second.id, other.id), listOf(now[1].id, now[2].id))
        assertTrue(store.photo(now[0]).isFile)
        assertFalse(store.photo(first).isFile)
        assertFalse(dir.resolve("${first.id}.feat").exists())
        assertTrue(art(4).contentEquals(store.photo(now[0]).readBytes()))
        dir.deleteRecursively()
    }

    @Test fun `밋밋한 사진이나 없는 표지면 아무것도 바꾸지 않는다`() {
        val dir = Files.createTempDirectory("replace-cover").toFile(); val store = CoverStore(dir)
        val cover = store.add("콩", art(1))!!
        val plain = MatOfByte().also { Imgcodecs.imencode(".jpg", Mat(800, 600, CvType.CV_8U, Scalar(128.0)), it) }.toArray()
        assertFalse(store.replace(cover.id, plain))
        assertFalse(store.replace("0000000000000000", art(2)))
        assertEquals(listOf(cover), store.covers())
        assertTrue(art(1).contentEquals(store.photo(cover).readBytes()))
        dir.deleteRecursively()
    }

    @Test fun `저절로 이은 표지를 다시 자르면 어른 표지가 되고 미리 넣은 것은 직접 고친 것이 된다`() {
        val dir = Files.createTempDirectory("replace-cover").toFile(); val store = CoverStore(dir)
        val auto = store.addAuto("콩", art(1))!!
        assertTrue(store.replace(auto.id, art(2)))
        assertFalse(store.isAuto(store.covers().single().id))

        store.seed("사과", art(3))
        val seeded = store.coverOf("사과")!!
        assertTrue(store.replace(seeded.id, art(4)))
        store.add("사과", art(5))   // 직접 찍은 것을 더해도 고친 것은 남는다(미리 넣은 것만 치운다)
        assertEquals(2, store.covers().count { it.title == "사과" })
        dir.deleteRecursively()
    }
}
