package com.mystorybook.reader

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PointF
import android.os.Bundle
import android.os.SystemClock
import android.util.AttributeSet
import android.util.Log
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.widget.ArrayAdapter
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.AspectRatio
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverMatcher
import com.mystorybook.reader.core.PendingCovers
import com.mystorybook.reader.core.SheetSplitter
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivitySheetBinding
import org.opencv.android.OpenCVLoader
import org.opencv.android.Utils
import org.opencv.core.Core
import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.core.MatOfInt
import org.opencv.core.Size
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import java.io.File
import java.util.concurrent.Executors
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * 기다리는 표지를 다루는 일(담기·등록·버리기·집 PC 이름 적용)은 모두 이 한 줄로 세운다.
 * 어른 화면과 이 화면이 함께 쓰므로, 따로 돌면 같은 표지를 동시에 건드릴 수 있다.
 */
val pendingWorker = Executors.newSingleThreadExecutor { Thread(it, "pending-covers") }

private var pending: PendingCovers? = null

/** 앱에 하나만. [pendingWorker] 안에서 부른다. */
fun Context.pendingCovers(): PendingCovers = pending ?: PendingCovers(File(applicationContext.filesDir, "pending")).also { pending = it }

/** 한 장에서 잘라 낸 표지 하나. [known] 은 이미 등록된 책이면 그 제목. */
class Found(val corners: List<PointF>, val jpeg: ByteArray, val known: String?) {
    var picked = known == null
}

/**
 * 여러 권을 펼쳐 놓고 한 장에 찍어 표지를 담고, 담은 표지에 이름을 붙인다.
 * 큰 사진은 파일로 남기지 않는다. 메모리에서 표지만 잘라 내고 바로 버린다.
 */
class SheetActivity : AppCompatActivity() {
    private enum class Step { SHOOT, CHECK, SAVED, NAME }

    private lateinit var ui: ActivitySheetBinding
    private lateinit var library: Library
    private var step = Step.SHOOT
    private var busy = false
    private var provider: ProcessCameraProvider? = null
    private var preview: Preview? = null
    private var capture: ImageCapture? = null
    private var found = emptyList<Found>()

    private var catalog: Catalog? = null
    private var current: PendingCovers.Pending? = null
    private var currentKnown: String? = null
    private var todo = emptyList<Book>()
    private var shown = emptyList<Book>()
    /** [나중에] 를 누른 것. 이번에는 다시 보이지 않는다. */
    private val later = HashSet<String>()

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
        ui = ActivitySheetBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        @Suppress("DEPRECATION") window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        ui.preview.scaleType = PreviewView.ScaleType.FIT_CENTER

