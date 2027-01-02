package com.mystorybook.reader.core

import com.mystorybook.reader.core.VoiceAsk.Step
import kotlin.test.Test
import kotlin.test.assertEquals

class VoiceAskTest {
    private fun book(title: String) = Book(Titles.key(title), title, AudioFile("$title.m4a", "uri", 1, 1))

    private val beans = book("맛있는 콩 주세요")
    private val bear = book("곰 세 마리")
    private val duck = book("아기 오리")
    private val pig = book("아기 돼지 삼 형제")
    private val books = listOf(beans, bear, duck, pig)

    /** 진짜 책 찾기를 그대로 쓴다. */
    private fun asking(pictures: Boolean = true) =
        VoiceAsk({ heard, strict -> SpokenTitle.find(heard, books, strict = strict) }, { pictures })

    @Test fun sayingANameAsksAndYesPlays() {
        val ask = asking()
        assertEquals<Step>(Step.Ask(listOf(beans)), ask.heard("콩", 0))
        assertEquals(true, ask.active)
        assertEquals<Step>(Step.Play(beans, "콩"), ask.heard("응", 1000))
        assertEquals(false, ask.active)
    }

    @Test fun pictureTapOrNameAgainAlsoPlays() {
        val ask = asking()
        ask.heard("콩", 0)
        assertEquals<Step>(Step.Play(beans, "콩"), ask.picked(beans))
        ask.heard("콩", 2000)
        assertEquals<Step>(Step.Play(beans, "콩"), ask.heard("맛있는 콩 주세요", 3000))
        assertEquals<Step>(Step.Stay, ask.picked(beans))
    }

    @Test fun silenceAndChatterDoNotPlay() {
        val ask = asking()
        ask.heard("콩", 0)
        assertEquals<Step>(Step.Stop(), ask.heard(null, 7000))
        ask.heard("콩", 8000)
        assertEquals<Step>(Step.Stop(), ask.heard("밥 먹자", 9000))
        assertEquals(false, ask.active)
    }

    @Test fun unclearAnswerDoesNotPlay() {
        val ask = asking()
        ask.heard("콩", 0)
        assertEquals<Step>(Step.Stop(), ask.heard("으응", 1000))
    }

    @Test fun noStopsAndThatBookIsNotAskedForHalfAMinute() {
        val ask = asking()
        ask.heard("콩", 0)
        assertEquals<Step>(Step.Stop(rejected = "콩" to beans), ask.heard("아니", 1000))
        assertEquals<Step>(Step.Stay, ask.heard("콩", 20_000))
        assertEquals<Step>(Step.Ask(listOf(beans)), ask.heard("콩", 31_000))
    }

    @Test fun noThenAnotherNameAsksThatBook() {
        val ask = asking()
        ask.heard("콩", 0)
        assertEquals<Step>(Step.Ask(listOf(bear), rejected = "콩" to beans), ask.heard("아니 곰", 1000))
        assertEquals<Step>(Step.Play(bear, "곰"), ask.heard("네", 2000))
    }

    @Test fun listeningWithoutAMatchKeepsQuietButRemembersTheWord() {
        val ask = asking()
        assertEquals<Step>(Step.Stop(missed = "꿀꿀이"), ask.heard("꿀꿀이", 0))
        assertEquals<Step>(Step.Stay, ask.heard("응", 100))
        assertEquals<Step>(Step.Stay, ask.heard(null, 200))
        assertEquals<Step>(Step.Stay, ask.tapped(300))
        assertEquals(false, ask.active)
    }

    @Test fun severalBooksWithPicturesAreShownTogether() {
        val ask = asking()
        ask.mode = VoiceAsk.Mode.TAP
        ask.tapped(0)
        val step = ask.heard("아기", 100) as Step.Ask
        assertEquals(setOf(duck, pig), step.books.toSet())
        assertEquals<Step>(Step.Stay, ask.heard("응", 200))
        assertEquals<Step>(Step.Play(pig, "아기"), ask.picked(pig))
    }

    @Test fun severalBooksWithoutPicturesAreAskedOneByOne() {
        val ask = asking(pictures = false)
        ask.mode = VoiceAsk.Mode.TAP
        ask.tapped(0)
        val first = (ask.heard("아기", 100) as Step.Ask).books.single()
        val second = ask.heard("아니", 200) as Step.Ask
        assertEquals("아기" to first, second.rejected)
        assertEquals(setOf(duck, pig), setOf(first, second.books.single()))
        assertEquals<Step>(Step.Play(second.books.single(), "아기"), ask.heard("응", 300))
    }

    @Test fun tapToTalkAsksOnceMoreThenGivesUp() {
        val ask = asking()
        ask.mode = VoiceAsk.Mode.TAP
        assertEquals<Step>(Step.Stay, ask.heard("콩", 0))       // 누르기 전에는 듣지 않음
        assertEquals<Step>(Step.Listen(retry = false), ask.tapped(1))
        assertEquals<Step>(Step.Listen(retry = true), ask.heard("꿀꿀이", 2))
        assertEquals<Step>(Step.Stop(missed = "꿀꿀이"), ask.heard("꿀꿀이", 3))
        ask.tapped(4)
        assertEquals<Step>(Step.Stop(), ask.heard(null, 5))
    }

    @Test fun offHearsNothingAndChangingModeDropsTheQuestion() {
        val ask = asking()
        ask.heard("콩", 0)
        ask.mode = VoiceAsk.Mode.OFF
        assertEquals(false, ask.active)
        assertEquals<Step>(Step.Stay, ask.heard("콩", 1))
        assertEquals<Step>(Step.Stay, ask.tapped(2))
    }
}
