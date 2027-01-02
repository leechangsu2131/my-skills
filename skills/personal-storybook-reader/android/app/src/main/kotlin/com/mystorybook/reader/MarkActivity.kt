package com.mystorybook.reader

import android.media.AudioAttributes
import android.media.MediaPlayer
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.MarkStore
import com.mystorybook.reader.core.PageCue
import com.mystorybook.reader.core.PageMarks
import com.mystorybook.reader.databinding.ActivityMarkBinding
import kotlin.concurrent.thread

/** 어른이 녹음을 들으며 책장 넘기는 때를 표시한다. extra `title` 로 책을 받는다. */
class MarkActivity : AppCompatActivity() {
    private lateinit var ui: ActivityMarkBinding
    private lateinit var store: MarkStore
    private var book: Book? = null
    private var player: MediaPlayer? = null
    private val chime = PageChime()
    /** 저장돼 있는 표시. */
    private var saved: PageMarks? = null
    private var cue: PageCue? = null
    /** 이번에 [넘어감]을 누른 시각(당기기 전). */
    private val taps = mutableListOf<Long>()
    private var ended = false
    private var hereUntil = 0L

    private val watch = object : Runnable {
        override fun run() {
            val now = player ?: return
            if (!now.isPlaying) return
            val position = now.currentPosition.toLong()
            // 새로 누르기 시작하면 옛 표시는 울리지 않는다(헷갈리지 않게).
            if (cue?.reached(position) == true && taps.isEmpty()) { chime.ring(); hereUntil = position + 1500 }
            draw()
            ui.root.postDelayed(this, 100)
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        val title = intent.getStringExtra("title") ?: run { finish(); return }
        ui = ActivityMarkBinding.inflate(layoutInflater).also { setContentView(it.root) }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        store = markStore()
        state?.getLongArray("taps")?.let { taps.addAll(it.toList()) }
        ui.book.text = title
        ui.play.setOnClickListener { toggle() }
        ui.restart.setOnClickListener { ifDropped { restart() } }
        ui.turn.setOnClickListener { player?.takeIf { it.isPlaying }?.let { taps += it.currentPosition.toLong(); draw() } }
        ui.undo.setOnClickListener { taps.removeLastOrNullCompat(); draw() }
        ui.save.setOnClickListener { save() }
        ui.accept.setOnClickListener { saved?.let { write(it.copy(byHand = true)) } }
        ui.restore.setOnClickListener {
            ask(getString(R.string.mark_restore_ask)) {
                val name = book?.audio?.name ?: return@ask
                val length = player?.duration?.toLong() ?: return@ask
                try { check(store.restore(name, length)) } catch (e: Exception) {
                    Log.w(TAG, "넘김 표시를 되돌리지 못함", e)
                    Toast.makeText(this, R.string.mark_failed, Toast.LENGTH_LONG).show()
                }
                taps.clear(); show(store.load(name, length))
            }
        }
        ui.clear.setOnClickListener {
            ask(getString(R.string.mark_clear_ask)) { book?.let { store.delete(it.audio.name) }; saved = null; cue = null; taps.clear(); draw() }
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() = ifDropped { finish() }
        })
        draw()
        thread(name = "mark-book") {
            val found = Library(this).catalog()?.find(title)
            runOnUiThread { if (!isDestroyed && !isFinishing) open(found) }
        }
    }

    private fun open(found: Book?) {
        val next = MediaPlayer()
        try {
            checkNotNull(found) { "책이 없음" }
            next.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            next.setDataSource(this, Uri.parse(found.audio.uri))
            next.setOnCompletionListener { ended = true; draw() }
            next.prepare()
        } catch (e: Exception) {
            next.release()
            Log.w(TAG, "표시할 녹음을 열지 못함", e)
            Toast.makeText(this, R.string.mark_cannot_open, Toast.LENGTH_LONG).show()
            finish()
            return
        }
        book = found
        player = next
        show(store.load(found.audio.name, next.duration.toLong()))
    }

    /** 저장된 표시를 바꿔 들고, 지금 듣는 곳 뒤의 것부터 울린다. */
    private fun show(marks: PageMarks?) {
        saved = marks
        val position = player?.currentPosition?.toLong() ?: 0
        cue = marks?.let { PageCue(it.times).apply { start(position) } }
        draw()
    }

    private fun toggle() {
        val now = player ?: return
        if (now.isPlaying) now.pause() else {
            if (ended) { restart(); return }
            now.start(); listen()
        }
        draw()
    }