        ui.take.setOnClickListener { take() }
        ui.retake.setOnClickListener { shoot() }
        ui.keep.setOnClickListener { keep() }
        ui.photo.onTap = { index -> if (!busy) toggle(index) }
        ui.more.setOnClickListener { shoot() }
        ui.startNaming.setOnClickListener { later.clear(); nameNext() }
        ui.done.setOnClickListener { finish() }
        ui.search.doAfterTextChanged { filter() }
        ui.books.setOnItemClickListener { _, _, position, _ -> if (!busy) register(shown[position].title) }
        ui.addToKnown.setOnClickListener { currentKnown?.let(::register) }
        ui.later.setOnClickListener { current?.let { later += it.id }; nameNext() }
        ui.drop.setOnClickListener { askDrop() }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (busy) Toast.makeText(this@SheetActivity, R.string.sheet_wait, Toast.LENGTH_SHORT).show()
                else if (step == Step.CHECK) shoot() else finish()
            }
        })

        val naming = state?.getBoolean(STATE_NAMING) ?: intent.getBooleanExtra(EXTRA_NAMING, false)
        if (naming) nameNext() else shoot()
    }

    override fun onSaveInstanceState(state: Bundle) {
        super.onSaveInstanceState(state)
        state.putBoolean(STATE_NAMING, step == Step.NAME)
    }

    private fun go(next: Step) {
        step = next
        ui.shooting.visibility = if (next == Step.SHOOT) View.VISIBLE else View.GONE
        ui.checking.visibility = if (next == Step.CHECK) View.VISIBLE else View.GONE
        ui.saved.visibility = if (next == Step.SAVED) View.VISIBLE else View.GONE
        ui.naming.visibility = if (next == Step.NAME) View.VISIBLE else View.GONE
        if (next != Step.NAME) keyboard().hideSoftInputFromWindow(ui.search.windowToken, 0)
        if (next != Step.SHOOT) closeCamera()
    }

    private fun setBusy(value: Boolean) {
        busy = value
        ui.busy.visibility = if (value) View.VISIBLE else View.GONE
        listOf(ui.retake, ui.more, ui.startNaming, ui.done, ui.addToKnown, ui.later, ui.drop, ui.books)
            .forEach { it.isEnabled = !value }
        ui.take.isEnabled = !value && capture != null
        ui.keep.isEnabled = !value && found.any { it.picked }
    }

    /** [job] 은 화면 밖에서 돌고, 돌려준 것은 화면에서 돈다. 도는 동안 단추를 막는다. */
    private fun work(job: () -> () -> Unit) {
        setBusy(true)
        pendingWorker.execute {
            val after = try { job() } catch (e: Exception) {
                Log.e(TAG, "여러 권 찍기 실패", e); failed()
            } catch (e: OutOfMemoryError) {
                Log.e(TAG, "여러 권 찍기: 메모리 부족", e); failed()
            }
            runOnUiThread { if (!isDestroyed) { setBusy(false); after() } }
        }
    }

    private fun failed(): () -> Unit = { Toast.makeText(this, R.string.sheet_failed, Toast.LENGTH_LONG).show() }

    // ---- 찍기 ----

    private fun shoot() {
        found = emptyList()
        ui.photo.show(null, found)
        ui.shootHint.setText(R.string.sheet_guide)
        go(Step.SHOOT)
        setBusy(false)
        openCamera()
    }

    private fun openCamera() {
        if (capture != null) return
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            if (isDestroyed || step != Step.SHOOT || capture != null) return@addListener
            try {
                val cameras = future.get().also { provider = it }
                val ratio = AspectRatioStrategy(AspectRatio.RATIO_4_3, AspectRatioStrategy.FALLBACK_RULE_AUTO)
                val view = Preview.Builder()
                    .setResolutionSelector(ResolutionSelector.Builder().setAspectRatioStrategy(ratio).build())
                    .build().also { it.surfaceProvider = ui.preview.surfaceProvider }
                val still = ImageCapture.Builder()
                    .setResolutionSelector(
                        ResolutionSelector.Builder().setAspectRatioStrategy(ratio)
                            .setResolutionStrategy(ResolutionStrategy.HIGHEST_AVAILABLE_STRATEGY).build()
                    )
                    .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
                    .build()
                cameras.unbindAll()
                cameras.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, view, still)
                preview = view; capture = still
                ui.take.isEnabled = !busy
            } catch (e: Exception) {
                Log.e(TAG, "카메라를 열지 못함", e)
                ui.shootHint.setText(R.string.sheet_no_camera)
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun closeCamera() {
        val view = preview; val still = capture
        if (view != null && still != null) provider?.unbind(view, still)
        preview = null; capture = null
    }

    private fun take() {
        val still = capture ?: return
        if (busy) return
        setBusy(true)
        val started = SystemClock.elapsedRealtime()
        still.takePicture(pendingWorker, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) {
                val result = try {
                    split(image, started)
                } catch (e: Exception) {
                    Log.e(TAG, "한 장 처리 실패", e); null
                } catch (e: OutOfMemoryError) {
                    Log.e(TAG, "한 장 처리: 메모리 부족", e); null
                }
                runOnUiThread {
                    if (isDestroyed) return@runOnUiThread
                    setBusy(false)
                    if (result == null) failed()() else showFound(result.first, result.second)
                }
            }

            override fun onError(e: ImageCaptureException) {
                Log.e(TAG, "사진을 찍지 못함", e)
                runOnUiThread { if (!isDestroyed) { setBusy(false); failed()() } }
            }
        })
    }

    /** 화면 밖에서: 바로 세우고, 표지를 찾아 자르고, 이미 있는 책인지 본다. */
    private fun split(image: ImageProxy, started: Long): Pair<Bitmap, List<Found>> {
        val photo = upright(image)
        try {
            val quads = SheetSplitter.find(photo)
            val scale = minOf(1.0, SHOW_SIDE.toDouble() / max(photo.cols(), photo.rows()))
            val matcher = if (quads.isEmpty()) null else library.covers.matcher()
            val covers = quads.map { quad ->
                val cut = SheetSplitter.cut(photo, quad)
                try {
                    Found(
                        quad.corners.map { PointF((it.x * scale).toFloat(), (it.y * scale).toFloat()) },
                        jpegOf(cut),
                        matcher?.let { knownTitle(it, cut) },
                    )
                } finally { cut.release() }
            }
            Log.i(TAG, "한 장 찍음: 표지 ${covers.size}개 · ${SystemClock.elapsedRealtime() - started}ms")
            return bitmapOf(photo, scale) to covers
        } finally { photo.release() }
    }

    /** 방향은 `rotationDegrees` 하나만 따른다. EXIF 까지 따르면 두 번 돌 수 있다. */
    private fun upright(image: ImageProxy): Mat {
        val (degrees, bytes) = image.use {
            val buffer = it.planes[0].buffer
            buffer.rewind()
            it.imageInfo.rotationDegrees to ByteArray(buffer.remaining()).also { out -> buffer.get(out) }
        }
        val raw = MatOfByte(*bytes)
        val photo = Imgcodecs.imdecode(raw, Imgcodecs.IMREAD_COLOR or Imgcodecs.IMREAD_IGNORE_ORIENTATION)
        raw.release()
        check(!photo.empty()) { "사진을 읽지 못함" }
        val turn = when (degrees) {
            90 -> Core.ROTATE_90_CLOCKWISE
            180 -> Core.ROTATE_180
            270 -> Core.ROTATE_90_COUNTERCLOCKWISE
            else -> return photo
        }
        val turned = Mat()
        Core.rotate(photo, turned, turn)
        photo.release()
        return turned
    }

    private fun jpegOf(cover: Mat): ByteArray {
        val out = MatOfByte(); val quality = MatOfInt(Imgcodecs.IMWRITE_JPEG_QUALITY, 92)
        try {
            check(Imgcodecs.imencode(".jpg", cover, out, quality)) { "표지를 저장할 모양으로 바꾸지 못함" }
            return out.toArray()
        } finally { out.release(); quality.release() }
    }

    private fun knownTitle(matcher: CoverMatcher, cover: Mat): String? {
        val gray = Mat()
        try {
            Imgproc.cvtColor(cover, gray, Imgproc.COLOR_BGR2GRAY)
            return matcher.identify(gray).title
        } finally { gray.release() }
    }

    /** 화면에 보일 만큼만 줄여서 만든다. */
    private fun bitmapOf(photo: Mat, scale: Double): Bitmap {
        val small = Mat(); val rgba = Mat()
        try {
            Imgproc.resize(photo, small, Size((photo.cols() * scale).roundToInt().toDouble(), (photo.rows() * scale).roundToInt().toDouble()), 0.0, 0.0, Imgproc.INTER_AREA)
            Imgproc.cvtColor(small, rgba, Imgproc.COLOR_BGR2RGBA)
            return Bitmap.createBitmap(rgba.cols(), rgba.rows(), Bitmap.Config.ARGB_8888).also { Utils.matToBitmap(rgba, it) }
        } finally { small.release(); rgba.release() }
    }

    // ---- 확인하고 담기 ----

    private fun showFound(photo: Bitmap, covers: List<Found>) {
        found = covers
        go(Step.CHECK)
        ui.photo.show(photo, covers)
        showPicked()
    }

    private fun toggle(index: Int) {
        found[index].picked = !found[index].picked
        ui.photo.invalidate()
        showPicked()
    }

    private fun showPicked() {
        val count = found.count { it.picked }
        ui.checkHint.text = if (found.isEmpty()) getString(R.string.sheet_nothing_found) else {
            val known = found.mapIndexedNotNull { i, cover -> cover.known?.let { getString(R.string.sheet_known_line, i + 1, it) } }
            (listOf(getString(R.string.sheet_tap_to_drop)) + known).joinToString("\n")
        }
        ui.keep.visibility = if (found.isEmpty()) View.GONE else View.VISIBLE
        ui.keep.text = getString(R.string.sheet_keep, count)
        ui.keep.isEnabled = !busy && count > 0
    }

    private fun keep() {
        if (busy) return
        val covers = found.filter { it.picked }
        work {
            val store = pendingCovers()
            var added = 0
            try {
                covers.forEach { store.add(it.jpeg); added++ }
            } catch (e: Exception) { Log.e(TAG, "표지를 담지 못함", e) }
            Log.i(TAG, "담음: ${added}장")
            val waiting = store.list().size
            val after: () -> Unit = {
                if (added < covers.size) failed()()
                found = emptyList()
                ui.photo.show(null, found)
                showSaved(getString(R.string.sheet_kept, added, waiting), waiting)
            }
            after
        }
    }

    private fun showSaved(message: String, waiting: Int) {
        ui.savedText.text = message
        ui.startNaming.visibility = if (waiting > 0) View.VISIBLE else View.GONE
        go(Step.SAVED)
    }

    // ---- 이름 붙이기 ----

    /** [나중에] 하지 않은 것 가운데 가장 먼저 찍은 것을 보인다. */
    private fun nameNext() {
        current = null; currentKnown = null
        ui.cover.setImageDrawable(null)
        ui.addToKnown.visibility = View.GONE
        ui.nameHint.text = ""
        ui.search.text.clear()
        todo = emptyList(); filter()
        go(Step.NAME)
        work {
            val all = pendingCovers().list()
            val rest = all.filter { it.id !in later }
            val item = rest.firstOrNull()
            if (item == null) {
                val after: () -> Unit = {
                    showSaved(if (all.isEmpty()) getString(R.string.sheet_all_named) else getString(R.string.sheet_waiting, all.size), all.size)
                }
                after
            } else {
                val photo = decode(item.photo)
                val gray = Imgcodecs.imread(item.photo.path, Imgcodecs.IMREAD_GRAYSCALE)
                val known = if (gray.empty()) null else library.covers.matcher().identify(gray).title
                gray.release()
                val books = todoBooks()
                val after: () -> Unit = {
                    current = item; currentKnown = known; todo = books
                    ui.cover.setImageBitmap(photo)
                    ui.left.text = getString(R.string.sheet_left, rest.size)
                    if (known != null) {
                        ui.nameHint.text = getString(R.string.sheet_known, known)
                        ui.addToKnown.text = getString(R.string.sheet_add_to_known, known)
                        ui.addToKnown.visibility = View.VISIBLE
                    }
                    filter()
                }
                after
            }
        }
    }

    private fun decode(file: File): Bitmap? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.path, bounds)
        var sample = 1
        while (max(bounds.outWidth, bounds.outHeight) / sample > SHOW_SIDE) sample *= 2
        return BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
    }

    /** 화면 밖에서 부른다. */
    private fun todoBooks(): List<Book> = (catalog ?: library.catalog().also { catalog = it })
        ?.shelf(library.covers.covers().map { it.title }, notBooks().titles())?.todo.orEmpty()

    private fun filter() {
        shown = todo.matching(ui.search.text.toString())
        ui.books.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, shown.map { it.title })
        ui.nothing.visibility = if (shown.isEmpty() && current != null) View.VISIBLE else View.GONE
        ui.nothing.setText(if (todo.isEmpty()) R.string.all_registered else R.string.no_match)
    }

    private fun register(title: String) {
        val item = current ?: return
        if (busy) return
        keyboard().hideSoftInputFromWindow(ui.search.windowToken, 0)
        work {
            val saved = pendingCovers().register(item.id, title, library.covers)
            Log.i(TAG, "이름 붙임: $title · ${if (saved) "됨" else "흐림"}")
            val after: () -> Unit = {
                if (saved) {
                    Toast.makeText(this, getString(R.string.sheet_named, title), Toast.LENGTH_SHORT).show()
                    nameNext()
                } else {
                    ui.nameHint.setText(R.string.sheet_too_plain)
                }
            }
            after
        }
    }

    private fun askDrop() {
        val item = current ?: return
        AlertDialog.Builder(this).setMessage(R.string.sheet_drop_ask)
            .setPositiveButton(R.string.sheet_drop) { _, _ ->
                work {
                    pendingCovers().drop(item.id)
                    val after: () -> Unit = { nameNext() }
                    after
                }
            }
            .setNegativeButton(R.string.cancel, null).show()
    }

    private fun keyboard() = getSystemService(InputMethodManager::class.java)

    companion object {
        const val EXTRA_NAMING = "naming"
        private const val STATE_NAMING = "naming"
        private const val SHOW_SIDE = 1600
    }
}

