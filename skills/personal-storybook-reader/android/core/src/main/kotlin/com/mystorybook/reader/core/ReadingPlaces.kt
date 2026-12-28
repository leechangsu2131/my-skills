package com.mystorybook.reader.core

/** 책 한 권에서 멈춘 곳. [leftAtMs] 는 멈춘 때, [durationMs] 는 그때 녹음의 길이. */
data class Place(val positionMs: Long, val durationMs: Long, val leftAtMs: Long)

/**
 * 책마다 어디까지 읽었는지 기억하고, 다시 틀 때 어디서 시작할지 정한다.
 *
 * - [keepMs](하루) 안에 돌아오면 멈춘 곳 [rewindMs](3초) 앞부터.
 * - 끝까지 읽었거나 하루가 지났으면 처음부터.
 * - 녹음 길이가 달라졌으면 새로 녹음한 것으로 보고 처음부터.
 *
 * 시각 [nowMs] 는 폰을 껐다 켜도 이어지는 시계(`System.currentTimeMillis()`)를 넣는다.
 * `elapsedRealtime()` 은 껐다 켜면 0 부터라 하루를 잴 수 없다.
 * 앱을 껐다 켜도 남기려면 [places] 를 저장했다가 [saved] 로 다시 넣는다. 열쇠는 [Titles.key].
 */
class ReadingPlaces(
    saved: Map<String, Place> = emptyMap(),
    private val keepMs: Long = 24L * 60 * 60 * 1000,
    private val rewindMs: Long = 3000,
) {
    private val byKey = LinkedHashMap(saved)

    /** 지금 기억하는 곳(복사본). */
    val places: Map<String, Place> get() = LinkedHashMap(byKey)

    /**
     * 읽던 책을 멈추거나 떠날 때. 이미 다 읽은 책([finished])에는 부르지 않는다.
     * 끝에 닿았거나 길이를 모르면(0 이하) 기억을 지워 다음에는 처음부터 읽는다.
     */
    fun remember(title: String, positionMs: Long, durationMs: Long, nowMs: Long) {
        val key = Titles.key(title)
        if (durationMs <= 0 || positionMs >= durationMs) byKey.remove(key)
        else byKey[key] = Place(positionMs, durationMs, nowMs)
    }

    /** 끝까지 읽었을 때. */
    fun finished(title: String) { byKey.remove(Titles.key(title)) }

    /** 이 책을 틀 때 시작할 곳(밀리초). [durationMs] 는 지금 녹음의 길이. */
    fun startAt(title: String, durationMs: Long, nowMs: Long): Long {
        val place = byKey[Titles.key(title)] ?: return 0
        if (place.durationMs != durationMs) return 0
        // 폰 시계가 뒤로 가서 지난 시간이 음수면 언제 멈췄는지 알 수 없으므로 처음부터.
        if (nowMs - place.leftAtMs !in 0..keepMs) return 0
        return maxOf(0L, place.positionMs - rewindMs)
    }
}
