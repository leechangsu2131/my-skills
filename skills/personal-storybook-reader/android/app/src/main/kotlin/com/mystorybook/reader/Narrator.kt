package com.mystorybook.reader

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.net.Uri
import com.mystorybook.reader.core.Book

/** 책 읽어 주는 목소리. 지금은 가족 녹음 하나. AI 음성은 이 모양으로 하나 더 만든다(ISSUE-003). */
interface Narrator {
    /** 지금 읽는 곳. 읽는 책이 없으면 null. */
    val spot: Spot?

    /** [from] 에 전체 길이(밀리초)를 주면 돌려주는 곳부터 읽는다. 시작하지 못하면 false. [onEnd] 는 화면 스레드에서, 끝까지 읽었을 때만 온다. */
    fun play(book: Book, from: (Long) -> Long, onEnd: () -> Unit): Boolean
    fun pause()
    fun resume()
    fun stop()
}

data class Spot(val positionMs: Long, val durationMs: Long)

class RecordingNarrator(private val context: Context) : Narrator {
    private var player: MediaPlayer? = null

    override val spot get() = player?.let { Spot(it.currentPosition.toLong(), it.duration.toLong()) }

    override fun play(book: Book, from: (Long) -> Long, onEnd: () -> Unit): Boolean {
        stop()
        val next = MediaPlayer()
        return try {
            next.setAudioAttributes(
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
            )
            next.setDataSource(context, Uri.parse(book.audio.uri))
            next.setOnCompletionListener { onEnd() }
            next.prepare()
            from(next.duration.toLong()).let { if (it > 0) next.seekTo(it, MediaPlayer.SEEK_CLOSEST) }
            next.start()
            player = next
            true
        } catch (e: Exception) {
            android.util.Log.w(TAG, "소리를 틀지 못함", e)
            next.release()
            false
        }
    }

    override fun pause() { player?.pause() }
    override fun resume() { player?.start() }
    override fun stop() { player?.release(); player = null }
}
