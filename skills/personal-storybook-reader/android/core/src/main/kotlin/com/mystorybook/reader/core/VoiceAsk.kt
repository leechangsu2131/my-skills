package com.mystorybook.reader.core

/**
 * 말로 책 고르기의 차례. 설계: references/voice.md 4절.
 *
 * 소리·화면·시계를 모른다. 화면이 알아들은 글을 [heard] 에 넣고, 돌려받은 [Step] 대로 묻거나 튼다.
 * 기다리는 시간이 끝나면 화면이 [heard] 에 null 을 넣는다.
 */
class VoiceAsk(
    private val find: (heard: String, strict: Boolean) -> List<Book>,
    /** 보여 줄 표지가 있나. 후보가 여럿인데 표지 없는 책이 섞이면 그림으로 못 고르니 한 권씩 묻는다. */
    private val hasPicture: (Book) -> Boolean = { true },
) {
    /** ALWAYS 누르지 않고 듣기, TAP 눌러서 말하기, OFF 끄기. */
    enum class Mode { ALWAYS, TAP, OFF }

    sealed interface Step {
        /** 아무 일 없음(하던 대로). */
        data object Stay : Step

        /** 눌러서 말하기: 띠링 하고 듣기 시작. [retry] 면 "다시 말해 줄래?". */
        data class Listen(val retry: Boolean) : Step

        /** [books] 가 1권이면 "틀어 줄까요?", 여럿이면 "어느 책?". [rejected] 는 앞 물음에 '아니'라고 한 말과 책. */
        data class Ask(val books: List<Book>, val rejected: Pair<String, Book>? = null) : Step

        /** [heard] 는 이 책을 부른 말(배우기에 씀). */
        data class Play(val book: Book, val heard: String) : Step

        /** 묻기를 그만둠. [missed] 는 어느 책인지 모른 말, [rejected] 는 '아니'라고 한 말과 책. */
        data class Stop(val missed: String? = null, val rejected: Pair<String, Book>? = null) : Step
    }

    var mode = Mode.ALWAYS
        set(value) {
            field = value
            cancel()
        }

    private var listening = false                  // 눌러서 말하기에서 누른 뒤 말을 기다림
    private var retried = false
    private var shown: List<Book> = emptyList()    // 지금 묻는 책
    private var queue: List<Book> = emptyList()    // 한 권씩 물을 때 남은 책
    private var request = ""                       // 책을 부른 말
    private val refused = HashMap<String, Long>()  // 책 key → 바로 듣기에서 이때까지 다시 안 물음

    /** 듣는 차례이거나 묻는 중이다. */
    val active: Boolean get() = listening || shown.isNotEmpty()

    /** 대기 화면을 눌렀다. 눌러서 말하기에서만 듣기를 시작한다. */
    fun tapped(nowMs: Long): Step {
        if (mode != Mode.TAP || active) return Step.Stay
        listening = true
        retried = false
        return Step.Listen(retry = false)
    }

    /** 알아들은 글. null 이면 기다리는 시간 동안 조용했다. */
    fun heard(text: String?, nowMs: Long): Step = when {
        mode == Mode.OFF -> Step.Stay
        shown.isNotEmpty() -> answered(text, nowMs)
        listening -> requested(text)
        mode == Mode.ALWAYS && text != null -> overheard(text, nowMs)
        else -> Step.Stay
    }

    /** 보여 준 그림을 눌렀다. */
    fun picked(book: Book): Step = if (shown.any { it.key == book.key }) play(book) else Step.Stay

    /** 표지를 알아봐 읽기 시작했거나, 어른 화면·설정 창이 열렸다. */
    fun cancel() {
        listening = false
        retried = false
        shown = emptyList()
        queue = emptyList()
        request = ""
    }

    private fun overheard(text: String, nowMs: Long): Step {
        val found = find(text, true)
        val open = found.filter { nowMs >= (refused[it.key] ?: 0L) }
        if (open.isNotEmpty()) return ask(text, open)
        // 방금 '아니'라고 한 책이거나 혼잣말 '응'이면 못 알아들은 말이 아니다.
        return if (found.isEmpty() && SpokenTitle.answer(text) == SpokenTitle.Answer.OTHER) Step.Stop(missed = text) else Step.Stay
    }

    private fun requested(text: String?): Step {
        if (text == null) return stop()
        val found = find(text, false)
        if (found.isNotEmpty()) return ask(text, found)
        if (retried) return stop(missed = text)
        retried = true
        return Step.Listen(retry = true)
    }

    private fun answered(text: String?, nowMs: Long): Step {
        if (text == null) return stop()
        return when (SpokenTitle.answer(text)) {
            // 여러 권을 보여 줬을 때 '응'만으로는 어느 책인지 모른다.
            SpokenTitle.Answer.YES -> shown.singleOrNull()?.let(::play) ?: Step.Stay
            SpokenTitle.Answer.NO -> refuse(text, nowMs)
            SpokenTitle.Answer.OTHER -> {
                val again = find(text, false)
                val among = again.filter { book -> shown.any { it.key == book.key } }
                when {
                    among.size == 1 -> play(among.single())      // 제목을 다시 말함
                    among.size > 1 -> ask(text, among)
                    again.isNotEmpty() -> ask(text, again)       // 다른 책을 말함
                    else -> stop()                               // 딴 말
                }
            }
        }
    }

    private fun refuse(text: String, nowMs: Long): Step {
        shown.forEach { refused[it.key] = nowMs + REFUSE_MS }
        val rejected = shown.singleOrNull()?.let { request to it }
        val other = SpokenTitle.afterNo(text)                    // "아니 곰"
        if (other.isNotEmpty()) {
            val found = find(other, false).filter { book -> shown.none { it.key == book.key } }
            if (found.isNotEmpty()) return ask(other, found, rejected)
        }
        val next = queue.firstOrNull() ?: return stop(rejected = rejected)
        shown = listOf(next)
        queue = queue.drop(1)
        return Step.Ask(shown, rejected)
    }

    private fun ask(text: String, books: List<Book>, rejected: Pair<String, Book>? = null): Step {
        listening = false
        request = text
        val oneByOne = books.size > 1 && !books.all(hasPicture)
        shown = if (oneByOne) books.take(1) else books
        queue = if (oneByOne) books.drop(1) else emptyList()
        return Step.Ask(shown, rejected)
    }

    private fun play(book: Book): Step {
        val said = request
        cancel()
        return Step.Play(book, said)
    }

    private fun stop(missed: String? = null, rejected: Pair<String, Book>? = null): Step {
        cancel()
        return Step.Stop(missed, rejected)
    }

    private companion object {
        const val REFUSE_MS = 30_000L
    }
}
