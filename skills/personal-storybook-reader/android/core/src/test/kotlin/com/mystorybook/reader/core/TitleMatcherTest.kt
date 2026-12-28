package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class TitleMatcherTest {
    private val titles = listOf(
        "달님 안녕", "사과가 쿵", "손이 나왔네", "곰",
        "꼬꼬야 울지마! 왕따 마영포 1", "꼬꼬야 울지마! 왕따 마영포 2",
        "아기 오리", "아기 오리 삼형제",
    )

    private fun read(vararg lines: Pair<String, Int>) =
        TitleMatcher.match(lines.map { TitleMatcher.Line(it.first, it.second) }, titles)

    @Test fun exactTitleWithPublisherBelow() =
        assertEquals("달님 안녕", read("달님 안녕" to 100, "하야시 아키코" to 30, "한림출판사" to 25))

    @Test fun oneWrongLetterPartStillMatches() = assertEquals("손이 나왔네", read("손이 나왓네" to 90))

    @Test fun halfWrongTitleIsUnknown() = assertNull(read("달밤 인사" to 90))

    @Test fun titleOnTwoLines() = assertEquals("사과가 쿵", read("사과가" to 120, "쿵" to 110, "보림" to 20))

    @Test fun smallTextBetweenTwoTitleLines() =
        assertEquals("사과가 쿵", read("사과가" to 120, "글 그림" to 20, "쿵" to 110))

    @Test fun volumeNumberDecides() {
        assertEquals("꼬꼬야 울지마! 왕따 마영포 2", read("꼬꼬야 울지마!" to 80, "왕따 마영포 2" to 80))
        assertEquals("꼬꼬야 울지마! 왕따 마영포 1", read("꼬꼬야 울지마 왕따" to 80, "마영포" to 80, "1" to 60))
    }

    @Test fun unreadVolumeNumberIsUnknown() = assertNull(read("꼬꼬야 울지마!" to 80, "왕따 마영포" to 80))

    @Test fun otherVolumeNumberIsUnknown() = assertNull(read("꼬꼬야 울지마! 왕따 마영포 3" to 80))

    @Test fun shortTitleMustBeExact() {
        assertEquals("곰", read("곰" to 150))
        assertNull(read("굼" to 150))
    }

    @Test fun unrelatedCoverIsUnknown() = assertNull(read("우리 몸의 비밀" to 100, "교원" to 30))

    @Test fun backCoverListingSeveralBooksIsUnknown() =
        assertNull(read("달님 안녕" to 30, "손이 나왔네" to 30, "사과가 쿵" to 30))

    @Test fun titleInSmallPrintUnderAnotherTitleIsUnknown() =
        assertNull(read("우리 몸의 비밀" to 100, "달님 안녕" to 25))

    @Test fun longerTitleWinsWhenBothRead() =
        assertEquals("아기 오리 삼형제", read("아기 오리" to 100, "삼형제" to 90))

    @Test fun shorterTitleAlone() = assertEquals("아기 오리", read("아기 오리" to 100, "한림" to 20))

    @Test fun shorterTitleWithUnreadBigTextIsUnknown() =
        assertNull(read("아기 오리" to 100, "낮잠 시간" to 90))

    @Test fun nothingReadIsUnknown() {
        assertNull(TitleMatcher.match(emptyList(), titles))
        assertNull(read("!!" to 50))
    }

    private fun only(title: String, vararg lines: Pair<String, Int>) =
        TitleMatcher.match(lines.map { TitleMatcher.Line(it.first, it.second) }, listOf(title))

    @Test fun bigLineLeftAfterTitleIsUnknown() = assertNull(only("달님 안녕", "달님 안녕" to 100, "친구들" to 100))

    @Test fun shortTitleAsFirstLineOfAnotherBookIsUnknown() = assertNull(only("곰", "곰" to 100, "사냥을 떠나자" to 100))

    @Test fun bigLineBeforeTitleIsUnknown() = assertNull(only("사과가 쿵", "커다란" to 100, "사과가 쿵" to 100))

    @Test fun bigSeriesNumberAloneIsIgnored() = assertEquals("달님 안녕", only("달님 안녕", "62" to 100, "달님 안녕" to 100))
}
