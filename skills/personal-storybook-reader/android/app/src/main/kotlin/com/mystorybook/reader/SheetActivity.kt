package com.mystorybook.reader

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.util.Log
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
import org.opencv.android.OpenCVLoader
import org.opencv.imgcodecs.Imgcodecs
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.PendingCovers
import com.mystorybook.reader.core.SheetPhotos
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivitySheetBinding
import java.io.File
import java.util.concurrent.Executors
import kotlin.math.max

/**
 * 기다리는 표지를 다루는 일(담기·등록·버리기·집 PC 이름 적용)은 모두 이 한 줄로 세운다.
 * 어른 화면과 이 화면이 함께 쓰므로, 따로 돌면 같은 표지를 동시에 건드릴 수 있다.
 */
val pendingWorker = Executors.newSingleThreadExecutor { Thread(it, "pending-covers") }

private var pending: PendingCovers? = null

/** 앱에 하나만. [pendingWorker] 안에서 부른다. */
fun Context.pendingCovers(): PendingCovers = pending ?: PendingCovers(File(applicationContext.filesDir, "pending")).also { pending = it }

/** 원본 여러 권 사진을 저장하고, 이미 담긴 표지에 이름을 붙인다. */
class SheetActivity : AppCompatActivity() {
    private enum class Step { SHOOT, NAME }

    private lateinit var ui: ActivitySheetBinding
    private lateinit var library: Library
    private var step = Step.SHOOT
    private var busy = false
    private var provider: ProcessCameraProvider? = null
    private var preview: Preview? = null
    private var capture: ImageCapture? = null

    private var catalog: Catalog? = null
    private var current: PendingCovers.Pending? = null
    private var currentKnown: String? = null
    private var todo = emptyList<Book>()
    private var shown = emptyList<Book>()
    private lateinit var search: SearchBox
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
        ui.deleteLast.setOnClickListener { deleteLast() }
        ui.search.doAfterTextChanged { filter() }
        // 찾는 동안에는 표지 사진을 작게 줄인다(무슨 책인지는 계속 보이게).
        search = SearchBox(ui.search, ui.searchClose, ui.naming) { ui.cover.shrinkWhile(it, 3f) }
        ui.books.setOnItemClickListener { _, _, position, _ -> if (!busy) register(shown[position].title) }
        ui.addToKnown.setOnClickListener { currentKnown?.let(::register) }
        ui.later.setOnClickListener { current?.let { later += it.id }; nameNext() }
        ui.drop.setOnClickListener { askDrop() }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                when {
                    busy -> Toast.makeText(this@SheetActivity, R.string.sheet_wait, Toast.LENGTH_SHORT).show()
                    search.searching -> search.stop()
                    else -> finish()
                }
            }
        })

        val naming = state?.getBoolean(STATE_NAMING) ?: intent.getBooleanExtra(EXTRA_NAMING, false)
        if (naming) nameNext() else openCamera()
    }

    override fun onSaveInstanceState(state: Bundle) {
        super.onSaveInstanceState(state)
        state.putBoolean(STATE_NAMING, step == Step.NAME)
    }

    private fun setBusy(value: Boolean) {
        busy = value
        ui.busy.visibility = if (value) View.VISIBLE else View.GONE
        listOf(ui.deleteLast, ui.addToKnown, ui.later, ui.drop, ui.books).forEach { it.isEnabled = !value }
        ui.take.isEnabled = !value && capture != null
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

    private fun take() {
        val still = capture ?: return
        if (busy) return
        setBusy(true)
        ui.shootHint.setText(R.string.sheet_guide)
        still.takePicture(pendingWorker, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) {
                val result = try { image.use {
                    val buffer = it.planes[0].buffer
                    buffer.rewind()
                    val bytes = ByteArray(buffer.remaining()).also(buffer::get)
                    val file = SheetPhotos(File(filesDir, "sheets")).save(bytes, System.currentTimeMillis(), it.imageInfo.rotationDegrees)
                    file to bytes.size
                } } catch (e: Exception) { Log.e(TAG, "사진 저장 실패", e); null }
                catch (e: OutOfMemoryError) { Log.e(TAG, "사진 저장: 메모리 부족", e); null }
                runOnUiThread {
                    if (isDestroyed) return@runOnUiThread
                    setBusy(false)
                    if (result == null) failed()() else {
                        val store = SheetPhotos(File(filesDir, "sheets"))
                        lastPhoto = result.first
                        ui.deleteLast.visibility = View.VISIBLE
                        ui.shootHint.text = getString(R.string.sheet_saved_original, store.count())
                        Log.i(TAG, "사진 저장: ${result.first.name} · ${result.second}B · 모두 ${store.count()}장")
                    }
                }
            }
            override fun onError(e: ImageCaptureException) {
                Log.e(TAG, "사진을 찍지 못함", e)
                runOnUiThread { if (!isDestroyed) { setBusy(false); failed()() } }
            }
        })
    }

    private var lastPhoto: File? = null
    private fun deleteLast() {
        val file = lastPhoto ?: return
        if (busy) return
        setBusy(true)
        pendingWorker.execute {
            val deleted = try { SheetPhotos(File(filesDir, "sheets")).delete(file.name) } catch (_: Exception) { false }
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                setBusy(false)
                if (deleted) {
                    lastPhoto = null
                    ui.deleteLast.visibility = View.GONE
                    ui.shootHint.text = getString(R.string.sheet_saved_original, SheetPhotos(File(filesDir, "sheets")).count())
                } else failed()()
            }
        }
    }

    private fun goName() {
        step = Step.NAME
        ui.shooting.visibility = View.GONE
        ui.naming.visibility = View.VISIBLE
        closeCamera()
        keyboard().hideSoftInputFromWindow(ui.search.windowToken, 0)
    }

    private fun closeCamera() {
        val view = preview; val still = capture
        if (view != null && still != null) provider?.unbind(view, still)
        preview = null; capture = null
    }

    private fun nameNext() {
        current = null; currentKnown = null
        ui.cover.setImageDrawable(null)
        ui.addToKnown.visibility = View.GONE
        ui.nameHint.text = ""
        search.stop()
        todo = emptyList(); filter()
        goName()
        work {
            val all = pendingCovers().list()
            val rest = all.filter { it.id !in later }
            val item = rest.firstOrNull()
            if (item == null) {
                val after: () -> Unit = {
                    finish()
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
        search.stop()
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
