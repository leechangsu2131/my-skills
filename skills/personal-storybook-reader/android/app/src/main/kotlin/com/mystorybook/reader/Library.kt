package com.mystorybook.reader

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import com.mystorybook.reader.core.AudioFile
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.BookCatalog
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverStore
import com.mystorybook.reader.core.Place
import com.mystorybook.reader.core.RecordingImport
import com.mystorybook.reader.core.Titles
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.File

/** 폰에 저장하는 것 전부: 녹음, 폴더 위치, 카메라 방향, 등록한 표지. */
class Library(private val context: Context) {
    private val prefs = context.getSharedPreferences("reader", Context.MODE_PRIVATE)
    val covers = CoverStore(File(context.filesDir, "covers"))
    private val recordings = File(context.filesDir, "recordings")

    /** 뒤 카메라가 기본: 선생님 결정(2026-12-26). 어른 화면에서 바꿀 수 있다. */
    var frontCamera: Boolean
        get() = prefs.getBoolean("front", false)
        set(value) = prefs.edit().putBoolean("front", value).apply()

    /** 책마다 어디까지 읽었는지. 한 줄에 `열쇠·멈춘 곳·길이·멈춘 때`. */
    var places: Map<String, Place>
        get() = prefs.getString("places", "").orEmpty().lines().mapNotNull { line ->
            val part = line.split('\t')
            val n = part.drop(1).mapNotNull(String::toLongOrNull)
            if (part.size == 4 && n.size == 3) part[0] to Place(n[0], n[1], n[2]) else null
        }.toMap()
        set(value) = prefs.edit().putString("places", value.entries.joinToString("\n") { (key, p) -> "$key\t${p.positionMs}\t${p.durationMs}\t${p.leftAtMs}" }).apply()

    val folder: Uri? get() = prefs.getString("folder", null)?.let(Uri::parse)

    fun setFolder(uri: Uri) {
        context.contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        prefs.edit().putString("folder", uri.toString()).apply()
    }

    /** 지난번에 고른 첫 파일. 다음에 고를 때 같은 자리에서 연다. */
    fun rememberImportUri(uri: Uri) { prefs.edit().putString("import_uri", uri.toString()).apply() }
    val importUri: Uri? get() = prefs.getString("import_uri", null)?.let(Uri::parse)

    /** 시작할 때 중단된 임시 복사 파일을 치운다. */
    fun cleanParts() { recordings.listFiles()?.filter { it.name.endsWith(".part") }?.forEach { it.delete() } }

    /** 앱 안에 가져온 녹음. */
    fun imported(): List<AudioFile> = recordings.listFiles().orEmpty().filter { it.isFile && !it.name.endsWith(".part") }
        .map { AudioFile(it.name, Uri.fromFile(it).toString(), it.length(), it.lastModified()) }

    /** 앱 안 녹음과 선택한 폴더를 합친다. 느릴 수 있으니 화면 스레드에서 부르지 않는다. */
    fun catalog(): Catalog? {
        val files = imported().toMutableList()
        val tree = folder
        var folderReadable = false
        if (tree != null) try {
            val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
            val columns = arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_SIZE, DocumentsContract.Document.COLUMN_LAST_MODIFIED)
            val cursor = context.contentResolver.query(children, columns, null, null, null)
            if (cursor != null) cursor.use {
                folderReadable = true
                while (it.moveToNext()) try {
                    val id = it.getString(0) ?: continue
                    files += AudioFile(it.getString(1) ?: continue, DocumentsContract.buildDocumentUriUsingTree(tree, id).toString(),
                        if (it.isNull(2)) 0 else it.getLong(2), if (it.isNull(3)) 0 else it.getLong(3))
                } catch (e: Exception) { android.util.Log.w(TAG, "녹음 폴더 항목을 읽지 못함", e) }
            }
        } catch (e: Exception) { android.util.Log.w(TAG, "녹음 폴더를 읽지 못함", e) }
        return if (files.isNotEmpty() || folderReadable) BookCatalog.build(files) else null
    }

    /** 한 파일을 임시 이름으로 끝까지 복사한 뒤 교체한다. 원본은 열기만 한다. */
    fun import(book: Book, shouldContinue: () -> Boolean = { true }) {
        recordings.mkdirs()
        val target = File(recordings, RecordingImport.safeFileName(book.audio.name))
        val part = File(target.path + ".part")
        try {
            val source = context.contentResolver.openInputStream(Uri.parse(book.audio.uri)) ?: error("파일을 열 수 없음")
            source.use { input -> BufferedInputStream(input).use { buffered ->
                BufferedOutputStream(part.outputStream()).use { output ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        check(shouldContinue()) { "화면이 닫혀 복사를 멈춤" }
                        val count = buffered.read(buffer)
                        if (count < 0) break
                        output.write(buffer, 0, count)
                    }
                }
            } }
            if (part.length() <= 0 || (book.audio.size > 0 && part.length() != book.audio.size)) error("복사한 크기가 다름: ${part.length()} / ${book.audio.size}")
            part.setLastModified(book.audio.modified.takeIf { it > 0 } ?: System.currentTimeMillis())
            if (!part.renameTo(target)) { target.delete(); check(part.renameTo(target)) { "파일 이름을 바꾸지 못함" } }
            recordings.listFiles()?.filter { it.isFile && it != target && Titles.key(it.name.substringBeforeLast('.')) == book.key }?.forEach { it.delete() }
        } catch (e: Exception) { part.delete(); throw e }
    }
}

const val TAG = "Storybook"
