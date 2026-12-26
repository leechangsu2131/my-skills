package com.mystorybook.reader

import android.content.Intent
import android.os.Bundle
import android.widget.ArrayAdapter
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.doAfterTextChanged
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.Titles
import com.mystorybook.reader.databinding.ActivityParentBinding
import kotlin.concurrent.thread

/** 어른 화면: 녹음 폴더를 고르고, 책마다 표지를 찍는다. 표지 없는 책이 위로 온다. */
class ParentActivity : AppCompatActivity() {
    private lateinit var ui: ActivityParentBinding
    private lateinit var library: Library
    private var catalog: Catalog? = null
    private var withCover = emptySet<String>()
    private var shown = emptyList<Book>()

    private val pickFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) { library.setFolder(uri); load() }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        ui = ActivityParentBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        ui.pickFolder.setOnClickListener { pickFolder.launch(library.folder) }
        ui.flipCamera.setOnClickListener { library.frontCamera = !library.frontCamera; show() }
        ui.search.doAfterTextChanged { show() }
        ui.books.setOnItemClickListener { _, _, position, _ -> open(shown[position]) }
    }

    override fun onStart() { super.onStart(); load() }

    private fun load() = thread(name = "library") {
        val books = library.catalog()
        val covered = library.covers.covers().map { Titles.key(it.title) }.toSet()
        runOnUiThread { catalog = books; withCover = covered; show() }
    }

    private fun open(book: Book) {
        val register = { startActivity(Intent(this, RegisterActivity::class.java).putExtra("title", book.title)) }
        if (book.key !in withCover) { register(); return }
        AlertDialog.Builder(this).setTitle(book.title)
            .setPositiveButton(R.string.take_cover) { _, _ -> register() }
            .setNegativeButton(R.string.remove_cover) { _, _ -> library.covers.remove(book.title); load() }
            .setNeutralButton(R.string.cancel, null).show()
    }

    private fun show() {
        val books = catalog?.books.orEmpty()
        val query = Titles.key(ui.search.text.toString())
        shown = books.filter { query in it.key }.sortedBy { it.key in withCover }
        ui.books.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, shown.map { (if (it.key in withCover) "✅ " else "📷 ") + it.title })
        val camera = if (library.frontCamera) "화면 쪽" else "뒤쪽"
        ui.summary.text = when {
            library.folder == null -> "먼저 녹음이 든 폴더를 골라 주세요."
            catalog == null -> "녹음 폴더를 읽지 못했어요. 폴더를 다시 골라 주세요."
            else -> "녹음 ${books.size}권 · 표지 등록 ${books.count { it.key in withCover }}권 · 카메라 $camera"
        }
    }
}
