package com.mystorybook.reader.core

import java.text.Normalizer
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class RecordingImportTest {
    private fun file(name: String, size: Long = 100, modified: Long = 10) = AudioFile(name, "uri:$name", size, modified)

    @Test fun `처음 가져오고 같은 파일은 건너뛰며 더 새 파일은 다시 가져온다`() {
        val first = RecordingImport.plan(listOf(file("사과.m4a")), emptyList())
        assertEquals(listOf("사과"), first.books.map { it.title })
        val same = RecordingImport.plan(listOf(file("사과.m4a")), listOf(file("사과.m4a")))
        assertTrue(same.books.isEmpty()); assertEquals(1, same.alreadyPresent)
        val newer = RecordingImport.plan(listOf(file("사과.m4a", modified = 2_000)), listOf(file("사과.m4a", modified = 1_000)))
        assertEquals(1, newer.books.size)
    }

    @Test fun `폰이 날짜를 초까지만 적어도 같은 파일로 안다`() {
        val again = RecordingImport.plan(listOf(file("사과.m4a", modified = 1_765_000_123_456)), listOf(file("사과.m4a", modified = 1_765_000_123_000)))
        assertTrue(again.books.isEmpty())
    }

    @Test fun `수정 시각이 없으면 크기 차이만으로 판단한다`() {
        val existing = listOf(file("사과.m4a", 100, 0))
        assertEquals(0, RecordingImport.plan(listOf(file("사과.m4a", 100, 0)), existing).books.size)
        assertEquals(1, RecordingImport.plan(listOf(file("사과.m4a", 101, 0)), existing).books.size)
        assertEquals(0, RecordingImport.plan(listOf(file("사과.m4a", 0, 0)), existing).books.size)
        assertEquals(0, RecordingImport.plan(listOf(file("사과.m4a", 100, 0)), listOf(file("사과.m4a", 0, 0))).books.size)
    }

    @Test fun `책 규칙과 제목 별칭 및 고른 파일 중 최신본을 쓴다`() {
        val split = Normalizer.normalize("그림책 사과.m4a", Normalizer.Form.NFD)
        val result = RecordingImport.plan(listOf(
            file("회의.m4a", 62L * 1024 * 1024), file("음성 260115_1407.m4a"), file("큰책.m4a", 30L * 1024 * 1024 + 1),
            file("그림책 사과.m4a", modified = 1), file(split, modified = 2),
        ), emptyList())
        assertEquals(1, result.books.size)
        assertEquals(2, result.books.single().audio.modified)
        assertEquals(3, result.notBooks)
        val alias = RecordingImport.plan(listOf(file("그림책 달님.m4a")), listOf(file("달님.m4a")))
        assertTrue(alias.books.isEmpty()); assertEquals(1, alias.alreadyPresent)
    }

    @Test fun `파일 이름은 위험 문자를 바꾸고 확장자를 남긴다`() {
        assertEquals(".._x.m4a", RecordingImport.safeFileName("../x.m4a"))
        assertEquals("왜_.m4a", RecordingImport.safeFileName("왜?.m4a"))
        val decomposed = Normalizer.normalize("그림책 사과.m4a", Normalizer.Form.NFD)
        assertEquals(decomposed, RecordingImport.safeFileName(decomposed))
        assertEquals("녹음.m4a", RecordingImport.safeFileName("..m4a"))
    }
}
