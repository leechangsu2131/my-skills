package com.mystorybook.reader.core

import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Scalar
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import java.io.File
import java.nio.file.Files
import kotlin.random.Random
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class CaptureInboxTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }

    private val root = Files.createTempDirectory("capture-inbox").toFile()
    private val dir = File(root, "inbox")
    private val covers = CoverStore(File(root, "covers"))
    private val inbox = CaptureInbox(dir)

    @AfterTest fun clean() { root.deleteRecursively() }

    // --- 가짜 사진 (진짜 표지는 저작물이라 두지 않는다) ---
    private fun cover(seed: Int): Mat {
        val r = Random(seed); val m = Mat(800, 600, CvType.CV_8U, Scalar(r.nextDouble(90.0, 160.0)))
        repeat(70) {
            val p = Point(r.nextDouble(600.0), r.nextDouble(800.0)); val c = Scalar(r.nextDouble(255.0))
            if (r.nextBoolean()) Imgproc.circle(m, p, r.nextInt(8, 60), c, -1)
            else Imgproc.rectangle(m, p, Point(p.x + r.nextInt(15, 110), p.y + r.nextInt(15, 110)), c, -1)
        }
        return m
    }

    private fun jpeg(m: Mat): ByteArray = MatOfByte().also { Imgcodecs.imencode(".jpg", m, it) }.toArray()

    private fun art(seed: Int) = jpeg(cover(seed))

    /** 같은 책을 조금 비스듬히 들고 다시 찍은 것. */
    private fun again(seed: Int): ByteArray {
        val from = MatOfPoint2f(Point(0.0, 0.0), Point(600.0, 0.0), Point(600.0, 800.0), Point(0.0, 800.0))
        val to = MatOfPoint2f(Point(40.0, 20.0), Point(575.0, 45.0), Point(555.0, 780.0), Point(20.0, 760.0))
        val out = Mat(800, 600, CvType.CV_8U, Scalar(120.0))
        Imgproc.warpPerspective(cover(seed), out, Imgproc.getPerspectiveTransform(from, to), out.size(), Imgproc.INTER_LINEAR, Core.BORDER_CONSTANT, Scalar(120.0))
        return jpeg(out)
    }

    private fun plain() = jpeg(Mat(800, 600, CvType.CV_8U, Scalar(128.0)))
    // --- 가짜 사진 끝 ---

    private fun ids() = inbox.list().map { it.id }

    @Test fun `껐다 켜도 남고 새것부터`() {
        val first = inbox.add(art(1), 100, "구름\t빵\n이야기")
        val second = inbox.add(art(2), 200, "")
        assertTrue(inbox.linkAuto(first.id, "구름빵", covers))
        val kept = CaptureInbox(dir).list()
        assertEquals(listOf(second.id, first.id), kept.map { it.id })
        assertEquals(listOf(CaptureInbox.Status.UNKNOWN, CaptureInbox.Status.AUTO), kept.map { it.status })
        assertEquals("구름빵", kept[1].title); assertEquals("구름 빵 이야기", kept[1].readText); assertNull(kept[0].title)
        assertEquals(art(1).toList(), kept[1].photo.readBytes().toList())
    }

    @Test fun `같은 책은 한 장이고 처음 사진이 남는다`() {
        val a = inbox.add(art(1), 1, "")
        assertEquals(a.id, inbox.add(art(1), 2, "").id)
        val c = inbox.add(again(1), 3, "사과")
        assertEquals(a.id, c.id); assertEquals("사과", c.readText); assertEquals(a.photo, c.photo)
        assertEquals("사과", inbox.list().single().readText)
        inbox.add(again(2), 4, "")
        assertEquals(2, inbox.list().size)
    }

    @Test fun `자동 표지는 미리 넣은 표지를 안 지우고 앞서지 않으며 버리면 같이 지워진다`() {
        assertEquals(CoverStore.SeedResult.ADDED, covers.seed("사과", art(1)))
        val seed = covers.covers().single()
        val item = inbox.add(art(3), 1, "사과")
        assertTrue(inbox.linkAuto(item.id, "사과", covers))
        assertEquals(2, covers.covers().size)
        assertEquals(seed.id, covers.coverOf("사과")!!.id)
        assertTrue(covers.isAuto(item.id))
        assertEquals(CaptureInbox.Status.AUTO, inbox.list().single().status)
        inbox.drop(item.id, covers)
        assertEquals(listOf(seed), covers.covers())
        assertFalse(covers.isAuto(item.id)); assertTrue(inbox.list().isEmpty()); assertFalse(item.photo.exists())
    }

    @Test fun `맞아요 하면 표지만 남는다`() {
        val item = inbox.add(art(3), 1, "")
        assertTrue(inbox.linkAuto(item.id, "사과", covers))
        assertTrue(inbox.confirm(item.id, "사과", covers))
        assertFalse(covers.isAuto(item.id)); assertTrue(inbox.list().isEmpty())
        inbox.drop(item.id, covers)
        assertEquals(listOf("사과"), covers.covers().map { it.title })
    }

    @Test fun `다른 책으로 고치면 옮겨지고 미리 넣은 표지는 남는다`() {
        covers.seed("배", art(2))
        val item = inbox.add(art(3), 1, "")
        assertTrue(inbox.linkAuto(item.id, "사과", covers))
        assertTrue(inbox.confirm(item.id, "배", covers))
        assertEquals(listOf("배", "배"), covers.covers().map { it.title })
        assertFalse(covers.isAuto(item.id)); assertNull(covers.coverOf("사과"))
    }

    @Test fun `못 이은 것도 어른이 이을 수 있다`() {
        val item = inbox.add(art(3), 1, "")
        assertTrue(inbox.confirm(item.id, "사과", covers))
        assertEquals(item.id, covers.coverOf("사과")!!.id); assertFalse(covers.isAuto(item.id))
        assertTrue(inbox.list().isEmpty())
    }

    @Test fun `흐린 사진은 이을 수 없고 그대로 남는다`() {
        val item = inbox.add(plain(), 1, "")
        assertFalse(inbox.linkAuto(item.id, "사과", covers))
        assertFalse(inbox.confirm(item.id, "사과", covers))
        assertEquals(listOf(item.id), ids()); assertTrue(covers.covers().isEmpty())
    }

    @Test fun `이미 아는 다른 책으로 보이는 사진은 저절로 잇지 않는다`() {
        assertNotNull(covers.add("배", art(2)))
        val item = inbox.add(again(2), 1, "")
        assertFalse(inbox.linkAuto(item.id, "사과", covers))
        assertEquals(CaptureInbox.Status.UNKNOWN, inbox.list().single().status)
        assertTrue(inbox.linkAuto(item.id, "배", covers))
    }

    @Test fun `어른이 같은 사진을 등록하면 버려도 안 지워진다`() {
        val item = inbox.add(art(3), 1, "")
        assertTrue(inbox.linkAuto(item.id, "사과", covers))
        assertNotNull(covers.add("사과", art(3)))
        inbox.drop(item.id, covers)
        assertEquals(listOf("사과"), covers.covers().map { it.title })
    }

    @Test fun `자동 표지가 있어도 미리 넣기는 되고 자동 표지를 안 지운다`() {
        val item = inbox.add(art(3), 1, "")
        assertTrue(inbox.linkAuto(item.id, "사과", covers))
        assertEquals(CoverStore.SeedResult.ADDED, covers.seed("사과", art(1)))
        assertEquals(2, covers.covers().size)
        assertTrue(covers.isAuto(item.id))
    }

    @Test fun `넘치면 못 이은 것 가운데 오래된 것부터 지운다`() {
        val small = CaptureInbox(dir, maxOpen = 3)
        val a = small.add(art(1), 1, ""); val b = small.add(art(2), 2, ""); val c = small.add(art(3), 3, "")
        assertTrue(small.linkAuto(a.id, "사과", covers))
        val d = small.add(art(4), 4, "")
        assertEquals(listOf(d.id, c.id, a.id), ids()); assertFalse(b.photo.exists())
        val e = small.add(art(5), 5, "")
        assertEquals(listOf(e.id, d.id, a.id), ids()); assertFalse(c.photo.exists())
        assertEquals(listOf("사과"), covers.covers().map { it.title })
    }

    @Test fun `옛 covers_tsv 는 그대로 읽히고 모두 어른 표지다`() {
        val old = File(root, "old").apply { mkdirs() }
        File(old, "abc.jpg").writeBytes(art(1))
        File(old, "covers.tsv").writeText("abc\t사과\n")
        val store = CoverStore(old)
        assertEquals(listOf(CoverStore.Cover("abc", "사과")), store.covers())
        assertFalse(store.isAuto("abc")); assertFalse(File(old, "auto.txt").exists())
    }
}
