package com.mystorybook.reader

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.mystorybook.reader.core.Action
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverMatcher
import com.mystorybook.reader.core.PageCue
import com.mystorybook.reader.core.ReaderSession
import com.mystorybook.reader.core.ReadingPlaces
import com.mystorybook.reader.core.TapGuard
import com.mystorybook.reader.core.ToddlerSound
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
    private val sounds = ToddlerSounds()
    private val taps = TapGuard()
    private val openParent = Runnable { resetParentButton(); startActivity(Intent(this, ParentActivity::class.java)) }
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
            if (!taps.accept(SystemClock.elapsedRealtime())) return@setOnClickListener
            if (!cameraAllowed()) askCamera.launch(Manifest.permission.CAMERA) else session.onTap()?.let(::run)
            show()
        }
        holdToOpenParent()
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
        resetParentButton()
        leave(); narrator.stop(); session.reset()
    }

    override fun onDestroy() { chime.release(); sounds.release(); super.onDestroy() }

    /** ⚙ 는 [PARENT_HOLD_MS] 동안 꾹 눌러야 열린다. 누르는 동안 단추가 커져 어른이 눌리는 것을 안다. */
    @SuppressLint("ClickableViewAccessibility")
    private fun holdToOpenParent() {
        ui.parent.setOnTouchListener { view, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    view.animate().scaleX(1.6f).scaleY(1.6f).alpha(1f).setDuration(PARENT_HOLD_MS)
                    view.postDelayed(openParent, PARENT_HOLD_MS)
                }
                MotionEvent.ACTION_MOVE ->
                    if (event.x < 0 || event.y < 0 || event.x > view.width || event.y > view.height) resetParentButton()
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> resetParentButton()
            }
            true
        }
        // 화면 읽어 주기(접근성)로는 길게 누르기 동작으로 연다.
        ui.parent.setOnLongClickListener { openParent.run(); true }
    }

    private fun resetParentButton() {
        ui.parent.removeCallbacks(openParent)
        ui.parent.animate().cancel()
        ui.parent.scaleX = 1f; ui.parent.scaleY = 1f; ui.parent.alpha = 0.5f
    }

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
                if (!started) { narrator.stop(); session.reset(); sounds.ring(ToddlerSound.FAILED); show(); ui.hint.setText(R.string.cannot_play); return }
            }
            Action.Pause -> { narrator.pause(); remember(); sounds.ring(ToddlerSound.PAUSE) }
            Action.Resume -> { sounds.ring(ToddlerSound.RESUME); narrator.resume(); listen() }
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
        session.onFinished(); sounds.ring(ToddlerSound.FINISHED); show()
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
        showPicture()
        ui.hint.text = when {
            !cameraAllowed() -> getString(R.string.need_camera)
            session.state == ReaderSession.State.PLAYING -> ""
            session.state == ReaderSession.State.PAUSED -> getString(R.string.paused)
            session.state == ReaderSession.State.FINISHED -> getString(R.string.finished)
            seedProgress != null -> getString(R.string.cover_seeding, seedProgress!!.first, seedProgress!!.second)
            matcher != null && (matcher?.size == 0 || catalog?.books.isNullOrEmpty()) -> getString(R.string.need_setup_hold)
            else -> getString(R.string.show_cover)
        }
    }

    /** 지금 상태를 큰 그림으로. 읽는 중에는 표지만 보이게 아무것도 올리지 않는다. */
    private fun showPicture() {
        val picture = when {
            !cameraAllowed() -> R.drawable.toddler_adult to R.string.toddler_adult
            session.state == ReaderSession.State.PLAYING -> null
            session.state == ReaderSession.State.PAUSED -> R.drawable.toddler_play to R.string.toddler_play
            session.state == ReaderSession.State.FINISHED -> R.drawable.toddler_again to R.string.toddler_again
            seedProgress == null && matcher != null && (matcher?.size == 0 || catalog?.books.isNullOrEmpty()) ->
                R.drawable.toddler_adult to R.string.toddler_adult
            else -> R.drawable.toddler_book to R.string.toddler_book
        }
        ui.picture.visibility = if (picture == null) View.GONE else View.VISIBLE
        if (picture == null) return
        ui.picture.setImageResource(picture.first)
        ui.picture.contentDescription = getString(picture.second)
        // 기다릴 때는 카메라가 보여야 하니 책 그림은 아래에 작게, 쉼·다 읽음은 가운데 크게.
        val waiting = picture.first == R.drawable.toddler_book
        val size = ((if (waiting) 96 else 180) * resources.displayMetrics.density).toInt()
        ui.picture.layoutParams = FrameLayout.LayoutParams(size, size, if (waiting) Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL else Gravity.CENTER)
    }

    private companion object { const val PARENT_HOLD_MS = 3000L }
}
