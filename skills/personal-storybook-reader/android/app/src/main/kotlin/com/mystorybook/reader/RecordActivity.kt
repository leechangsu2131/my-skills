package com.mystorybook.reader

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.view.View
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.PageMarks
import com.mystorybook.reader.core.RecordingSession
import com.mystorybook.reader.core.Titles
import com.mystorybook.reader.databinding.ActivityRecordBinding
import java.io.File
import kotlin.concurrent.thread

/** 새 책 녹음. 책장을 넘기며 읽으니 쉬었다 이어 갈 수 있다. 단추는 [RecordingSession] 이 정한다. */
class RecordActivity : AppCompatActivity() {
    private lateinit var ui: ActivityRecordBinding
    private val session = RecordingSession()
    private lateinit var temp: File
    private var recorder: MediaRecorder? = null
    private var startedAt = 0L
    private var accumulated = 0L
    /** [넘어감]을 누른 때. 쉰 시간을 뺀 녹음 파일 속 시각. */
    private val taps = mutableListOf<Long>()
    private var player: MediaPlayer? = null
    private val askMic = registerForActivityResult(ActivityResultContracts.RequestPermission()) { if (it) startRecording() else Toast.makeText(this, R.string.record_permission, Toast.LENGTH_LONG).show() }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        ui = ActivityRecordBinding.inflate(layoutInflater).also { setContentView(it.root) }
        temp = File(cacheDir, "recording.m4a")
        temp.delete()
        ui.title.doAfterTextChanged { session.setTitle(it?.toString().orEmpty()); draw() }
        ui.start.setOnClickListener { if (session.validTitle) { if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) startRecording() else askMic.launch(Manifest.permission.RECORD_AUDIO) } }
        ui.pause.setOnClickListener { pauseRecording(); session.pause(); draw() }
        ui.resume.setOnClickListener { resumeRecording() }
        ui.finish.setOnClickListener { finishRecording() }
        ui.turn.setOnClickListener { if (session.state == RecordingSession.State.RECORDING) { taps += accumulated + SystemClock.elapsedRealtime() - startedAt; draw() } }
        ui.preview.setOnClickListener { session.preview(); preview(); draw() }
        ui.retake.setOnClickListener { stopPlayer(); temp.delete(); accumulated = 0; taps.clear(); session.retake(); draw() }
        ui.save.setOnClickListener { save() }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (recorder != null || temp.length() > 0) AlertDialog.Builder(this@RecordActivity).setMessage(R.string.record_discard)
                    .setPositiveButton(R.string.record_keep, null)
                    .setNegativeButton(R.string.record_throw_away) { _, _ -> stopRecorder(); temp.delete(); finish() }.show()
                else finish()
            }
        })
        draw()
    }

    override fun onStop() {
        super.onStop()
        if (recorder != null) { pauseRecording(); session.pause(); draw() }
        stopPlayer()
    }

    override fun onDestroy() { stopRecorder(); super.onDestroy() }

    private fun startRecording() {
        temp.delete(); accumulated = 0; taps.clear()
        try {
            val r = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(this) else @Suppress("DEPRECATION") MediaRecorder()
            r.setAudioSource(MediaRecorder.AudioSource.MIC); r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC); r.setAudioSamplingRate(44_100); r.setAudioChannels(1); r.setAudioEncodingBitRate(128_000)
            r.setOutputFile(temp.absolutePath); r.prepare(); r.start(); recorder = r
            session.start(); startedAt = SystemClock.elapsedRealtime(); window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); draw(); tick()
        } catch (e: Exception) { stopRecorder(); temp.delete(); Toast.makeText(this, R.string.record_failed, Toast.LENGTH_LONG).show() }
    }

    private fun pauseRecording() {
        val r = recorder ?: return
        try { r.pause(); accumulated += SystemClock.elapsedRealtime() - startedAt } catch (_: Exception) { stopRecorder() }
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun resumeRecording() {
        try { recorder?.resume(); if (recorder != null) { session.resume(); startedAt = SystemClock.elapsedRealtime(); window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); draw(); tick() } }
        catch (_: Exception) { Toast.makeText(this, R.string.record_failed, Toast.LENGTH_LONG).show() }
    }

    private fun finishRecording() {
        if (recorder == null) return
        if (session.state == RecordingSession.State.RECORDING) accumulated += SystemClock.elapsedRealtime() - startedAt
        val closed = stopRecorder()
        session.finish((accumulated / 1000).toInt())
        if (!closed) { temp.delete(); accumulated = 0; session.retake(); Toast.makeText(this, R.string.record_failed, Toast.LENGTH_LONG).show() }
        draw()
    }

    /** 파일이 제대로 닫혔으면 true. */
    private fun stopRecorder(): Boolean {
        val closed = try { recorder?.stop(); true } catch (_: Exception) { false }
        try { recorder?.reset(); recorder?.release() } catch (_: Exception) { }
        recorder = null; window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        return closed
    }

    private fun tick() {
        ui.time.postDelayed({
            if (session.state == RecordingSession.State.RECORDING) {
                val elapsed = accumulated + SystemClock.elapsedRealtime() - startedAt
                ui.time.text = clock(elapsed / 1000); tick()
            }
        }, 250)
    }

    private fun preview() {
        try {
            stopPlayer(); player = MediaPlayer().also { it.setDataSource(temp.absolutePath); it.setOnCompletionListener { stopPlayer() }; it.prepare(); it.start() }
        } catch (_: Exception) { Toast.makeText(this, R.string.record_failed, Toast.LENGTH_LONG).show() }
    }
    private fun stopPlayer() { try { player?.stop() } catch (_: Exception) { }; try { player?.release() } catch (_: Exception) { }; player = null }

    private fun save() {
        if (session.seconds < 1 || temp.length() <= 0) { Toast.makeText(this, R.string.record_too_short, Toast.LENGTH_LONG).show(); return }
        val title = Titles.display(session.title)
        val library = Library(this)
        stopPlayer()
        ui.save.isEnabled = false
        thread(name = "find-book") {
            val exists = library.catalog()?.find(title) != null
            runOnUiThread {
                if (isFinishing) return@runOnUiThread
                if (!exists) { keep(library, title); return@runOnUiThread }
                AlertDialog.Builder(this).setMessage(R.string.record_replace)
                    .setPositiveButton(R.string.record_save) { _, _ -> keep(library, title) }
                    .setNegativeButton(R.string.cancel, null)
                    .setOnDismissListener { ui.save.isEnabled = true }.show()
            }
        }
    }

    private fun keep(library: Library, title: String) {
        val seconds = session.seconds
        val pressed = taps.toList()
        thread(name = "save-recording") {
            var marksFailed = false
            val error = try {
                val saved = library.saveRecording(title, temp)
                marksFailed = !saveMarks(title, saved, pressed)
                null
            } catch (e: Exception) { e }
            val covered = library.covers.coverOf(title) != null
            runOnUiThread {
                ui.save.isEnabled = true
                if (error != null) {
                    android.util.Log.w(TAG, "녹음 저장 실패: $title", error)
                    Toast.makeText(this, R.string.record_failed, Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                android.util.Log.i(TAG, "녹음 저장: $title · ${seconds}초")
                temp.delete(); session.saved()
                Toast.makeText(this, if (marksFailed) R.string.mark_save_failed else R.string.record_saved, Toast.LENGTH_SHORT).show()
                if (!covered) startActivity(Intent(this, RegisterActivity::class.java).putExtra("title", title))
                finish()
            }
        }
    }

    /** 새 녹음의 표시를 적는다. 옛 녹음의 표시는 버린다. 실패해도 녹음은 남는다. */
    private fun saveMarks(title: String, audio: File, pressed: List<Long>): Boolean = try {
        val store = markStore()
        store.delete(audio.name)
        if (pressed.isNotEmpty()) {
            val meter = MediaPlayer()
            val duration = try { meter.setDataSource(audio.path); meter.prepare(); meter.duration.toLong() } finally { meter.release() }
            val marks = PageMarks.fromTaps(pressed, duration)
            store.save(audio.name, marks)
            android.util.Log.i(TAG, "넘김 표시 저장: $title · ${marks.times.size}개")
        }
        true
    } catch (e: Exception) { android.util.Log.w(TAG, "넘김 표시 저장 실패: $title", e); false }

    private fun draw() {
        val state = session.state
        ui.status.setText(when (state) { RecordingSession.State.RECORDING -> R.string.recording_now; RecordingSession.State.PAUSED -> R.string.recording_paused; RecordingSession.State.FINISHED, RecordingSession.State.PREVIEW -> R.string.recording_finished; else -> R.string.record_ready })
        ui.start.visibility = if (RecordingSession.Button.START in session.buttons) View.VISIBLE else View.GONE
        ui.pause.visibility = if (RecordingSession.Button.PAUSE in session.buttons) View.VISIBLE else View.GONE
        ui.resume.visibility = if (RecordingSession.Button.RESUME in session.buttons) View.VISIBLE else View.GONE
        ui.finish.visibility = if (RecordingSession.Button.FINISH in session.buttons) View.VISIBLE else View.GONE
        ui.preview.visibility = if (RecordingSession.Button.PREVIEW in session.buttons) View.VISIBLE else View.GONE
        ui.retake.visibility = if (RecordingSession.Button.RETAKE in session.buttons) View.VISIBLE else View.GONE
        ui.save.visibility = if (RecordingSession.Button.SAVE in session.buttons) View.VISIBLE else View.GONE
        ui.turn.visibility = if (state == RecordingSession.State.RECORDING) View.VISIBLE else View.GONE
        ui.turn.text = if (taps.isEmpty()) getString(R.string.mark_turn) else getString(R.string.mark_turn_count, taps.size)
        ui.title.isEnabled = state == RecordingSession.State.EMPTY || state == RecordingSession.State.READY
        ui.time.text = clock(if (state == RecordingSession.State.RECORDING) (accumulated + SystemClock.elapsedRealtime() - startedAt) / 1000 else accumulated / 1000)
    }
    private fun clock(seconds: Long) = "${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}"
}
