package com.mystorybook.reader.core

import java.io.File
import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class PageMarksTest {
    private val dir: File = Files.createTempDirectory("marks").toFile()
    private val store = MarkStore(dir)

    private fun rings(cue: PageCue, from: Long, to: Long) = (from..to step 100).filter(cue::reached)

    @Test fun `표시마다 한 번만 울린다`() {
        val cue = PageCue(listOf(1_000L, 5_000L)).apply { start(0) }
        assertEquals(listOf(1_000L, 5_000L), rings(cue, 0, 8_000))
        assertFalse(cue.reached(8_000))
    }

    @Test fun `재생 시각이 살짝 뒤로 가도 두 번 울리지 않는다`() {
        val cue = PageCue(listOf(1_000L)).apply { start(0) }
        assertTrue(cue.reached(1_050))
        assertFalse(cue.reached(980))
        assertFalse(cue.reached(1_080))
    }

    @Test fun `멈췄다 이어 들으면 지난 표시는 조용하고 다음 표시는 울린다`() {
        val cue = PageCue(listOf(1_000L, 5_000L)).apply { start(0) }
        assertEquals(listOf(1_000L), rings(cue, 0, 3_000))
        assertEquals(listOf(5_000L), rings(cue, 3_000, 6_000))
    }

    @Test fun `3초 앞부터와 처음부터 다시 들으면 그 뒤 표시가 다시 울린다`() {
        val cue = PageCue(listOf(1_000L, 5_000L)).apply { start(0) }
        rings(cue, 0, 6_000)
        cue.start(3_000)
        assertEquals(listOf(5_000L), rings(cue, 3_000, 6_000))
        cue.start(0)
        assertEquals(listOf(1_000L, 5_000L), rings(cue, 0, 6_000))
    }

    @Test fun `시작한 곳과 같은 표시와 0초 표시도 울린다`() {
        val cue = PageCue(listOf(0L, 2_000L)).apply { start(0) }
        assertTrue(cue.reached(0))
        cue.start(2_000)
        assertTrue(cue.reached(2_000))
    }

    @Test fun `읽으며 누른 곳 3초 안의 표시는 옮긴다`() {
        val fix = PageMarks(60_000, false, listOf(10_000, 30_000)).turned(12_300)
        assertEquals(Fix.Kind.MOVED, fix.kind)
        assertEquals(PageMarks(60_000, true, listOf(12_000, 30_000)), fix.marks)
    }

    @Test fun `가까운 표시가 없으면 넣고 둘이 가까우면 더 가까운 것만 옮긴다`() {
        val added = PageMarks(60_000, true, listOf(10_000)).turned(20_300)
        assertEquals(Fix.Kind.ADDED, added.kind)
        assertEquals(listOf(10_000L, 20_000L), added.marks.times)
        assertEquals(listOf(10_000L, 13_000L), PageMarks(60_000, true, listOf(10_000, 14_000)).turned(13_300).marks.times)
    }

    @Test fun `방금 소리를 지운다`() {
        val marks = PageMarks(60_000, false, listOf(10_000, 30_000))
        assertEquals(PageMarks(60_000, true, listOf(30_000)), marks.without(10_000)?.marks)
        assertNull(marks.without(11_000))
    }

    @Test fun `울린 표시를 기억하고 다시 시작하면 잊는다`() {
        val cue = PageCue(listOf(1_000L, 5_000L)).apply { start(0) }
        assertNull(cue.lastHit)
        rings(cue, 0, 6_000)
        assertEquals(5_000L, cue.lastHit)
        cue.start(0)
        assertNull(cue.lastHit)
    }

    @Test fun `고치기 전 것으로 되돌린다`() {
        store.save("가.m4a", PageMarks(10_000, false, listOf(1_000)))
        store.backup("가.m4a", 10_000)
        store.save("가.m4a", PageMarks(10_000, true, listOf(2_000)))
        assertTrue(store.hasBackup("가.m4a", 10_000))
        assertTrue(store.restore("가.m4a", 10_000))
        assertEquals(PageMarks(10_000, false, listOf(1_000)), store.load("가.m4a", 10_000))
        assertFalse(store.restore("가.m4a", 10_000))
    }

    @Test fun `표시가 없던 책은 되돌리면 다시 없어진다`() {
        store.backup("나.m4a", 10_000)
        store.save("나.m4a", PageMarks(10_000, true, listOf(2_000)))
        assertFalse(store.hasBackup("나.m4a", 20_000))
        assertTrue(store.restore("나.m4a", 10_000))
        assertNull(store.load("나.m4a", 10_000))
    }

    @Test fun `파일 모양대로 쓰고 읽는다`() {
        assertTrue(store.save("그림책 가.m4a", PageMarks(10_000, false, listOf(1_000, 2_000))))
        assertEquals("v1\t10000\t추정\n1000\n2000\n", File(dir, "그림책 가.tsv").readText())
        assertEquals(PageMarks(10_000, false, listOf(1_000, 2_000)), store.load("그림책 가.m4a", 10_000))
        assertFalse(File(dir, "그림책 가.tsv.tmp").exists())
    }

    @Test fun `PC 가 BOM 과 CRLF 로 써도 읽는다`() {
        File(dir, "가.tsv").writeText("\uFEFFv1\t10000\t추정\r\n3000\r\n\r\n1000\r\n99999\r\n")
        assertEquals(listOf(1_000L, 3_000L), store.load("가.m4a", 10_000)?.times)
    }

    @Test fun `녹음 길이가 1초 넘게 다르면 쓰지 않는다`() {
        store.save("가.m4a", PageMarks(10_000, true, listOf(1_000)))
        assertTrue(store.load("가.m4a", 11_000) != null)
        assertNull(store.load("가.m4a", 11_001))
        assertNull(store.load("가.m4a", 8_999))
    }

    @Test fun `직접 표시는 추정으로 덮지 않지만 다른 녹음의 것이면 덮는다`() {
        store.save("가.m4a", PageMarks(10_000, true, listOf(1_000)))
        assertFalse(store.save("가.m4a", PageMarks(10_000, false, listOf(2_000))))
        assertEquals(listOf(1_000L), store.load("가.m4a", 10_000)?.times)
        assertTrue(store.save("가.m4a", PageMarks(20_000, false, listOf(2_000))))
        assertEquals(false, store.load("가.m4a", 20_000)?.byHand)
    }

    @Test fun `깨진 파일은 없는 것으로 본다`() {
        File(dir, "가.tsv").writeText("v2\t10000\t직접\n1\n")
        assertNull(store.load("가.m4a", 10_000))
        assertNull(store.load("없음.m4a", 10_000))
        store.delete("가.m4a")
        assertFalse(File(dir, "가.tsv").exists())
    }

    @Test fun `누른 시각은 0_3초 당기고 0 아래로 가지 않는다`() {
        assertEquals(PageMarks(10_000, true, listOf(0, 4_700)), PageMarks.fromTaps(listOf(5_000, 100, 200), 10_000))
    }

    @Test fun `넘김 소리는 0_5초 안이고 작다`() {
        val samples = Chime.samples()
        assertTrue(samples.size < Chime.SAMPLE_RATE / 2)
        assertTrue(samples.maxOf { it.toInt() } in 1_000..Short.MAX_VALUE / 5)
    }
}
