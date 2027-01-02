package com.mystorybook.reader.core

import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals

class SpokenWordsTest {
    private val beans = Book(Titles.key("맛있는 콩 주세요"), "맛있는 콩 주세요", AudioFile("a.m4a", "uri", 1, 1))
    private val apple = Book(Titles.key("사과가 쿵"), "사과가 쿵", AudioFile("b.m4a", "uri", 1, 1))

    private fun file(): File = File.createTempFile("words", ".tsv").also { it.delete(); it.deleteOnExit() }

    @Test fun learnsOnlyAfterTwoConfirmations() {
        val words = SpokenWords(file())
        words.confirm("꽁", beans)
        assertEquals(emptyMap(), words.learned())
        words.confirm("꽁!", beans)
        assertEquals(mapOf("꽁" to beans.key), words.learned())
    }

    @Test fun moreNoThanYesForgetsAndAvoids() {
        val words = SpokenWords(file())
        words.confirm("꽁", beans)
        words.confirm("꽁", beans)
        repeat(2) { words.reject("꽁", beans) }
        assertEquals(emptyMap(), words.learned())
        assertEquals(emptySet(), words.avoid("꽁"))
        words.reject("꽁", beans)
        assertEquals(setOf(beans.key), words.avoid("꽁"))
        assertEquals(emptySet(), words.avoid("콩"))
    }

    @Test fun missedWordsAreKeptOnceAndLimited() {
        val words = SpokenWords(file())
        for (i in 1..25) words.addMissed("말$i", i.toLong())
        words.addMissed("말10", 100)
        assertEquals(20, words.missed().size)
        assertEquals("말10" to 100L, words.missed().first())
        assertEquals(1, words.missed().count { it.first == "말10" })
        words.addMissed(" \t ", 200)
        words.addMissed("…", 201)
        assertEquals("말10", words.missed().first().first)
    }

    @Test fun linkingMovesAMissedWordToTheBookAndSurvivesReopen() {
        val file = file()
        SpokenWords(file).apply { addMissed("쿵쿵이", 1); link("쿵쿵이", apple) }
        val again = SpokenWords(file)
        assertEquals(mapOf("쿵쿵이" to apple.key), again.aliases())
        assertEquals(emptyList(), again.missed())
        again.link("쿵쿵이", beans)
        assertEquals(mapOf("쿵쿵이" to beans.key), again.aliases())
        again.remove("쿵쿵이")
        assertEquals(emptyList(), again.entries())
    }

    @Test fun brokenLinesAreIgnoredAndTextCannotBreakTheFile() {
        val file = file()
        file.writeText("이상한 줄\nyes\t꽁\t${beans.key}\t\t두번\t0\n")
        val words = SpokenWords(file)
        assertEquals(emptyList(), words.entries())
        words.confirm("꽁\n틀어\t줘", beans)
        assertEquals("꽁 틀어 줘", words.entries().single().heard)
    }

    @Test fun confirmedMissedWordLeavesTheMissedList() {
        val words = SpokenWords(file())
        words.addMissed("꽁", 5)
        words.confirm("꽁", beans)
        assertEquals(emptyList(), words.missed())
    }
}
