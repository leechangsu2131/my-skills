package com.mystorybook.reader

import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.widget.ArrayAdapter
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CropQuad
import com.mystorybook.reader.core.Shelf
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivityRegisterBinding
import org.opencv.android.OpenCVLoader
import org.opencv.core.Point
import kotlin.concurrent.thread
import kotlin.math.min

/**
 * 표지 한 장 찍기. 찍은 사진에 귀퉁이 점을 띄워([CropDialog]) 뒤의 바닥을 잘라 내고 쓴다 — 뒤에 보이는 방까지 등록하면
 * 다른 책을 들어도 같은 방이라 이 책으로 잘못 안다. 안 자른 사진은 [그대로 저장] 을 눌렀을 때만 남는다.
 * 읽을 때와 같은 카메라로 찍는다. 저장하면 목록으로 돌아가지 않고 여기서 다음 책을 고른다.
 */
class RegisterActivity : AppCompatActivity() {
    private lateinit var ui: ActivityRegisterBinding
    private lateinit var library: Library
    private lateinit var title: String
    private var camera: CameraFeed? = null
    @Volatile private var wanted = false
    /** 찍은 사진의 귀퉁이를 맞추는 화면. */
    private var editor: CropDialog? = null
    private var catalog: Catalog? = null
    private var todo = emptyList<Book>()
    private var shown = emptyList<Book>()

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
        ui = ActivityRegisterBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        title = state?.getString("title") ?: intent.getStringExtra("title").orEmpty()
        // 다음 책을 고르던 중에 앱이 꺼졌다 다시 켜지면 목록으로 간다.
        if (state?.getBoolean("choosing") == true) { setResult(RESULT_OK); finish(); return }
        @Suppress("DEPRECATION") window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        ui.title.text = title
        ui.preview.addOnLayoutChangeListener { v, l, t, r, b, _, _, _, _ -> v.post { placeGuide(r - l, b - t) } }
        ui.take.setOnClickListener { ui.take.isEnabled = false; ui.hint.setText(R.string.taking); wanted = true }
        ui.nextSearch.doAfterTextChanged { filter() }
        ui.nextBooks.setOnItemClickListener { _, _, position, _ -> pick(shown[position]) }
        ui.backToList.setOnClickListener { finish() }
    }

    override fun onSaveInstanceState(state: Bundle) {
        super.onSaveInstanceState(state)
        state.putString("title", title)
        state.putBoolean("choosing", ui.next.visibility == View.VISIBLE)
    }

    override fun onStart() {
        super.onStart()
        camera = CameraFeed(this, ui.preview, ::onFrame).also { it.start(library.frontCamera) { e -> Log.e(TAG, "카메라를 열지 못함", e) } }
    }

    override fun onStop() { super.onStop(); camera?.stop(); camera = null }

    override fun onDestroy() { editor?.dismiss(); super.onDestroy() }

    /** 카메라 그림은 3:4 로 가운데에 놓인다. 그 안에서 [CoverShot.GUIDE] 만큼이 네모. */
    private fun placeGuide(width: Int, height: Int) {
        val imageWidth = min(width.toFloat(), height * 3f / 4)
        val w = (imageWidth * CoverShot.GUIDE).toInt(); val h = (imageWidth * 4 / 3 * CoverShot.GUIDE).toInt()
        val params = ui.guide.layoutParams
        if (params.width == w && params.height == h) return
        params.width = w; params.height = h
        ui.guide.layoutParams = params
    }

    private fun onFrame(frame: Frame) {
        if (!wanted) return
        wanted = false
        val shot = try { CoverShot.of(frame) } catch (e: Exception) { Log.e(TAG, "사진을 만들지 못함", e); null }
        runOnUiThread { showShot(shot) }   // null 이면 다시 찍게 돌아간다
    }

    private fun showShot(shot: CoverShot?) {
        ui.take.isEnabled = true
        ui.hint.setText(R.string.fit_cover)
        if (shot == null || isFinishing || isDestroyed) return
        val crop = CropDialog(this, title, shot.whole, CropQuad.box(shot.whole.width, shot.whole.height, CoverShot.GUIDE.toDouble()))
        crop.ui.skip.setText(R.string.retake)
        crop.ui.asIs.setText(R.string.crop_save_as_is)
        crop.ui.cut.setText(R.string.crop_save)
        crop.ui.skip.setOnClickListener { library.keepShot(shot.whole, title, "다시 찍기", crop.auto, null); crop.dismiss() }
        crop.ui.asIs.setOnClickListener { save(shot, crop, null) }
        crop.ui.cut.setOnClickListener { save(shot, crop, crop.state.corners) }
        editor = crop
        crop.show()
        crop.detect()
    }

    /** [corners] 안을 펴서 저장한다. null 이면 화면의 네모 안 그대로. */
    private fun save(shot: CoverShot, crop: CropDialog, corners: List<Point>?) {
        val how = when { corners == null -> "네모 그대로"; crop.state.moved -> "손으로 맞춤"; else -> "배경 자름" }
        val saving = title
        val auto = crop.auto
        crop.busy = true
        thread(name = "register") {
            val picture = corners?.let { CoverShot.cut(shot.whole, it) } ?: shot.box
            val saved = library.covers.add(saving, CoverShot.jpeg(picture)) != null
            Log.i(TAG, "표지 등록: $saving · ${if (saved) "됨" else "흐림"} · $how")
            library.keepShot(shot.whole, saving, if (saved) how else "$how · 흐림", auto, corners)
            val shelf = if (!saved) null else (catalog ?: library.catalog().also { catalog = it })
                ?.shelf(library.covers.covers().map { it.title }, notBooks().titles())
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                crop.busy = false
                if (!saved) { crop.say(R.string.cover_too_plain); return@runOnUiThread }
                crop.dismiss(); editor = null
                setResult(RESULT_OK)
                Toast.makeText(this, R.string.cover_saved, Toast.LENGTH_SHORT).show()
                if (shelf == null) finish() else showNext(shelf)
            }
        }
    }

    /** 카메라는 켠 채로 그 위를 덮는다. 검색칸에 바로 칠 수 있게 글자판을 띄운다. */
    private fun showNext(shelf: Shelf) {
        wanted = false
        todo = shelf.todo
        ui.shooting.visibility = View.INVISIBLE
        ui.next.visibility = View.VISIBLE
        ui.progressText.text = getString(R.string.progress, shelf.done.size, shelf.total)
        ui.progress.max = shelf.total
        ui.progress.progress = shelf.done.size
        ui.nextSearch.text.clear()
        filter()
        if (todo.isEmpty()) return
        ui.nextSearch.requestFocus()
        ui.nextSearch.post { keyboard().showSoftInput(ui.nextSearch, InputMethodManager.SHOW_IMPLICIT) }
    }

    private fun filter() {
        shown = todo.matching(ui.nextSearch.text.toString())
        ui.nextBooks.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, shown.map { it.title })
        ui.nothing.visibility = if (shown.isEmpty()) View.VISIBLE else View.GONE
        ui.nothing.setText(if (todo.isEmpty()) R.string.all_registered else R.string.no_match)
    }

    private fun pick(book: Book) {
        keyboard().hideSoftInputFromWindow(ui.nextSearch.windowToken, 0)
        title = book.title
        ui.title.text = title
        ui.hint.setText(R.string.fit_cover)
        ui.next.visibility = View.GONE
        ui.shooting.visibility = View.VISIBLE
    }

    private fun keyboard() = getSystemService(InputMethodManager::class.java)
}
