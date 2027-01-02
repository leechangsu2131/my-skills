package com.mystorybook.reader

import android.Manifest
import android.annotation.SuppressLint
import android.app.Dialog
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Rect
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.ArrayAdapter
import android.widget.Toast
import android.widget.FrameLayout
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDialog
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Action
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverMatcher
import com.mystorybook.reader.core.CropQuad
import com.mystorybook.reader.core.Fix
import com.mystorybook.reader.core.GearSwipe
import com.mystorybook.reader.core.PageCue
import com.mystorybook.reader.core.PageMarks
import com.mystorybook.reader.core.ReaderSession
import com.mystorybook.reader.core.ReadingPlaces
import com.mystorybook.reader.core.Skip
import com.mystorybook.reader.core.Titles
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.turned
import com.mystorybook.reader.core.without
import com.mystorybook.reader.core.TapGuard
import com.mystorybook.reader.core.ToddlerSound
import com.mystorybook.reader.databinding.ActivityMainBinding
import com.mystorybook.reader.databinding.DialogGearBinding
import com.mystorybook.reader.databinding.DialogPickBookBinding
import org.opencv.android.OpenCVLoader
import org.opencv.core.Point
import kotlin.concurrent.thread
import kotlin.math.hypot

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
    /** 읽는 중에 ⚙ 창에서 켜는 '고치며 읽기'. */
    private var fixing = false
    /** 앞뒤로 옮길 때 지금 자리를 알리는 글. 잇달아 누르면 앞의 것을 지운다. */
    private var skipToast: Toast? = null
    /** 이번에 고치며 읽는 동안 고치기 전 것을 이미 남긴 녹음. */
    private val backedUp = HashSet<String>()
    /** [다른 책이에요] 를 고르는 중에는 카메라가 본 것으로 바꾸지 않는다. */
    private var picking: Dialog? = null
    @Volatile private var wantShot = false
    @Volatile private var shot: CoverShot? = null
    private val sounds = ToddlerSounds()
    private val taps = TapGuard()
    /** ⚙ 를 왼쪽으로 밀면 뜨는 창. */
    private var menu: AlertDialog? = null
    private val watch = object : Runnable {
        override fun run() {
            val title = reading ?: return
            if (session.state != ReaderSession.State.PLAYING) return
            val spot = narrator.spot ?: return
            if (cue?.reached(spot.positionMs) == true) {
                chime.ring()
                Log.i(TAG, "넘김 소리: $title · ${spot.positionMs / 1000}초")
                showFix()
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
        ui.fixBack.setOnClickListener { skip(-Skip.STEP_MS) }
        ui.fixForward.setOnClickListener { skip(Skip.STEP_MS) }
        ui.fixTurn.setOnClickListener { fixTurn() }
        ui.fixNot.setOnClickListener { fixNot() }
        ui.fixBook.setOnClickListener { pickBook() }
        swipeToOpenMenu()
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
        picking?.dismiss(); picking = null
        menu?.dismiss(); menu = null
        camera?.stop(); camera = null
        resetGear()
        leave(); narrator.stop(); session.reset()
    }

    override fun onDestroy() { chime.release(); sounds.release(); super.onDestroy() }

    /**
     * ⚙ 를 왼쪽으로 밀면([GearSwipe]) 설정 창이 열린다. ⚙ 가 손가락을 따라오고, 지금 떼면 열릴 때 커진다.
     * 그냥 누르면 아무것도 열리지 않고 ⚙ 가 왼쪽으로 살짝 흔들려 미는 방향만 알려 준다.
     */
    @SuppressLint("ClickableViewAccessibility")
    private fun swipeToOpenMenu() {
        val density = resources.displayMetrics.density
        var downX = 0f
        var downY = 0f
        var moved = false
        ui.parent.setOnTouchListener { view, event ->
            // ⚙ 자체가 따라 움직이므로 화면 기준 자리(raw)로 잰다.
            val dx = (event.rawX - downX) / density
            val dy = (event.rawY - downY) / density
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX; downY = event.rawY; moved = false
                    view.animate().cancel(); view.translationX = 0f; view.alpha = 1f
                }
                MotionEvent.ACTION_MOVE -> {
                    if (hypot(dx, dy) * density > ViewConfiguration.get(this).scaledTouchSlop) moved = true
                    view.translationX = dx.coerceIn(-GearSwipe.OPEN_DP * 1.5f, 0f) * density
                    val size = if (GearSwipe.opens(dx, dy)) 1.6f else 1f
                    view.scaleX = size; view.scaleY = size
                }
                MotionEvent.ACTION_UP -> {
                    val open = GearSwipe.opens(dx, dy)
                    resetGear()
                    if (open) showMenu() else if (!moved) nudgeGear()
                }
                MotionEvent.ACTION_CANCEL -> resetGear()
            }
            true
        }
        // 화면 읽어 주기(접근성)는 위의 터치를 거치지 않고 누르기(두 번 두드리기)로 연다.
        ui.parent.setOnClickListener { showMenu() }
        // 제스처로 뒤로 가는 폰에서 화면 끝의 왼쪽 밀기가 '뒤로 가기'로 먹히지 않게.
        ui.parent.addOnLayoutChangeListener { v, l, t, r, b, _, _, _, _ -> v.systemGestureExclusionRects = listOf(Rect(0, 0, r - l, b - t)) }
    }

    private fun resetGear() {
        ui.parent.animate().cancel()
        ui.parent.translationX = 0f; ui.parent.scaleX = 1f; ui.parent.scaleY = 1f; ui.parent.alpha = 0.5f
    }

    private fun nudgeGear() {
        val step = 16 * resources.displayMetrics.density
        ui.parent.animate().translationX(-step).setDuration(120).withEndAction { ui.parent.animate().translationX(0f).setDuration(120) }
    }

    /** [고치며 읽기]·[어른 화면]. 고치며 읽기는 책을 읽는 중에만 켤 수 있다. */
    private fun showMenu() {
        if (menu?.isShowing == true || picking != null) return
        val items = DialogGearBinding.inflate(layoutInflater)
        val dialog = AlertDialog.Builder(this).setView(items.root).setNegativeButton(R.string.cancel, null).create()
        items.fixMode.isEnabled = reading != null
        items.fixMode.setText(when { reading == null -> R.string.fix_only_reading; fixing -> R.string.fix_off; else -> R.string.fix_on })
        items.fixMode.setOnClickListener {
            dialog.dismiss()
            if (reading == null) return@setOnClickListener
            if (fixing) stopFixing() else fixing = true
            showFix()
        }
        items.adult.setOnClickListener {
            dialog.dismiss()
            startActivity(Intent(this, ParentActivity::class.java))
        }
        menu = dialog
        dialog.show()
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
        if (wantShot) {
            wantShot = false
            shot = CoverShot.of(frame)   // 귀퉁이는 책을 고른 뒤 [CropDialog] 에서 맞춘다
        }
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
            if (picking == null) session.onSeen(result.title, now)?.let(::run)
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
        stopFixing()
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

    private fun leave() { remember(); reading = null; stopFixing() }

    private fun stopFixing() { fixing = false; backedUp.clear() }

    /** 고치는 단추들. 읽는 책이 없으면 숨긴다. */
    private fun showFix() {
        ui.fix.visibility = if (fixing && reading != null) View.VISIBLE else View.GONE
        val playing = session.state == ReaderSession.State.PLAYING
        ui.fixTurn.isEnabled = playing
        ui.fixNot.isEnabled = playing && justRang() != null
    }

    /** 10초 안에 울린 표시. */
    private fun justRang(): Long? {
        val hit = cue?.lastHit ?: return null
        val now = narrator.spot?.positionMs ?: return null
        return hit.takeIf { now - it in 0L..10_000L }
    }

    /** [◀ 5초 뒤로]·[5초 앞으로 ▶]. */
    private fun skip(deltaMs: Long) {
        if (reading == null) return
        val spot = narrator.spot ?: return
        val to = Skip.target(spot.positionMs, deltaMs, spot.durationMs)
        narrator.seek(to)
        // 옮긴 자리부터 다시 센다. 안 그러면 되감은 곳의 넘어감 소리가 안 난다.
        cue?.start(to)
        skipToast?.cancel()
        skipToast = Toast.makeText(this, getString(R.string.fix_at, clock(to), clock(spot.durationMs)), Toast.LENGTH_SHORT).also { it.show() }
        showFix()
    }

    private fun clock(ms: Long) = "${ms / 60_000}:${(ms / 1000 % 60).toString().padStart(2, '0')}"

    private fun fixTurn() = fix { marks, now -> marks.turned(now) }

    private fun fixNot() {
        val hit = justRang()
        if (hit == null) showFix() else fix { marks, _ -> marks.without(hit) }
    }

    /** 녹음은 멈추지 않고, 고칠 때마다 바로 저장한다. */
    private fun fix(change: (PageMarks, Long) -> Fix?) {
        if (session.state != ReaderSession.State.PLAYING) return
        val title = reading ?: return
        val book = catalog?.find(title) ?: return
        val spot = narrator.spot ?: return
        val done = try {
            val store = markStore()
            val old = store.load(book.audio.name, spot.durationMs) ?: PageMarks(spot.durationMs, true, emptyList())
            val done = change(old, spot.positionMs) ?: return
            if (book.audio.name !in backedUp) { store.backup(book.audio.name, spot.durationMs); backedUp += book.audio.name }
            check(store.save(book.audio.name, done.marks))
            done
        } catch (e: Exception) {
            Log.w(TAG, "넘김 고침 저장 실패: $title", e)
            Toast.makeText(this, R.string.mark_failed, Toast.LENGTH_LONG).show()
            return
        }
        // 방금 넣은 표시가 곧바로 울리지 않게 지금 뒤부터 센다.
        cue = PageCue(done.marks.times).apply { start(spot.positionMs + 1) }
        listen()
        val (word, message) = when (done.kind) {
            Fix.Kind.MOVED -> "옮김" to R.string.fix_moved
            Fix.Kind.ADDED -> "더함" to R.string.fix_added
            Fix.Kind.REMOVED -> "지움" to R.string.fix_removed
        }
        Log.i(TAG, "넘김 고침: $title · $word · ${done.atMs / 1000}초")
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show()
        showFix()
    }

    /** 엉뚱한 책을 틀었을 때: 맞는 책을 고르고, 그때 보이던 표지를 그 책에 더한다. */
    private fun pickBook() {
        val wrong = reading ?: return
        val books = catalog?.books?.filter { it.key != Titles.key(wrong) } ?: return
        shot = null; wantShot = true
        val paused = session.state == ReaderSession.State.PLAYING
        if (paused) { session.onTap(); narrator.pause() }
        show()
        var shown = books
        val dialog = AppCompatDialog(this, R.style.Theme_Storybook)
        val pick = DialogPickBookBinding.inflate(layoutInflater)
        dialog.setContentView(pick.root)
        fun fill() {
            shown = books.matching(pick.search.text.toString())
            pick.books.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, shown.map { it.title })
        }
        pick.search.doAfterTextChanged { fill() }
        fill()
        val resume = {
            picking = null; wantShot = false
            if (paused) session.onTap()?.let(::run)
            show()
        }
        pick.cancel.setOnClickListener { dialog.cancel() }
        dialog.setOnCancelListener { resume() }
        pick.books.setOnItemClickListener { _, _, position, _ ->
            val book = shown[position]
            dialog.dismiss()
            confirmCover(wrong, book)
        }
        picking = dialog
        dialog.show()
        dialog.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
    }

    /** 고른 책에 방금 본 표지를 더할지 묻는다. 귀퉁이를 맞춰 자른 것을 더한다. */
    private fun confirmCover(wrong: String, book: Book) {
        val taken = shot
        wantShot = false
        if (taken == null) { switchTo(wrong, book); return }
        val crop = CropDialog(this, getString(R.string.fix_cover_ask, book.title), taken.whole,
            CropQuad.box(taken.whole.width, taken.whole.height, CoverShot.GUIDE.toDouble()))
        fun add(corners: List<Point>?) {
            val how = when { corners == null -> "네모 그대로"; crop.state.moved -> "손으로 맞춤"; else -> "배경 자름" }
            val picture = corners?.let { CoverShot.cut(taken.whole, it) } ?: taken.box
            library.keepShot(taken.whole, book.title, "다른 책 · $how", crop.auto, corners)
            crop.dismiss()
            switchTo(wrong, book)
            addCover(book.title, picture, how)
        }
        crop.ui.skip.setText(R.string.fix_cover_skip)
        crop.ui.asIs.setText(R.string.crop_add_as_is)
        crop.ui.cut.setText(R.string.crop_add)
        crop.ui.skip.setOnClickListener {
            library.keepShot(taken.whole, book.title, "다른 책 · 더하지 않음", crop.auto, null)
            crop.dismiss()
            switchTo(wrong, book)
        }
        crop.ui.asIs.setOnClickListener { add(null) }
        crop.ui.cut.setOnClickListener { add(crop.state.corners) }
        crop.setOnCancelListener { switchTo(wrong, book) }
        picking = crop
        crop.show()
        crop.detect()
    }

    private fun switchTo(wrong: String, book: Book) {
        picking = null
        Log.i(TAG, "다른 책이라고 고침: $wrong → ${book.title}")
        // 잘못 튼 책의 읽던 곳은 남기지 않는다.
        places.finished(wrong); library.places = places.places
        val wasFixing = fixing
        reading = null
        run(session.correct(book.title))
        fixing = wasFixing && reading != null
        show()
    }

    private fun addCover(title: String, picture: Bitmap, how: String) {
        thread(name = "add-cover") {
            val saved = try { library.covers.add(title, CoverShot.jpeg(picture)) != null } catch (e: Exception) { Log.w(TAG, "표지를 더하지 못함", e); false }
            Log.i(TAG, "표지 등록: $title · ${if (saved) "됨" else "흐림"} · $how")
            val fresh = if (saved) library.covers.matcher() else null
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                if (fresh == null) Toast.makeText(this, R.string.cover_too_plain, Toast.LENGTH_LONG).show()
                else { matcher = fresh; show() }
            }
        }
    }

    private fun show() {
        showFix()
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
            matcher != null && (matcher?.size == 0 || catalog?.books.isNullOrEmpty()) -> getString(R.string.need_setup_swipe)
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
}
