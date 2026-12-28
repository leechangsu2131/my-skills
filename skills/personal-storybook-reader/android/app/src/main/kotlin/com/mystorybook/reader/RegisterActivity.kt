package com.mystorybook.reader

import android.graphics.Bitmap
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
import com.mystorybook.reader.core.Shelf
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivityRegisterBinding
import org.opencv.android.OpenCVLoader
import kotlin.concurrent.thread
import kotlin.math.min

/**
 * 표지 한 장 찍기. 뒤의 바닥을 잘라 내고 쓴다 — 뒤에 보이는 방까지 등록하면 다른 책을 들어도 같은 방이라 이 책으로 잘못 안다.
 * 잘못 잘렸으면 사진을 눌러 네모 안 그대로로 바꾼다.
 * 읽을 때와 같은 카메라로 찍는다. 저장하면 목록으로 돌아가지 않고 여기서 다음 책을 고른다.
 */
class RegisterActivity : AppCompatActivity() {
    private lateinit var ui: ActivityRegisterBinding
    private lateinit var library: Library
    private lateinit var title: String
    private var camera: CameraFeed? = null
    @Volatile private var wanted = false
    private var taken: CoverShot? = null
    private var chosen: Bitmap? = null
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
        ui.take.setOnClickListener { ui.take.isEnabled = false; ui.hint.setText(R.string.cutting); wanted = true }
        ui.shot.setOnClickListener { swapShot() }
        ui.retake.setOnClickListener { showShot(null) }
        ui.use.setOnClickListener { save() }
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
        taken = shot
        chosen = shot?.best
        val bitmap = chosen
        ui.shot.setImageBitmap(bitmap)
        ui.take.isEnabled = true
        ui.shot.visibility = if (bitmap == null) View.GONE else View.VISIBLE
        ui.confirm.visibility = ui.shot.visibility
        ui.take.visibility = if (bitmap == null) View.VISIBLE else View.GONE
        ui.hint.setText(when { shot == null -> R.string.fit_cover; shot.cover == null -> R.string.not_cut; else -> R.string.cut_done })
    }

    /** 잘라 낸 것 ↔ 네모 안 그대로. */
    private fun swapShot() {
        val shot = taken ?: return
        if (shot.cover == null || !ui.use.isEnabled) return
        val whole = chosen !== shot.box
        chosen = if (whole) shot.box else shot.cover
        ui.shot.setImageBitmap(chosen)
        ui.hint.setText(if (whole) R.string.cut_undone else R.string.cut_done)
    }

    private fun save() {
        val picture = chosen ?: return
        val how = if (picture === taken?.cover) "배경 자름" else "네모 그대로"
        val saving = title
        ui.use.isEnabled = false
        ui.retake.isEnabled = false
        thread(name = "register") {
            val saved = library.covers.add(saving, CoverShot.jpeg(picture)) != null
            Log.i(TAG, "표지 등록: $saving · ${if (saved) "됨" else "흐림"} · $how")
            val shelf = if (!saved) null else (catalog ?: library.catalog().also { catalog = it })
                ?.shelf(library.covers.covers().map { it.title }, notBooks().titles())
            runOnUiThread {
                ui.use.isEnabled = true
                ui.retake.isEnabled = true
                if (!saved) { showShot(null); ui.hint.setText(R.string.cover_too_plain); return@runOnUiThread }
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
        showShot(null)
        ui.next.visibility = View.GONE
        ui.shooting.visibility = View.VISIBLE
    }

    private fun keyboard() = getSystemService(InputMethodManager::class.java)
}
