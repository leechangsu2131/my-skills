package com.mystorybook.reader

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.WindowManager
import android.widget.ArrayAdapter
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.CaptureInbox
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivityReviewBinding
import org.opencv.android.OpenCVLoader
import java.io.File
import kotlin.math.max

/** 아이가 보여 준 모르는 책 사진을 모아 두는 곳. */
fun Context.captureInbox() = CaptureInbox(File(applicationContext.filesDir, "inbox"))

/**
 * 어른의 [새로 들어온 것]: 사진을 한 장씩 보며 맞아요·다른 책·새로 녹음·PC 에 맡기기·버리기.
 * 사진과 표지를 만지는 일은 모두 [pendingWorker] 한 줄로 한다.
 */
class ReviewActivity : AppCompatActivity() {
    private lateinit var ui: ActivityReviewBinding
    private lateinit var library: Library
    private var busy = false
    private var picking = false
    private var current: CaptureInbox.Item? = null
    /** [맞아요] 가 이을 제목. 자동으로 이은 표지가 남아 있을 때만 있다. */
    private var suggested: String? = null
    private var books = emptyList<Book>()
    private var shown = emptyList<Book>()
    /** [나중에] 를 누른 것. 이번에는 다시 보이지 않는다. */
    private val later = HashSet<String>()
    private lateinit var search: SearchBox

    /** [새로 녹음] 을 누르기 전에 있던 책. 돌아와서 새로 생긴 책을 안다. */
    private var recordingFor: String? = null
    private var keysBefore = emptySet<String>()

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
        ui = ActivityReviewBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        @Suppress("DEPRECATION") window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        state?.let {
            recordingFor = it.getString(STATE_RECORDING)
            keysBefore = it.getStringArrayList(STATE_KEYS).orEmpty().toSet()
            later += it.getStringArrayList(STATE_LATER).orEmpty()
        }

