package com.mystorybook.reader.core

/** 화면이 할 일. */
sealed interface Action {
    data class Play(val title: String) : Action
    data object Pause : Action
    data object Resume : Action
}

/**
 * 언제 읽기 시작하고 멈출지 정한다. 카메라·소리를 모르므로 시간과 결과만 넣어 시험할 수 있다.
 *
 * - 같은 책이 [startAfter]번 잇달아 보여야 튼다. 한 번 잘못 본 것으로 틀지 않는다.
 * - 읽는 중에 다른 책이 [switchAfter]번 잇달아 보이면 그 책으로 바꾼다. 책장을 넘기며 '모름'이 나와도 계속 읽는다.
 * - 어른이 '다른 책'이라고 고치면([correct]) 잘못 본 이름은 [forgetMs] 동안 안 보일 때까지 모른 척한다.
 * - 다 읽은 책은 표지가 [goneMs] 동안 안 보였다가 다시 보여야 또 튼다. 표지를 내려놓은 채 끝없이 되풀이하지 않게.
 * - 말로 고른 책([choose])은 눈앞에 놓인 다른 책에 빼앗기지 않는다. 그 책이 치워지면 평소대로다.
 */
class ReaderSession(
    private val startAfter: Int = 2,
    private val switchAfter: Int = 3,
    private val goneMs: Long = 3000,
    private val forgetMs: Long = 10_000,
) {
    enum class State { WAITING, PLAYING, PAUSED, FINISHED }

    var state = State.WAITING; private set
    /** 읽는 중이거나 방금 다 읽은 책. */
    var title: String? = null; private set

    private var seen: String? = null
    private var streak = 0
    private var goneSince: Long? = null
    private var wrong: String? = null
    private var wrongSeenAt: Long? = null

    /** 다음 사진을 보기까지 쉴 시간. 읽는 동안은 덜 봐서 폰이 덜 뜨거워진다. */
    val nextLookMs: Long get() = if (state == State.PLAYING) 1500 else 200

    fun onSeen(seenNow: String?, nowMs: Long): Action? {
        if (wrong != null) {
            val since = wrongSeenAt ?: nowMs.also { wrongSeenAt = it }
            if (nowMs - since >= forgetMs) wrong = null else if (seenNow == wrong) wrongSeenAt = nowMs
        }
        val found = seenNow.takeUnless { it == wrong }
        if (found != null && found == seen) streak++ else { seen = found; streak = if (found == null) 0 else 1 }
        if (found != title) { if (goneSince == null) goneSince = nowMs }
        val wasGone = goneSince?.let { nowMs - it >= goneMs } ?: false
        if (found == null) return null

        if (found == title) {
            val back = state == State.FINISHED || state == State.PAUSED
            if (!back || !wasGone) { goneSince = null; return null }
            if (streak < startAfter) return null
            goneSince = null
            return if (state == State.PAUSED) { state = State.PLAYING; Action.Resume } else play(found)
        }
        return if (streak >= if (state == State.PLAYING) switchAfter else startAfter) play(found) else null
    }

    fun onTap(): Action? = when (state) {
        State.PLAYING -> { state = State.PAUSED; goneSince = null; Action.Pause }
        State.PAUSED -> { state = State.PLAYING; Action.Resume }
        State.FINISHED -> title?.let(::play)
        State.WAITING -> null
    }

    /** 읽는 책이 틀렸다고 어른이 [book] 을 골랐다. 카메라가 여전히 옛 이름으로 봐도 되돌아가지 않는다. */
    fun correct(book: String): Action {
        val old = title
        val action = play(book)
        wrong = old?.takeIf { it != book }
        return action
    }

    /** 말로 [book] 을 골랐다. 지금 앞에 보이는 다른 책은 [correct] 처럼 [forgetMs] 동안 안 보일 때까지 모른 척한다. */
    fun choose(book: String, nowMs: Long): Action {
        // 방금까지 보인 책(한두 번 놓친 것 포함). 이미 모른 척하던 책이 있으면 그 책이 앞에 있다.
        val inFront = seen ?: wrong ?: title?.takeIf { goneSince?.let { since -> nowMs - since < goneMs } ?: true }
        val action = play(book)
        wrong = inFront?.takeIf { it != book }
        return action
    }

    fun onFinished() { if (state == State.PLAYING) { state = State.FINISHED; goneSince = null } }

    /** 소리를 틀지 못했거나 어른 화면으로 갈 때. */
    fun reset() { state = State.WAITING; title = null; seen = null; streak = 0; goneSince = null; wrong = null }

    private fun play(book: String): Action {
        wrong = null; wrongSeenAt = null
        state = State.PLAYING; title = book; streak = 0; goneSince = null
        return Action.Play(book)
    }
}
