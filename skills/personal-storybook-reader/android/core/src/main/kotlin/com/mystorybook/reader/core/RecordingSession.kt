package com.mystorybook.reader.core

/** 화면은 이 상태와 단추 목록만 그린다. 잘못된 순서의 입력은 상태를 바꾸지 않는다. */
class RecordingSession {
    enum class State { EMPTY, READY, RECORDING, PAUSED, FINISHED, PREVIEW }
    enum class Button { START, PAUSE, RESUME, FINISH, PREVIEW, RETAKE, SAVE }
    var state: State = State.EMPTY
        private set
    var title: String = ""
        private set
    var seconds: Int = 0
        private set

    fun setTitle(value: String) { title = value; if (state == State.EMPTY && validTitle) state = State.READY; if (state == State.READY && !validTitle) state = State.EMPTY }
    val validTitle get() = BookCatalog.build(listOf(AudioFile("그림책 ${title.trim()}.m4a", "", 0, 0))).books.isNotEmpty()
    val buttons: Set<Button> get() = when (state) {
        State.EMPTY -> emptySet()
        State.READY -> setOf(Button.START)
        State.RECORDING -> setOf(Button.PAUSE, Button.FINISH)
        State.PAUSED -> setOf(Button.RESUME, Button.FINISH)
        State.FINISHED -> setOf(Button.PREVIEW, Button.RETAKE, Button.SAVE)
        State.PREVIEW -> setOf(Button.PREVIEW, Button.RETAKE, Button.SAVE)
    }

    fun start() { if (state == State.READY) { seconds = 0; state = State.RECORDING } }
    fun pause() { if (state == State.RECORDING) state = State.PAUSED }
    fun resume() { if (state == State.PAUSED) state = State.RECORDING }
    fun finish(elapsedSeconds: Int) { if (state == State.RECORDING || state == State.PAUSED) { seconds = elapsedSeconds.coerceAtLeast(0); state = State.FINISHED } }
    fun preview() { if (state == State.FINISHED) state = State.PREVIEW }
    fun retake() { if (state == State.FINISHED || state == State.PREVIEW) state = if (validTitle) State.READY else State.EMPTY; seconds = 0 }
    fun saved() { if ((state == State.FINISHED || state == State.PREVIEW) && seconds >= 1) { state = State.READY; seconds = 0 } }
}
