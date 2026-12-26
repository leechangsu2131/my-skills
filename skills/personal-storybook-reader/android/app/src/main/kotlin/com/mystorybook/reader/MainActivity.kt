package com.mystorybook.reader

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.view.View
import android.view.WindowManager
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.mystorybook.reader.core.Action
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverMatcher
import com.mystorybook.reader.core.PageCue
import com.mystorybook.reader.core.ReaderSession
import com.mystorybook.reader.core.ReadingPlaces
import com.mystorybook.reader.databinding.ActivityMainBinding
import org.opencv.android.OpenCVLoader
import kotlin.concurrent.thread

/** 아기가 쓰는 화면: 표지를 보이면 읽고, 누르면 쉬고, 다 읽으면 멈춘다. 무엇을 할지는 [ReaderSession] 이 정한다. */
class MainActivity : AppCompatActivity() {
    private lateinit var ui: ActivityMainBinding
    private lateinit var library: Library
    private lateinit var narrator: Narrator
    private lateinit var places: ReadingPlaces
    private val session = ReaderSession()
    /** 소리를 틀고 있는 책. */
    private var reading: String? = null
    /** 읽는 책의 넘김 표시. 표시가 없는 책은 null. */
    private var cue: PageCue? = null
    private val chime = PageChime()
    private val watch = object : Runnable {
        override fun run() {
            val title = reading ?: return
            if (session.state != ReaderSession.State.PLAYING) return
            val spot = narrator.spot ?: return
            if (cue?.reached(spot.positionMs) == true) {
                chime.ring()
                Log.i(TAG, "넘김 소리: $title · ${spot.positionMs / 1000}초")
            }
            ui.root.postDelayed(this, 100)
        }
    }
    private var camera: CameraFeed? = null
    private var catalog: Catalog? = null
    @Volatile private var matcher: CoverMatcher? = null
    @Volatile private var nextLook = 0L
    @Volatile private var seedProgress: Pair<Int, Int>? = null

