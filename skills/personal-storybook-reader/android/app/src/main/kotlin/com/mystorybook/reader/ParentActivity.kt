package com.mystorybook.reader

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.NotBooks
import com.mystorybook.reader.core.Shelf
import com.mystorybook.reader.core.Titles
import com.mystorybook.reader.core.matching
import com.mystorybook.reader.core.shelf
import com.mystorybook.reader.databinding.ActivityParentBinding
import com.mystorybook.reader.databinding.RowBookBinding
import java.io.File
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

    private val pickFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) { library.setFolder(uri); load() }
    }

    /** 새 표지를 저장하고 돌아왔으면 앞 책을 찾던 검색어는 지운다. */
    private val register = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == RESULT_OK) ui.search.text.clear()
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        ui = ActivityParentBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        ui.books.adapter = rows
        ui.pickFolder.setOnClickListener { pickFolder.launch(library.folder) }
        ui.flipCamera.setOnClickListener { library.frontCamera = !library.frontCamera; show() }
        ui.toggleNotBooks.setOnClickListener { showingNotBooks = !showingNotBooks; show() }
        ui.search.doAfterTextChanged { show() }
        ui.books.setOnItemClickListener { _, _, position, _ -> if (!showingNotBooks) open(shown[position]) }
    }

    override fun onStart() { super.onStart(); load() }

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
        AlertDialog.Builder(this).setTitle(book.title)
            .setPositiveButton(R.string.take_cover) { _, _ -> take() }
            .setNegativeButton(R.string.remove_cover) { _, _ -> library.covers.remove(book.title); load() }
            .setNeutralButton(R.string.cancel, null).show()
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
        shown = books.matching(ui.search.text.toString())
        rows.notifyDataSetChanged()
        ui.toggleNotBooks.visibility = if (shelf.notBooks.isEmpty()) View.GONE else View.VISIBLE
        ui.toggleNotBooks.text = if (showingNotBooks) getString(R.string.show_books) else getString(R.string.show_not_books, shelf.notBooks.size)
        ui.progress.visibility = if (shelf.total == 0) View.GONE else View.VISIBLE
        ui.progress.max = shelf.total
        ui.progress.progress = shelf.done.size
        val camera = getString(if (library.frontCamera) R.string.camera_front else R.string.camera_back)
        ui.summary.text = when {
            library.folder == null -> getString(R.string.choose_folder_first)
            catalog == null -> getString(R.string.folder_failed)
            else -> getString(R.string.summary, getString(R.string.progress, shelf.done.size, shelf.total), catalog?.books?.size ?: 0, camera)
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
