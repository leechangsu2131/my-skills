package com.mystorybook.reader

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.MediaPlayer
import android.net.Uri
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Chime
import com.mystorybook.reader.core.MarkStore
import com.mystorybook.reader.core.ToddlerSound
import java.io.File

/** 책 읽어 주는 목소리. 지금은 가족 녹음 하나. AI 음성은 이 모양으로 하나 더 만든다(ISSUE-003). */
interface Narrator {
    /** 지금 읽는 곳. 읽는 책이 없으면 null. */
    val spot: Spot?

    /** [from] 에 전체 길이(밀리초)를 주면 돌려주는 곳부터 읽는다. 시작하지 못하면 false. [onEnd] 는 화면 스레드에서, 끝까지 읽었을 때만 온다. */
    fun play(book: Book, from: (Long) -> Long, onEnd: () -> Unit): Boolean
    fun pause()
    fun resume()
    /** [toMs] 로 옮긴다. 읽는 중이면 거기서 이어 읽고 쉬는 중이면 쉰 채로. 옮기는 동안에도 [spot] 은 새 자리를 말해야 한다. */
    fun seek(toMs: Long)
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
    // 옮기는 동안 MediaPlayer.currentPosition 은 새 자리를 돌려준다(안드로이드 10 mediaplayer.cpp 의 getCurrentPosition).
    override fun seek(toMs: Long) { player?.seekTo(toMs, MediaPlayer.SEEK_CLOSEST) }
    override fun stop() { player?.release(); player = null }
}

/** 넘김 표시를 두는 곳(ISSUE-014). */
fun Context.markStore() = MarkStore(File(filesDir, "marks"))

/** 파일 없이 만든 짧은 소리 하나. 읽는 목소리와 같은 음량 단추를 따른다. 소리를 못 내도 읽기는 계속한다. */
open class ShortSound(private val what: String, private val samples: () -> ShortArray) {
    private var track: AudioTrack? = null

    fun ring() {
        try {
            val ready = track ?: make().also { track = it }
            if (ready.playState != AudioTrack.PLAYSTATE_STOPPED) ready.stop()
            ready.reloadStaticData()
            ready.play()
        } catch (e: Exception) { android.util.Log.w(TAG, "$what 내지 못함", e); release() }
    }

    fun release() { track?.release(); track = null }

    private fun make(): AudioTrack {
        val data = samples()
        return AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(Chime.SAMPLE_RATE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STATIC)
            .setBufferSizeInBytes(data.size * 2)
            .build().also { it.write(data, 0, data.size) }
    }
}

/** 책장 넘길 때의 짧은 소리. */
class PageChime : ShortSound("넘김 소리를", Chime::samples)

/** 아기 화면의 상태 소리. */
class ToddlerSounds {
    private val sounds = ToddlerSound.entries.associateWith { ShortSound("상태 소리를", it::samples) }

    fun ring(sound: ToddlerSound) { sounds.getValue(sound).ring() }

    fun release() { sounds.values.forEach { it.release() } }
}
