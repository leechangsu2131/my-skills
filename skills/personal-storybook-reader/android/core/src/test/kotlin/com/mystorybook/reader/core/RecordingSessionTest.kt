package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals

class RecordingSessionTest {
    @Test fun `녹음 상태와 단추가 순서대로 바뀌고 잘못된 입력은 무시된다`() {
        val s = RecordingSession()
        assertEquals(RecordingSession.State.EMPTY, s.state); assertEquals(emptySet(), s.buttons)
        s.start(); assertEquals(RecordingSession.State.EMPTY, s.state)
        s.setTitle("새 책"); assertEquals(setOf(RecordingSession.Button.START), s.buttons)
        s.pause(); assertEquals(RecordingSession.State.READY, s.state)
        s.start(); assertEquals(setOf(RecordingSession.Button.PAUSE, RecordingSession.Button.FINISH), s.buttons)
        s.resume(); assertEquals(RecordingSession.State.RECORDING, s.state)
        s.pause(); s.finish(0); assertEquals(RecordingSession.State.FINISHED, s.state)
        s.preview(); assertEquals(setOf(RecordingSession.Button.PREVIEW, RecordingSession.Button.RETAKE, RecordingSession.Button.SAVE), s.buttons)
        s.retake(); assertEquals(RecordingSession.State.READY, s.state)
        s.start(); s.finish(3); s.saved(); assertEquals(RecordingSession.State.READY, s.state)
    }
}
