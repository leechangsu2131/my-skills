package com.mystorybook.reader

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import com.mystorybook.reader.core.AudioFile
import com.mystorybook.reader.core.BookCatalog
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverStore
import com.mystorybook.reader.core.Place
import java.io.File

/** 폰에 저장하는 것 전부: 녹음 폴더 위치, 카메라 방향, 등록한 표지. 녹음은 읽기만 한다. */
class Library(private val context: Context) {
    private val prefs = context.getSharedPreferences("reader", Context.MODE_PRIVATE)
    val covers = CoverStore(File(context.filesDir, "covers"))

    /** 화면 앞 카메라가 기본: 아기가 화면을 보며 표지를 내민다. */
    var frontCamera: Boolean
        get() = prefs.getBoolean("front", true)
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

    /** 폴더 바로 아래 파일만 본다. 느릴 수 있으니 화면 스레드에서 부르지 않는다. 폴더를 못 읽으면 null. */
    fun catalog(): Catalog? {
        val tree = folder ?: return null
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
        val columns = arrayOf(
            DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
            DocumentsContract.Document.COLUMN_SIZE, DocumentsContract.Document.COLUMN_LAST_MODIFIED,
        )
        return try {
            val files = mutableListOf<AudioFile>()
            val cursor = context.contentResolver.query(children, columns, null, null, null) ?: return null
            cursor.use {
                while (it.moveToNext()) files += AudioFile(
                    it.getString(1) ?: continue,
                    DocumentsContract.buildDocumentUriUsingTree(tree, it.getString(0)).toString(),
                    it.getLong(2), it.getLong(3),
                )
            }
            BookCatalog.build(files)
        } catch (e: Exception) {
            android.util.Log.w(TAG, "녹음 폴더를 읽지 못함", e)
            null
        }
    }
}

const val TAG = "Storybook"
