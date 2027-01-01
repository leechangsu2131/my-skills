package com.mystorybook.reader

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.BaseAdapter
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.activity.OnBackPressedCallback
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverStore
import com.mystorybook.reader.core.CropQuad
import com.mystorybook.reader.core.NotBooks
import com.mystorybook.reader.core.Shelf
import com.mystorybook.reader.core.Titles
import com.mystorybook.reader.core.AudioFile
import com.mystorybook.reader.core.RecordingImport
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivityParentBinding
import com.mystorybook.reader.databinding.RowBookBinding
import org.opencv.android.OpenCVLoader
import java.io.File
import android.net.Uri
import kotlin.concurrent.thread

/** '책이 아님'으로 뺀 이름을 적어 두는 곳. 표지 찍기 화면도 같은 것을 읽는다. */
fun AppCompatActivity.notBooks() = NotBooks(File(filesDir, "not_books.txt"))

/** 어른 화면: 녹음 폴더를 고르고, 책마다 표지를 찍는다. 표지 없는 책이 위로 온다. */
class ParentActivity : AppCompatActivity() {
    private lateinit var ui: ActivityParentBinding
    private lateinit var library: Library
    private var catalog: Catalog? = null
    private var photos = emptyMap<String, File>()
    private var shelf = Shelf(emptyList(), emptyList(), emptyList())
    private var showingNotBooks = false
    private var shown = emptyList<Book>()
    private val thumbs = HashMap<String, Bitmap?>()
    private val rows = BookRows()
    @Volatile private var destroyed = false
    @Volatile private var importing = false
    private var failedImports = 0
    private lateinit var search: SearchBox
    /** [다시 자르기] 로 열린 화면. */
    private var editor: CropDialog? = null

