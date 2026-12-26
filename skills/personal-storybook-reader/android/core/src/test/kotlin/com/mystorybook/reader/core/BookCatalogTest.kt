package com.mystorybook.reader.core

import java.text.Normalizer
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

class BookCatalogTest {
    private fun file(name: String, size: Long = 10, modified: Long = 0) = AudioFile(name, "uri:$name", size, modified)

    @Test fun `PC 쪽과 같은 규칙으로 책만 고른다`() {
        val catalog = BookCatalog.build(listOf(
            file("골고루 냠냠.m4a"), file("음성 260115_140717.m4a"), file("통화녹음 테스트.m4a"), file("1221.m4a"),
            file("회의.m4a", 31L * 1024 * 1024), file("그림책 1221.m4a"), file("메모.txt"),
        ))
        assertEquals(setOf("골고루 냠냠", "1221"), catalog.books.map { it.title }.toSet())
        assertEquals(4, catalog.excluded.size)
    }

    @Test fun `띄어쓰기만 다른 녹음은 한 권이고 최근 것을 튼다`() {
        val catalog = BookCatalog.build(listOf(
            file("달각달각 옆으로 걷는 게.m4a", modified = 5), file("그림책 달각달각 옆으로 걷는게.m4a", modified = 9),
        ))
        assertEquals(1, catalog.books.size)
        assertEquals(9, assertNotNull(catalog.find("달각달각, 옆으로 걷는 게!")).audio.modified)
    }

    @Test fun `자모로 풀린 한글 이름도 같은 책이다`() {
        val split = Normalizer.normalize("그림책 사과가 쿵.m4a", Normalizer.Form.NFD)
        assertEquals("사과가 쿵", BookCatalog.build(listOf(file(split))).books.single().title)
    }

    @Test fun `그림책 뒤에 빈칸이 있어야 앞말로 본다`() {
        assertEquals("그림책방", Titles.display("그림책방"))
        assertNull(BookCatalog.build(emptyList()).find("없는 책"))
    }
}