    private val askCamera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { if (it) startCamera() else show() }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        // 설치 화면의 [열기]로 연 뒤 아이콘을 누르면 첫 화면이 하나 더 겹친다. 겹친 것을 닫아 하던 녹음·가져오기로 돌아간다.
        if (!isTaskRoot && intent.action == Intent.ACTION_MAIN) { finish(); return }
        check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        ui = ActivityMainBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        narrator = RecordingNarrator(this)
        places = ReadingPlaces(library.places)
        ui.screen.setOnClickListener {
            if (!cameraAllowed()) askCamera.launch(Manifest.permission.CAMERA) else session.onTap()?.let(::run)
            show()
        }
        ui.parent.setOnLongClickListener { startActivity(Intent(this, ParentActivity::class.java)); true }
    }

    override fun onStart() {
        super.onStart()
        SeedCovers.start(this, object : SeedCovers.Listener {
            override fun progress(done: Int, total: Int) { runOnUiThread { seedProgress = done to total; show() } }
            override fun complete() { val fresh = library.covers.matcher(); runOnUiThread { seedProgress = null; matcher = fresh; show() } }
        })
        show()
        if (cameraAllowed()) startCamera() else askCamera.launch(Manifest.permission.CAMERA)
        thread(name = "library") {
            val books = library.catalog()
            val covers = library.covers.matcher()
            Log.i(TAG, "준비: 책 ${books?.books?.size ?: 0}권, 표지 ${covers.size}장")
            runOnUiThread { catalog = books; matcher = covers; show() }
            // 집 PC 가 이름을 적어 준 표지는 어른 화면을 열지 않아도 등록한다.
            pendingWorker.execute {
                val named = try { pendingCovers().applyTitles(library.covers) } catch (e: Exception) { Log.w(TAG, "적어 준 이름을 등록하지 못함", e); 0 }
                if (named == 0) return@execute
                Log.i(TAG, "이름 붙임: 집 PC 가 적어 준 ${named}장")
                val fresh = library.covers.matcher()
                runOnUiThread { matcher = fresh; show() }
            }
        }
    }

    override fun onStop() {
        super.onStop()
        camera?.stop(); camera = null
        leave(); narrator.stop(); session.reset()
    }

    override fun onDestroy() { chime.release(); super.onDestroy() }

    private fun cameraAllowed() = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    private fun startCamera() {
        if (camera != null) return
        camera = CameraFeed(this, ui.preview, ::look).also { feed ->
            feed.start(library.frontCamera) { Log.e(TAG, "카메라를 열지 못함", it) }
        }
    }

    /** 카메라 스레드에서 온다. */
    private fun look(frame: Frame) {
        val ready = matcher ?: return
        if (ready.size == 0 || SystemClock.elapsedRealtime() < nextLook) return
        val gray = frame.gray()
        val result = try { ready.identify(gray) } finally { gray.release() }
        val best = result.candidates.firstOrNull()
        Log.d(TAG, "봄: ${result.title ?: "모름"} · 일치 ${best?.inliers ?: 0} · ${result.elapsedMs}ms")
        val now = SystemClock.elapsedRealtime()
        nextLook = now + 200
        runOnUiThread {
            if (camera == null) return@runOnUiThread
            session.onSeen(result.title, now)?.let(::run)
            nextLook = now + session.nextLookMs
        }
    }

    private fun run(action: Action) {
        when (action) {
            is Action.Play -> {
                val book = catalog?.find(action.title)
                leave()
                var from = 0L
                val started = book != null && narrator.play(book, { length -> places.startAt(book.title, length, System.currentTimeMillis()).also { from = it } }) { finished() }
                cue = null
                if (started && book != null) {
                    reading = action.title
                    val marks = narrator.spot?.let { markStore().load(book.audio.name, it.durationMs) }
                    cue = marks?.let { PageCue(it.times).apply { start(from) } }
                    listen()
                }
                Log.i(TAG, "읽기: ${action.title} · ${if (started) "시작 ${from / 1000}초" else "소리 없음"}")
                if (!started) { narrator.stop(); session.reset(); show(); ui.hint.setText(R.string.cannot_play); return }
            }
            Action.Pause -> { narrator.pause(); remember() }
            Action.Resume -> { narrator.resume(); listen() }
        }
        show()
    }

    private fun listen() {
        ui.root.removeCallbacks(watch)
        if (cue != null) ui.root.post(watch)
    }

    private fun finished() {
        reading?.let(places::finished); reading = null
        library.places = places.places
        session.onFinished(); show()
    }

    /** 읽던 곳을 적어 둔다. 멈출 때마다 적으니 폰이 갑자기 꺼져도 남는다. */
    private fun remember() {
        val title = reading ?: return
        val spot = narrator.spot ?: return
        places.remember(title, spot.positionMs, spot.durationMs, System.currentTimeMillis())
        library.places = places.places
    }

    private fun leave() { remember(); reading = null }

    private fun show() {
        val title = session.title
        val cover = title?.let(library.covers::coverOf)
        ui.cover.visibility = if (cover == null) View.GONE else View.VISIBLE
        if (cover != null && ui.cover.tag != cover.id) ui.cover.setImageBitmap(BitmapFactory.decodeFile(library.covers.photo(cover).path))
        ui.cover.tag = cover?.id
        ui.title.text = title.orEmpty()
        ui.hint.text = when {
            !cameraAllowed() -> getString(R.string.need_camera)
            session.state == ReaderSession.State.PLAYING -> ""
            session.state == ReaderSession.State.PAUSED -> getString(R.string.paused)
            session.state == ReaderSession.State.FINISHED -> getString(R.string.finished)
            seedProgress != null -> getString(R.string.cover_seeding, seedProgress!!.first, seedProgress!!.second)
            matcher != null && (matcher?.size == 0 || catalog?.books.isNullOrEmpty()) -> getString(R.string.need_setup)
            else -> getString(R.string.show_cover)
        }
    }
}