    private val pickFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) { library.setFolder(uri); load() }
    }
    private val pickRecordings = registerForActivityResult(object : ActivityResultContracts.OpenMultipleDocuments() {
        override fun createIntent(context: android.content.Context, input: Array<String>): Intent = super.createIntent(context, input).apply {
            library.importUri?.let { putExtra(DocumentsContract.EXTRA_INITIAL_URI, it) }
        }
    }) { uris -> if (uris.isNotEmpty()) importSelected(uris) }

    /** 새 표지를 저장하고 돌아왔으면 앞 책을 찾던 검색어는 지운다. */
    private val register = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == RESULT_OK) search.stop()
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        ui = ActivityParentBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        library.cleanParts()
        SeedCovers.start(this, object : SeedCovers.Listener {
            override fun progress(done: Int, total: Int) = Unit
            override fun complete() { if (!destroyed) load() }
        })
        ui.books.adapter = rows
        ui.review.setOnClickListener { startActivity(Intent(this, ReviewActivity::class.java)) }
        ui.sheet.setOnClickListener { startActivity(Intent(this, SheetActivity::class.java)) }
        ui.pending.setOnClickListener { startActivity(Intent(this, SheetActivity::class.java).putExtra(SheetActivity.EXTRA_NAMING, true)) }
        ui.pickRecordings.setOnClickListener { chooseRecordings() }
        ui.recordBook.setOnClickListener { startActivity(Intent(this, RecordActivity::class.java)) }
        ui.pickFolder.setOnClickListener { pickFolder.launch(library.folder) }
        ui.flipCamera.setOnClickListener { library.frontCamera = !library.frontCamera; show() }
        ui.toggleNotBooks.setOnClickListener { showingNotBooks = !showingNotBooks; show() }
        ui.search.doAfterTextChanged { show() }
        ui.books.setOnItemClickListener { _, _, position, _ -> if (!showingNotBooks) open(shown[position]) }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(false) {
            override fun handleOnBackPressed() { Toast.makeText(this@ParentActivity, R.string.import_back_blocked, Toast.LENGTH_SHORT).show() }
        }.also { backGuard = it })
        // 뒤로 가기를 누르면 화면을 나가기 전에 찾기부터 끝낸다.
        val leaveSearch = object : OnBackPressedCallback(false) {
            override fun handleOnBackPressed() = search.stop()
        }.also { onBackPressedDispatcher.addCallback(this, it) }
        search = SearchBox(ui.search, ui.searchClose, ui.screen) { searching ->
            ui.tools.visibility = if (searching) View.GONE else View.VISIBLE
            leaveSearch.isEnabled = searching
        }
    }

    private lateinit var backGuard: OnBackPressedCallback

    override fun onDestroy() { destroyed = true; editor?.dismiss(); super.onDestroy() }

    override fun onStart() { super.onStart(); load(); namePending(); countNewItems() }

    /** 집 PC 가 적어 준 이름을 등록하고, 아직 이름을 기다리는 표지 수를 보인다. */
    private fun namePending() = pendingWorker.execute {
        try {
            check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
            val store = pendingCovers()
            val named = try { store.applyTitles(library.covers) } catch (e: Exception) { Log.w(TAG, "적어 준 이름을 등록하지 못함", e); 0 }
            val waiting = store.list().size
            runOnUiThread {
                if (destroyed) return@runOnUiThread
                ui.pending.text = getString(R.string.sheet_pending, waiting)
                ui.pending.visibility = if (waiting > 0) View.VISIBLE else View.GONE
                if (named > 0) load()
            }
        } catch (e: Exception) { Log.w(TAG, "기다리는 표지를 읽지 못함", e) }
    }

    /** [새로 들어온 것 N]. 없으면 단추를 숨긴다. */
    private fun countNewItems() = pendingWorker.execute {
        try {
            val count = captureInbox().list().size
            runOnUiThread {
                if (destroyed) return@runOnUiThread
                ui.review.text = getString(R.string.review_open, count)
                ui.review.visibility = if (count > 0) View.VISIBLE else View.GONE
            }
        } catch (e: Exception) { Log.w(TAG, "새로 들어온 것을 읽지 못함", e) }
    }

    private fun load() = thread(name = "library") {
        val books = library.catalog()
        val covered = library.covers.covers().associate { Titles.key(it.title) to library.covers.photo(it) }
        runOnUiThread { catalog = books; photos = covered; sort() }
    }

    private fun sort() {
        shelf = catalog?.shelf(photos.keys, notBooks().titles()) ?: Shelf(emptyList(), emptyList(), emptyList())
        if (shelf.notBooks.isEmpty()) showingNotBooks = false
        show()
    }

    private fun open(book: Book) {
        val take = { register.launch(Intent(this, RegisterActivity::class.java).putExtra("title", book.title)) }
        if (book.key !in photos) { take(); return }
        val choices = arrayOf(getString(R.string.mark_open), getString(R.string.take_cover), getString(R.string.recut_cover), getString(R.string.remove_cover))
        AlertDialog.Builder(this).setTitle(book.title)
            .setItems(choices) { _, which ->
                when (which) {
                    0 -> startActivity(Intent(this, MarkActivity::class.java).putExtra("title", book.title))
                    1 -> take()
                    2 -> recut(book)
                    else -> { library.covers.remove(book.title); load() }
                }
            }
            .setNegativeButton(R.string.cancel, null).show()
    }

    /** 저장한 표지에서 남은 바닥을 마저 잘라 낸다. 그 책의 사진을 보여 주는 것부터 하나씩. */
    private fun recut(book: Book) {
        check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
        recutOne(book, library.covers.covers().filter { Titles.key(it.title) == book.key }.asReversed(), 0)
    }

    private fun recutOne(book: Book, covers: List<CoverStore.Cover>, at: Int) {
        val cover = covers.getOrNull(at) ?: return
        val photo = BitmapFactory.decodeFile(library.covers.photo(cover).path) ?: return recutOne(book, covers, at + 1)
        val title = if (covers.size > 1) "${book.title} (${at + 1}/${covers.size})" else book.title
        val crop = CropDialog(this, title, photo, CropQuad.full(photo.width, photo.height), R.string.crop_drag)
        crop.ui.skip.setText(R.string.cancel)
        crop.ui.asIs.setText(R.string.crop_next)
        crop.ui.asIs.visibility = if (at + 1 < covers.size) View.VISIBLE else View.GONE
        crop.ui.cut.setText(R.string.crop_store)
        crop.ui.skip.setOnClickListener { crop.dismiss() }
        crop.ui.asIs.setOnClickListener { crop.dismiss(); recutOne(book, covers, at + 1) }
        crop.ui.cut.setOnClickListener {
            val corners = crop.state.corners
            crop.busy = true
            thread(name = "recut") {
                val saved = library.covers.replace(cover.id, CoverShot.jpeg(CoverShot.cut(photo, corners)))
                Log.i(TAG, "표지 다시 자름: ${book.title} · ${if (saved) "됨" else "흐림"}")
                runOnUiThread {
                    if (destroyed) return@runOnUiThread
                    crop.busy = false
                    if (!saved) { crop.say(R.string.cover_too_plain); return@runOnUiThread }
                    crop.dismiss()
                    load()
                    recutOne(book, covers, at + 1)
                }
            }
        }
        editor = crop
        crop.show()
    }

    private fun mark(book: Book) {
        if (showingNotBooks) {
            notBooks().remove(book.title)
        } else {
            notBooks().add(book.title)
            Toast.makeText(this, getString(R.string.removed_not_book, book.title), Toast.LENGTH_SHORT).show()
        }
        sort()
    }

    private fun show() {
        val books = if (showingNotBooks) shelf.notBooks else shelf.todo + shelf.done
        // 가져오는 동안 새 책은 맨 아래에 붙인다. 줄이 밀리면 옆 책을 눌러 표지가 엉뚱한 이름으로 등록된다.
        val seat = if (importing) shown.withIndex().associate { it.value.key to it.index } else emptyMap()
        shown = books.matching(ui.search.text.toString()).sortedBy { seat[it.key] ?: if (importing) Int.MAX_VALUE else 0 }
        rows.notifyDataSetChanged()
        ui.toggleNotBooks.visibility = if (shelf.notBooks.isEmpty()) View.GONE else View.VISIBLE
        ui.toggleNotBooks.text = if (showingNotBooks) getString(R.string.show_books) else getString(R.string.show_not_books, shelf.notBooks.size)
        ui.progress.visibility = if (importing || shelf.total > 0) View.VISIBLE else View.GONE
        ui.progress.max = if (importing) importTotal.coerceAtLeast(1) else shelf.total
        ui.progress.progress = if (importing) importDone else shelf.done.size
        val camera = getString(if (library.frontCamera) R.string.camera_front else R.string.camera_back)
        ui.pickRecordings.isEnabled = !importing
        ui.summary.text = when {
            importing -> getString(R.string.import_progress, importDone, importTotal, importTitle)
            catalog == null && library.folder != null -> getString(R.string.folder_failed)
            catalog == null || catalog?.books?.isEmpty() == true -> getString(R.string.import_instructions)
            else -> getString(R.string.summary, getString(R.string.progress, shelf.done.size, shelf.total), catalog?.books?.size ?: 0, camera)
        }
        if (!importing) importSummary?.let { ui.summary.append("\n$it") }
    }

    private var importDone = 0
    private var importTotal = 0
    private var importTitle = ""
    private var importSummary: String? = null

    /** 드라이브는 녹음(.m4a)을 video/3gpp 로 적어 둔다. audio 만 넣으면 모두 흐리게 나와 고를 수 없다. */
    private fun chooseRecordings() {
        if (importing) return
        val pick = { pickRecordings.launch(arrayOf("audio/*", "video/*", "application/octet-stream")) }
        if (library.importUri != null) { pick(); return }
        AlertDialog.Builder(this).setTitle(R.string.pick_recordings).setMessage(R.string.import_steps)
            .setPositiveButton(R.string.import_open) { _, _ -> pick() }
            .setNegativeButton(R.string.cancel, null).show()
    }

    /**
     * 고른 주소는 이 화면이 살아 있는 동안만 읽을 수 있어서, 다 복사할 때까지 나가지 못하게 한다.
     * 오래 간직하기(takePersistableUriPermission)는 안드로이드 10 에서 128개까지라 쓰지 않는다.
     */
    private fun importSelected(uris: List<Uri>) {
        importing = true
        failedImports = 0
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        backGuard.isEnabled = true
        importDone = 0; importTotal = uris.size; importTitle = ""
        show()
        thread(name = "recording-import") {
            val selected = uris.mapIndexedNotNull { index, uri ->
                if (index == 0 && !destroyed) library.rememberImportUri(uri)
                try { readAudioFile(uri) } catch (e: Exception) { Log.w(TAG, "선택 파일 정보를 읽지 못함: $uri", e); null }
            }
            failedImports = uris.size - selected.size
            val plan = RecordingImport.plan(selected, library.imported())
            Log.i(TAG, "가져오기: 고른 것 ${uris.size} · 새로 ${plan.books.size} · 있음 ${plan.alreadyPresent} · 책 아님 ${plan.notBooks}")
            val candidates = plan.books
            var saved = 0
            importTotal = candidates.size
            runOnUiThread { if (!destroyed) show() }
            candidates.forEachIndexed { index, book ->
                if (destroyed || isFinishing) return@thread
                importDone = index + 1; importTitle = book.title
                runOnUiThread { if (!destroyed) show() }
                try {
                    library.import(book) { !destroyed && !isFinishing }
                    saved++
                    load()
                } catch (e: Exception) {
                    failedImports++
                    Log.w(TAG, "녹음 가져오기 실패: ${book.title}", e)
                }
            }
            if (!destroyed && !isFinishing) runOnUiThread {
                if (destroyed) return@runOnUiThread
                importing = false; backGuard.isEnabled = false
                window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                importSummary = getString(R.string.import_done, saved, plan.alreadyPresent, plan.notBooks) +
                    if (failedImports > 0) "\n" + getString(R.string.import_failed, failedImports) else ""
                Log.i(TAG, "가져옴: 됨 $saved · 못함 $failedImports")
                load()
            }
        }
    }

    private fun readAudioFile(uri: Uri): AudioFile? {
        val columns = arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        val cursor = contentResolver.query(uri, columns, null, null, null) ?: return null
        cursor.use {
            if (!it.moveToFirst()) return null
            fun value(column: String): String? = try { val i = it.getColumnIndex(column); if (i >= 0 && !it.isNull(i)) it.getString(i) else null } catch (_: Exception) { null }
            val name = value(OpenableColumns.DISPLAY_NAME) ?: return null
            val size = value(OpenableColumns.SIZE)?.toLongOrNull() ?: 0L
            val modified = try {
                contentResolver.query(uri, arrayOf(DocumentsContract.Document.COLUMN_LAST_MODIFIED), null, null, null)?.use { details ->
                    if (details.moveToFirst()) {
                        val i = details.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                        if (i >= 0 && !details.isNull(i)) details.getLong(i) else 0L
                    } else 0L
                } ?: 0L
            } catch (_: Exception) { 0L }
            return AudioFile(name, uri.toString(), size, modified)
        }
    }

    /** 목록 줄의 작은 표지. 표지 파일 이름은 사진 내용으로 정해지므로 한 번 읽은 것은 계속 쓴다. */
    private fun thumb(photo: File): Bitmap? = thumbs.getOrPut(photo.path) {
        BitmapFactory.decodeFile(photo.path, BitmapFactory.Options().apply { inSampleSize = 4 })
    }

    private inner class BookRows : BaseAdapter() {
        override fun getCount() = shown.size
        override fun getItem(position: Int) = shown[position]
        override fun getItemId(position: Int) = position.toLong()

        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val row = convertView?.let(RowBookBinding::bind) ?: RowBookBinding.inflate(layoutInflater, parent, false)
            val book = shown[position]
            val photo = photos[book.key]
            row.name.text = book.title
            row.thumb.setImageBitmap(photo?.let(::thumb))
            row.noCover.visibility = if (photo == null) View.VISIBLE else View.INVISIBLE
            // 표지가 있는 책은 뺄 수 없다(아기 화면이 읽는 책이다).
            row.action.visibility = if (photo == null) View.VISIBLE else View.GONE
            row.action.setText(if (showingNotBooks) R.string.restore else R.string.not_a_book)
            row.action.setOnClickListener { mark(book) }
            return row.root
        }
    }
}
