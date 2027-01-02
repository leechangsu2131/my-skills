package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals

class SpokenTitleTest {
    private fun book(title: String) = Book(Titles.key(title), title, AudioFile("$title.m4a", "uri", 1, 1))

    private val books = listOf(
        "맛있는 콩 주세요", "사과가 쿵", "달님 안녕", "곰 세 마리", "아기 돼지 삼 형제",
        "꼬꼬야 울지마! 왕따 마영포 1", "꼬꼬야 울지마! 왕따 마영포 2", "아기 오리", "아기 오리 삼형제", "엄마 마중",
    ).map(::book)

    private fun find(heard: String, strict: Boolean = false, aliases: Map<String, String> = emptyMap(),
                     learned: Map<String, String> = emptyMap(), avoid: Set<String> = emptySet()) =
        SpokenTitle.find(heard, books, aliases, learned, avoid, strict).map { it.title }

    @Test fun oneWordWithOrWithoutCommand() {
        for (heard in listOf("콩", "콩!", "콩 틀어 줘", "콩 읽어주세요", "콩이 보고 싶어", "나 콩 볼래", "콩 주세요")) {
            assertEquals(listOf("맛있는 콩 주세요"), find(heard), heard)
            assertEquals(listOf("맛있는 콩 주세요"), find(heard, strict = true), heard)
        }
    }

    /** 제목에 '주세요'가 든 책도 통째로 말하면 그 책. */
    @Test fun titleThatContainsACommandWord() {
        assertEquals(listOf("맛있는 콩 주세요"), find("맛있는 콩 주세요"))
        assertEquals(listOf("맛있는 콩 주세요"), find("맛있는 콩 주세요 틀어 줘", strict = true))
    }

    @Test fun wholeTitleWithOneWrongLetter() = assertEquals(listOf("달님 안녕"), find("달님 안뇽"))

    @Test fun exactTitleBeatsLongerOne() = assertEquals(listOf("아기 오리"), find("아기 오리 틀어 줘"))

    @Test fun spacingDoesNotMatter() = assertEquals(listOf("아기 돼지 삼 형제"), find("아기돼지 삼형제"))

    @Test fun sharedWordAsksSeveralWhenTappedButNotWhenListening() {
        assertEquals(3, find("아기").size)
        assertEquals(emptyList(), find("아기", strict = true))
        assertEquals(listOf("아기 오리", "아기 오리 삼형제"), find("오리", strict = true))
    }

    @Test fun seriesWithoutNumberAsksBoth() {
        assertEquals(listOf("꼬꼬야 울지마! 왕따 마영포 1", "꼬꼬야 울지마! 왕따 마영포 2"), find("꼬꼬야 울지마"))
        assertEquals(listOf("꼬꼬야 울지마! 왕따 마영포 2"), find("마영포 2"))
        assertEquals(emptyList(), find("마영포 3"))
        // 제목에 숫자가 없으면 받아 적은 숫자는 걸림돌이 아니다.
        assertEquals(listOf("곰 세 마리"), find("곰 3 마리"))
    }

    @Test fun chatterAndNoiseAreUnknown() {
        for (heard in listOf("오늘 콩밥 먹을까", "공", "밥 먹자", "응", "", "…", "이거 봐 봐")) {
            assertEquals(emptyList(), find(heard), heard)
            assertEquals(emptyList(), find(heard, strict = true), heard)
        }
        // 누르지 않고 들을 때는 딴 낱말이 섞이면 묻지 않는다.
        assertEquals(emptyList(), find("콩 반찬", strict = true))
        assertEquals(listOf("맛있는 콩 주세요"), find("콩 반찬"))
    }

    @Test fun aliasAndLearnedWords() {
        val apple = Titles.key("사과가 쿵")
        assertEquals(listOf("사과가 쿵"), find("쿵쿵이", learned = mapOf("쿵쿵이" to apple), strict = true))
        assertEquals(listOf("사과가 쿵"), find("쿵쿵이 틀어 줘", aliases = mapOf("쿵쿵이" to apple), strict = true))
        // 배운 말이 제목과 똑같이 맞는 책을 밀어내지 않는다. 어른이 정한 별명은 가장 먼저다.
        assertEquals(listOf("달님 안녕"), find("달님 안녕", learned = mapOf("달님안녕" to apple)))
        assertEquals(listOf("사과가 쿵"), find("달님 안녕", aliases = mapOf("달님안녕" to apple)))
    }

    @Test fun rejectedBookIsSkippedUnlessSaidExactly() {
        val beans = setOf(Titles.key("맛있는 콩 주세요"))
        assertEquals(emptyList(), find("콩", avoid = beans))
        assertEquals(listOf("맛있는 콩 주세요"), find("맛있는 콩 주세요", avoid = beans))
    }

    @Test fun yesAndNo() {
        fun say(text: String) = SpokenTitle.answer(text)
        for (heard in listOf("응", "응!", "네", "좋아", "틀어 줘", "응 읽어 줘", "보여 주세요")) {
            assertEquals(SpokenTitle.Answer.YES, say(heard), heard)
        }
        for (heard in listOf("아니", "아니야", "싫어", "안 볼래", "아니 곰")) assertEquals(SpokenTitle.Answer.NO, say(heard), heard)
        for (heard in listOf("으응", "어", "콩", "좋아 콩", "")) assertEquals(SpokenTitle.Answer.OTHER, say(heard), heard)
        assertEquals("곰", SpokenTitle.afterNo("아니 곰"))
        assertEquals("", SpokenTitle.afterNo("아니야"))
    }
}