        ui.yes.setOnClickListener { suggested?.let(::link) }
        ui.other.setOnClickListener { showPicking(true) }
        ui.record.setOnClickListener { record() }
        ui.toPc.setOnClickListener { sendToPc() }
        ui.drop.setOnClickListener { askDrop() }
        ui.later.setOnClickListener { current?.let { later += it.id }; next() }
        ui.back.setOnClickListener { showPicking(false) }
        ui.search.doAfterTextChanged { filter() }
        // 찾는 동안에는 사진을 작게 줄이고 설명 글을 접는다.
        search = SearchBox(ui.search, ui.searchClose, ui.screen) { searching ->
            ui.photo.shrinkWhile(searching, 1f)
            ui.status.visibility = if (searching) View.GONE else View.VISIBLE
            ui.readText.visibility = ui.status.visibility
        }
        ui.books.setOnItemClickListener { _, _, position, _ -> if (!busy) link(shown[position].title) }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                when {
                    busy -> Toast.makeText(this@ReviewActivity, R.string.review_wait, Toast.LENGTH_SHORT).show()
                    picking -> showPicking(false)
                    else -> finish()
                }
            }
        })
    }

    override fun onStart() {
        super.onStart()
        val id = recordingFor
        if (id == null) next() else afterRecording(id)
    }

    override fun onSaveInstanceState(state: Bundle) {
        super.onSaveInstanceState(state)
        state.putString(STATE_RECORDING, recordingFor)
        state.putStringArrayList(STATE_KEYS, ArrayList(keysBefore))
        state.putStringArrayList(STATE_LATER, ArrayList(later))
    }

    private fun setBusy(value: Boolean) {
        busy = value
        ui.busy.visibility = if (value) View.VISIBLE else View.GONE
        listOf(ui.yes, ui.other, ui.record, ui.toPc, ui.drop, ui.later, ui.books).forEach { it.isEnabled = !value }
    }

    /** [job] 은 화면 밖에서 돌고, 돌려준 것은 화면에서 돈다. 도는 동안 단추를 막는다. */
    private fun work(job: () -> () -> Unit) {
        setBusy(true)
        pendingWorker.execute {
            val after = try { job() } catch (e: Exception) {
                Log.e(TAG, "새로 들어온 것: 하지 못함", e); failed()
            } catch (e: OutOfMemoryError) {
                Log.e(TAG, "새로 들어온 것: 메모리 부족", e); failed()
            }
            runOnUiThread { if (!isDestroyed) { setBusy(false); after() } }
        }
    }

    private fun failed(): () -> Unit = { Toast.makeText(this, R.string.review_failed, Toast.LENGTH_LONG).show() }

    private fun next() {
        current = null; suggested = null; books = emptyList()
        ui.photo.setImageDrawable(null)
        ui.status.text = ""; ui.readText.text = ""; ui.left.text = ""
        ui.yes.visibility = View.GONE
        showPicking(false)
        work {
            val rest = captureInbox().list().filter { it.id !in later }
            val item = rest.firstOrNull()
            if (item == null) {
                val done: () -> Unit = { finish() }
                done
            } else {
                val photo = decode(item.photo)
                // 어른 화면에서 표지를 지우거나 옮겼을 수 있으니, 적힌 제목이 아니라 지금 표지를 본다.
                val cover = library.covers.coverById(item.id)
                val catalog = library.catalog()
                val shelf = catalog?.shelf(library.covers.covers().map { it.title }, notBooks().titles())
                val all = shelf?.let { (it.todo + it.done).sortedBy { book -> book.key } }.orEmpty()
                val show: () -> Unit = {
                    current = item; books = all; suggested = cover?.title
                    ui.photo.setImageBitmap(photo)
                    ui.left.text = getString(R.string.review_left, rest.size)
                    ui.status.text = when {
                        cover != null -> getString(if (item.status == CaptureInbox.Status.AUTO) R.string.review_auto else R.string.review_has_cover, cover.title)
                        item.status == CaptureInbox.Status.AUTO -> getString(R.string.review_cover_gone, item.title.orEmpty())
                        else -> getString(R.string.review_unknown)
                    }
                    ui.readText.text = if (item.readText.isEmpty()) "" else getString(R.string.review_read_text, item.readText)
                    ui.yes.visibility = if (cover != null) View.VISIBLE else View.GONE
                    filter()
                }
                show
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

    private fun showPicking(value: Boolean) {
        picking = value
        ui.picking.visibility = if (value) View.VISIBLE else View.GONE
        ui.actions.visibility = if (value) View.GONE else View.VISIBLE
        ui.searchRow.visibility = if (value) View.VISIBLE else View.GONE
        search.stop()
        filter()
    }

    private fun filter() {
        shown = books.matching(ui.search.text.toString())
        ui.books.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, shown.map { it.title })
        ui.nothing.visibility = if (shown.isEmpty()) View.VISIBLE else View.GONE
    }

    /** [맞아요]·[다른 책]. */
    private fun link(title: String) {
        val item = current ?: return
        if (busy) return
        search.stop()
        work {
            val inbox = captureInbox()
            val saved = inbox.confirm(item.id, title, library.covers)
            // 그 사이에 목록에서 빠진 사진(100장 넘침 등)은 흐린 것이 아니니 다음 것으로.
            val gone = !saved && inbox.list().none { it.id == item.id }
            Log.i(TAG, "확인: $title · ${if (saved) "됨" else "못 함"}")
            val after: () -> Unit = {
                if (saved) {
                    Toast.makeText(this, getString(R.string.review_linked, title), Toast.LENGTH_SHORT).show()
                    next()
                } else if (gone) {
                    next()
                } else {
                    showPicking(false)
                    ui.status.setText(R.string.review_too_plain)
                }
            }
            after
        }
    }

    /** 집 PC 가 이름을 붙이게 넘긴다. 저절로 이었던 '확인 전' 표지는 같이 지워진다. */
    private fun sendToPc() {
        val item = current ?: return
        if (busy) return
        work {
            pendingCovers().add(item.photo.readBytes(), fromChild = true)
            captureInbox().drop(item.id, library.covers)
            Log.i(TAG, "PC 에 맡김: ${item.id}")
            val after: () -> Unit = {
                Toast.makeText(this, R.string.review_sent, Toast.LENGTH_SHORT).show()
                next()
            }
            after
        }
    }

    private fun askDrop() {
        val item = current ?: return
        AlertDialog.Builder(this).setMessage(R.string.review_drop_ask)
            .setPositiveButton(R.string.review_drop) { _, _ ->
                work {
                    captureInbox().drop(item.id, library.covers)
                    val after: () -> Unit = { next() }
                    after
                }
            }
            .setNegativeButton(R.string.cancel, null).show()
    }

    private fun record() {
        val item = current ?: return
        if (busy) return
        work {
            val keys = library.catalog()?.books.orEmpty().map { it.key }.toSet()
            val after: () -> Unit = {
                recordingFor = item.id; keysBefore = keys
                startActivity(Intent(this, RecordActivity::class.java))
            }
            after
        }
    }

    /** 녹음에서 돌아옴. 새 책이 꼭 하나 생겼으면 이 사진을 그 책에 이을지 묻는다. */
    private fun afterRecording(id: String) {
        recordingFor = null
        val before = keysBefore
        work {
            val added = library.catalog()?.books.orEmpty().filter { it.key !in before }
            val after: () -> Unit = {
                val book = added.singleOrNull()
                if (book == null) next() else askLink(id, book.title)
            }
            after
        }
    }

    private fun askLink(id: String, title: String) {
        AlertDialog.Builder(this).setMessage(getString(R.string.review_link_new, title))
            .setPositiveButton(R.string.review_yes) { _, _ ->
                work {
                    val saved = captureInbox().confirm(id, title, library.covers)
                    Log.i(TAG, "새 녹음에 잇기: $title · ${if (saved) "됨" else "못 함"}")
                    val after: () -> Unit = {
                        if (!saved) Toast.makeText(this, R.string.review_too_plain, Toast.LENGTH_LONG).show()
                        next()
                    }
                    after
                }
            }
            .setNegativeButton(R.string.review_no) { _, _ -> next() }
            .setOnCancelListener { next() }
            .show()
    }

    private companion object {
        const val STATE_RECORDING = "recordingFor"
        const val STATE_KEYS = "keysBefore"
        const val STATE_LATER = "later"
        const val SHOW_SIDE = 1600
    }
}
