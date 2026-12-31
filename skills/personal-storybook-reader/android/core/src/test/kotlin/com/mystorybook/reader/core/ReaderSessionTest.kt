package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ReaderSessionTest {
    private val session = ReaderSession()
    private fun start(title: String = "가") { session.onSeen(title, 0); assertEquals(Action.Play(title), session.onSeen(title, 100)) }

    @Test fun `한 번 본 것으로는 틀지 않는다`() {
        assertNull(session.onSeen("가", 0))
        assertNull(session.onSeen("나", 100))
        assertNull(session.onSeen(null, 200))
        assertNull(session.onSeen("나", 300))
        assertEquals(Action.Play("나"), session.onSeen("나", 400))
    }

    @Test fun `책장을 넘겨 모름이 나와도 계속 읽는다`() {
        start()
        for (t in 1..50) assertNull(session.onSeen(null, t * 1500L))
        assertNull(session.onSeen("가", 90_000))
        assertEquals(ReaderSession.State.PLAYING, session.state)
    }

    @Test fun `읽는 중에 다른 책을 세 번 보이면 바꾼다`() {
        start()
        assertNull(session.onSeen("나", 2000)); assertNull(session.onSeen("나", 3500))
        assertEquals(Action.Play("나"), session.onSeen("나", 5000))
    }

    @Test fun `다 읽은 책을 내려놓은 채면 되풀이하지 않는다`() {
        start(); session.onFinished()
        for (t in 1..20) assertNull(session.onSeen("가", t * 200L))
    }

    @Test fun `치웠다가 다시 보이면 또 읽는다`() {
        start(); session.onFinished()
        assertNull(session.onSeen(null, 1000)); assertNull(session.onSeen(null, 4500))
        assertNull(session.onSeen("가", 4700))
        assertEquals(Action.Play("가"), session.onSeen("가", 4900))
    }

    @Test fun `누르면 멈추고 다시 누르면 이어 읽는다`() {
        assertNull(session.onTap())
        start()
        assertEquals(Action.Pause, session.onTap())
        assertNull(session.onSeen("가", 500)); assertNull(session.onSeen("가", 700))
        assertEquals(Action.Resume, session.onTap())
        session.onFinished()
        assertEquals(Action.Play("가"), session.onTap())
    }

    @Test fun `멈춘 뒤 치웠다가 같은 책을 보이면 이어 읽는다`() {
        start(); session.onTap()
        session.onSeen(null, 1000); session.onSeen(null, 5000)
        session.onSeen("가", 5200)
        assertEquals(Action.Resume, session.onSeen("가", 5400))
    }

    @Test fun `다른 책이라고 고치면 옛 이름으로 보여도 되돌아가지 않는다`() {
        start()
        assertEquals(Action.Play("나"), session.correct("나"))
        for (t in 1..40) assertNull(session.onSeen("가", t * 1500L))
        assertEquals("나", session.title)
    }

    @Test fun `잘못 본 책이 한동안 안 보였으면 다시 알아본다`() {
        start()
        session.correct("나")
        assertNull(session.onSeen("가", 1000))
        for (t in listOf(5000L, 9000L, 12_000L)) assertNull(session.onSeen(null, t))
        assertNull(session.onSeen("가", 13_000)); assertNull(session.onSeen("가", 14_500))
        assertEquals(Action.Play("가"), session.onSeen("가", 16_000))
    }
}
