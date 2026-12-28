package com.mystorybook.reader.core

import java.io.File
import java.text.Normalizer
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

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

    private fun shelfOf(covers: List<String>, notBooks: List<String>) =
        BookCatalog.build(listOf(file("가나다.m4a"), file("달 밤.m4a"), file("자장가.m4a"))).shelf(covers, notBooks)

    @Test fun `책이 아님 표시는 찍을 책과 전체 수에서 빠진다`() {
        val shelf = shelfOf(covers = listOf("가나다"), notBooks = listOf("자장가"))
        assertEquals(listOf("달 밤"), shelf.todo.map { it.title })
        assertEquals(listOf("가나다"), shelf.done.map { it.title })
        assertEquals(listOf("자장가"), shelf.notBooks.map { it.title })
        assertEquals(2, shelf.total)
    }

    @Test fun `표지가 있는 책은 책이 아님 표시가 있어도 숨기지 않는다`() {
        val shelf = shelfOf(covers = listOf("자장가"), notBooks = listOf("자장가"))
        assertEquals(listOf("자장가"), shelf.done.map { it.title })
        assertTrue(shelf.notBooks.isEmpty())
        assertEquals(3, shelf.total)
    }

    @Test fun `검색은 띄어쓰기를 보지 않고 빈칸이면 모두 나온다`() {
        val todo = shelfOf(emptyList(), emptyList()).todo
        assertEquals(listOf("달 밤"), todo.matching("달밤").map { it.title })
        assertEquals(3, todo.matching("").size)
        assertTrue(todo.matching("없는 책").isEmpty())
    }

    @Test fun `뺀 이름은 저장되고 되돌릴 수 있다`() {
        val dir = File.createTempFile("notbooks", "").apply { delete(); mkdirs() }
        try {
            val file = File(dir, "not_books.txt")
            assertTrue(NotBooks(file).titles().isEmpty())
            NotBooks(file).add("자장가")
            NotBooks(file).add("자 장 가")
            NotBooks(file).add("회의\n녹음")
            assertEquals(listOf("자 장 가", "회의 녹음"), NotBooks(file).titles())
            NotBooks(file).remove("자장가!")
            assertEquals(listOf("회의 녹음"), NotBooks(file).titles())
        } finally {
            dir.deleteRecursively()
        }
    }
}