/** 찍은 사진 위에 찾은 표지의 네모와 번호를 그린다. 네모를 누르면 [onTap] 에 몇 번째인지 알린다. */
class SheetPhotoView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    var onTap: (Int) -> Unit = {}
    private var photo: Bitmap? = null
    private var covers = emptyList<Found>()
    private var scale = 1f
    private var left0 = 0f
    private var top0 = 0f

    private val density = resources.displayMetrics.density
    private val image = Paint(Paint.FILTER_BITMAP_FLAG)
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 4 * density }
    private val dot = Paint(Paint.ANTI_ALIAS_FLAG)
    private val number = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = 0xFFFFFFFF.toInt(); textSize = 20 * density; textAlign = Paint.Align.CENTER; isFakeBoldText = true
    }
    private val dashes = DashPathEffect(floatArrayOf(10 * density, 8 * density), 0f)

    fun show(bitmap: Bitmap?, found: List<Found>) { photo = bitmap; covers = found; invalidate() }

    override fun onDraw(canvas: Canvas) {
        val bitmap = photo ?: return
        scale = minOf(width.toFloat() / bitmap.width, height.toFloat() / bitmap.height)
        left0 = (width - bitmap.width * scale) / 2
        top0 = (height - bitmap.height * scale) / 2
        canvas.save()
        canvas.translate(left0, top0)
        canvas.scale(scale, scale)
        canvas.drawBitmap(bitmap, 0f, 0f, image)
        canvas.restore()
        covers.forEachIndexed { index, cover ->
            val points = cover.corners.map { PointF(left0 + it.x * scale, top0 + it.y * scale) }
            val path = Path().apply {
                moveTo(points[0].x, points[0].y)
                points.drop(1).forEach { lineTo(it.x, it.y) }
                close()
            }
            val color = if (cover.picked) ContextCompat.getColor(context, R.color.accent) else 0xFF777777.toInt()
            line.color = color; dot.color = color
            line.pathEffect = if (cover.picked) null else dashes
            canvas.drawPath(path, line)
            val x = points.map { it.x }.average().toFloat()
            val y = points.map { it.y }.average().toFloat()
            canvas.drawCircle(x, y, 18 * density, dot)
            canvas.drawText("${index + 1}", x, y - (number.ascent() + number.descent()) / 2, number)
        }
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_DOWN) return true
        if (event.actionMasked != MotionEvent.ACTION_UP) return super.onTouchEvent(event)
        val x = (event.x - left0) / scale
        val y = (event.y - top0) / scale
        val index = covers.indexOfFirst { inside(x, y, it.corners) }
        if (index >= 0) { performClick(); onTap(index) }
        return true
    }

    override fun performClick(): Boolean { super.performClick(); return true }

    /** 점에서 오른쪽으로 그은 선이 변을 홀수 번 지나면 안쪽. */
    private fun inside(x: Float, y: Float, corners: List<PointF>): Boolean {
        var result = false
        var previous = corners.last()
        for (corner in corners) {
            if ((corner.y > y) != (previous.y > y) &&
                x < (previous.x - corner.x) * (y - corner.y) / (previous.y - corner.y) + corner.x
            ) result = !result
            previous = corner
        }
        return result
    }
}