    private fun restart() {
        val now = player ?: return
        taps.clear(); ended = false; hereUntil = 0
        now.seekTo(0L, MediaPlayer.SEEK_CLOSEST)
        cue?.start(0)
        now.start(); listen(); draw()
    }

    private fun listen() { ui.root.removeCallbacks(watch); ui.root.post(watch) }

    private fun pause() { player?.takeIf { it.isPlaying }?.pause() }

    private fun save() {
        val now = player ?: return
        if (taps.isEmpty()) return
        val marks = PageMarks.fromTaps(taps, now.duration.toLong())
        val old = saved
        if (old == null) write(marks) else ask(getString(R.string.mark_replace_ask, old.times.size, marks.times.size)) { write(marks) }
    }

    private fun write(marks: PageMarks) {
        val target = book ?: return
        try {
            check(store.save(target.audio.name, marks))
        } catch (e: Exception) {
            Log.w(TAG, "넘김 표시 저장 실패: ${target.title}", e)
            Toast.makeText(this, R.string.mark_failed, Toast.LENGTH_LONG).show()
            return
        }
        Log.i(TAG, "넘김 표시 저장: ${target.title} · ${marks.times.size}개")
        Toast.makeText(this, R.string.mark_saved, Toast.LENGTH_SHORT).show()
        taps.clear()
        show(marks)
    }

    /** 저장하지 않은 것이 있으면 버려도 되는지 묻는다. */
    private fun ifDropped(then: () -> Unit) { if (taps.isEmpty()) then() else ask(getString(R.string.mark_drop_ask, taps.size), then) }

    private fun ask(message: String, yes: () -> Unit) {
        AlertDialog.Builder(this).setMessage(message)
            .setPositiveButton(R.string.mark_yes) { _, _ -> yes() }
            .setNegativeButton(R.string.mark_no, null).show()
    }

    private fun draw() {
        val now = player
        val playing = now?.isPlaying == true
        val position = now?.currentPosition?.toLong() ?: 0
        val marks = saved
        ui.time.text = "${clock(position)} / ${clock(now?.duration?.toLong() ?: 0)}"
        ui.info.text = when {
            now == null -> getString(R.string.mark_loading)
            playing && position < hereUntil -> getString(R.string.mark_here)
            ended -> getString(R.string.mark_ended)
            marks == null -> getString(R.string.mark_none)
            marks.byHand -> getString(R.string.mark_hand, marks.times.size)
            else -> getString(R.string.mark_guess, marks.times.size)
        }
        ui.count.text = getString(R.string.mark_count, taps.size)
        ui.play.setText(if (playing) R.string.mark_pause else R.string.mark_play)
        // 다 들은 뒤 [듣기]는 처음부터라, 누른 것이 있으면 [처음부터]로만(묻고 버린다).
        ui.play.isEnabled = now != null && !(ended && taps.isNotEmpty())
        ui.restart.isEnabled = now != null
        ui.turn.isEnabled = playing
        ui.undo.isEnabled = taps.isNotEmpty()
        ui.save.isEnabled = now != null && taps.isNotEmpty()
        ui.accept.visibility = if (marks != null && !marks.byHand && taps.isEmpty()) View.VISIBLE else View.GONE
        ui.clear.isEnabled = marks != null
        val old = book
        ui.restore.visibility = if (now != null && old != null && taps.isEmpty() && !playing &&
            store.hasBackup(old.audio.name, now.duration.toLong())) View.VISIBLE else View.GONE
    }

    private fun clock(ms: Long) = "${ms / 60_000}:${(ms / 1000 % 60).toString().padStart(2, '0')}"

    /** `removeLast` 는 새 안드로이드의 자바 함수와 이름이 같아 노트9 에서 멈출 수 있다. */
    private fun <T> MutableList<T>.removeLastOrNullCompat() { if (isNotEmpty()) removeAt(lastIndex) }

    override fun onSaveInstanceState(out: Bundle) {
        super.onSaveInstanceState(out)
        out.putLongArray("taps", taps.toLongArray())
    }

    override fun onStop() {
        super.onStop()
        if (player != null) { pause(); draw() }
    }

    override fun onDestroy() {
        if (::ui.isInitialized) ui.root.removeCallbacks(watch)
        player?.release(); player = null
        chime.release()
        super.onDestroy()
    }
}
