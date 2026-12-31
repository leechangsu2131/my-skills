package com.mystorybook.reader.core

import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.core.Point
import org.opencv.core.Scalar
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import java.io.File
import java.nio.file.Files
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class PendingCoversTest {
    companion object { init { nu.pattern.OpenCV.loadLocally() } }

    private val root = Files.createTempDirectory("pending-cover").toFile()
    private val dir = File(root, "pending")
    private val store = CoverStore(File(root, "covers"))

    @AfterTest fun clean() { root.deleteRecursively() }

    /** 도형으로 그린 가짜 표지. */
    private fun art(seed: Int): ByteArray {
        val m = Mat(800, 600, CvType.CV_8U, Scalar(100.0 + seed))
        repeat(90) { i -> Imgproc.circle(m, Point(((i * 71 + seed * 13) % 590).toDouble(), ((i * 97 + seed * 19) % 790).toDouble()), 7 + (i % 25), Scalar((i * 29 + seed * 7) % 255.0), -1) }
        return jpeg(m)
    }

    private fun blurry() = jpeg(Mat(800, 600, CvType.CV_8U, Scalar(128.0)))
    private fun jpeg(m: Mat): ByteArray = MatOfByte().also { Imgcodecs.imencode(".jpg", m, it) }.toArray()

    @Test fun `껐다 켜도 찍은 차례대로 남는다`() {
        val first = PendingCovers(dir)
        val ids = (1..6).map { first.add(art(it)).id }
        val again = PendingCovers(dir).list()
        assertEquals(ids, again.map { it.id })
        assertEquals(art(1).toList(), again[0].photo.readBytes().toList())
    }

    @Test fun `같은 사진을 두 번 담으면 한 장이고 처음 자리에 있다`() {
        val pending = PendingCovers(dir)
        val a = pending.add(art(1)); val b = pending.add(art(2))
        assertEquals(a.id, pending.add(art(1)).id)
        assertEquals(listOf(a.id, b.id), pending.list().map { it.id })
    }

    @Test fun `버린 것은 사라지고 다시 담으면 맨 뒤에 온다`() {
        val pending = PendingCovers(dir)
        val a = pending.add(art(1)); val b = pending.add(art(2))
        pending.drop(a.id)
        assertEquals(listOf(b.id), pending.list().map { it.id })
        assertFalse(a.photo.exists())
        pending.add(art(1))
        assertEquals(listOf(b.id, a.id), pending.list().map { it.id })
    }

    @Test fun `차례를 적기 전에 끊겨도 사진은 목록에 남는다`() {
        val pending = PendingCovers(dir)
        val a = pending.add(art(1)); val b = pending.add(art(2))
        File(dir, "order.txt").writeText("${a.id}\n")
        assertEquals(listOf(a.id, b.id), PendingCovers(dir).list().map { it.id })
    }

    @Test fun `등록되면 지우고 흐린 것은 남긴다`() {
        val pending = PendingCovers(dir)
        val good = pending.add(art(1)); val bad = pending.add(blurry())
        assertTrue(pending.register(good.id, "사과", store))
        assertFalse(pending.register(bad.id, "배", store))
        assertEquals(listOf(bad.id), pending.list().map { it.id })
        assertEquals(listOf("사과"), store.covers().map { it.title })
    }

    @Test fun `없는 id와 빈 제목과 바깥 경로는 아무것도 하지 않는다`() {
        val pending = PendingCovers(dir)
        val a = pending.add(art(1))
        val outside = File(root, "keep.jpg").apply { writeBytes(art(2)) }
        assertFalse(pending.register("0123456789abcdef", "사과", store))
        assertFalse(pending.register(a.id, "  ", store))
        assertFalse(pending.register("../keep", "사과", store))
        pending.drop("../keep")
        assertTrue(outside.exists()); assertEquals(1, pending.list().size); assertTrue(store.covers().isEmpty())
    }

    @Test fun `PC 가 적어 준 이름으로 등록한다`() {
        val pending = PendingCovers(dir)
        val named = pending.add(art(1)); val unnamed = pending.add(art(2)); val bad = pending.add(blurry())
        File(dir, "${named.id}.title").writeText("\uFEFF구름빵 이야기\r\n")
        File(dir, "${bad.id}.title").writeText("흐린 책\n")
        assertEquals(1, pending.applyTitles(store))
        assertEquals(listOf("구름빵 이야기"), store.covers().map { it.title })
        assertEquals(listOf(unnamed.id, bad.id), pending.list().map { it.id })
        assertTrue(File(dir, "${bad.id}.title").exists())
        assertFalse(File(dir, "${named.id}.title").exists())
        assertEquals(0, pending.applyTitles(store))
    }

    @Test fun `아이가 든 사진은 PC 가 이름을 붙여도 미리 넣은 표지가 남는다`() {
        store.seed("사과", art(1))
        val child = PendingCovers(dir).add(art(2), fromChild = true)
        File(dir, "${child.id}.title").writeText("사과\n")
        assertEquals(1, PendingCovers(dir).applyTitles(store))   // 껐다 켜도 아이 사진인 줄 안다
        assertEquals(listOf("사과", "사과"), store.covers().map { it.title })
        assertFalse(store.isAuto(child.id))   // 이름을 붙였으니 '확인 전'이 아니다
        assertFalse(File(dir, "${child.id}.child").exists())
    }

    @Test fun `어른이 찍은 사진은 지금처럼 미리 넣은 표지를 바꾼다`() {
        store.seed("사과", art(1))
        val pending = PendingCovers(dir)
        pending.drop(pending.add(art(2), fromChild = true).id)   // 버리면 표시도 사라진다
        val sheet = pending.add(art(2))
        assertTrue(pending.register(sheet.id, "사과", store))
        assertEquals(listOf(sheet.id), store.covers().map { it.id })
    }

    @Test fun `옮기다 끊긴 title 은 읽지 않는다`() {
        val pending = PendingCovers(dir)
        val a = pending.add(art(1)); val b = pending.add(art(2)); val c = pending.add(art(3))
        File(dir, "${a.id}.title.tmp").writeText("구름")
        File(dir, "${b.id}.title").writeText("")
        File(dir, "${c.id}.title").writeBytes("구름".toByteArray().copyOf(4))   // 둘째 글자 중간에서 잘림
        assertEquals(0, pending.applyTitles(store))
        assertEquals(3, pending.list().size); assertTrue(store.covers().isEmpty())
    }

    @Test fun `여러 스레드와 여러 인스턴스에서 불러도 잃지 않는다`() {
        val arts = (1..12).map { art(it) }
        val pool = Executors.newFixedThreadPool(6)
        val added = arts.map { jpeg -> pool.submit<String> { PendingCovers(dir).add(jpeg).id } }.map { it.get() }
        assertEquals(added.toSet(), PendingCovers(dir).list().map { it.id }.toSet())
        assertEquals(12, File(dir, "order.txt").readLines().size)
        added.forEach { File(dir, "$it.title").writeText("책 $it\n") }
        val counts = (1..3).map { pool.submit<Int> { PendingCovers(dir).applyTitles(store) } }.map { it.get() }
        pool.shutdown(); assertTrue(pool.awaitTermination(30, TimeUnit.SECONDS))
        assertEquals(12, counts.sum())
        assertEquals(12, store.covers().size)
        assertTrue(PendingCovers(dir).list().isEmpty())
    }
}
