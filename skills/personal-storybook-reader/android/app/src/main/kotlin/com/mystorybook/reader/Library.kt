package com.mystorybook.reader

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.content.ContentValues
import android.provider.DocumentsContract
import android.provider.MediaStore
import com.mystorybook.reader.core.AudioFile
import com.mystorybook.reader.core.Book
import com.mystorybook.reader.core.BookCatalog
import com.mystorybook.reader.core.Catalog
import com.mystorybook.reader.core.CoverStore
import com.mystorybook.reader.core.Place
import com.mystorybook.reader.core.RecordingImport
import com.mystorybook.reader.core.ShotLog
import com.mystorybook.reader.core.Titles
import org.opencv.core.Point
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.concurrent.thread

/** 폰에 저장하는 것 전부: 녹음, 폴더 위치, 카메라 방향, 등록한 표지. */
class Library(private val context: Context) {
    private val prefs = context.getSharedPreferences("reader", Context.MODE_PRIVATE)
    /** 표지 목록은 앱에 하나만. 미리 넣기와 직접 찍기가 따로 쓰면 한쪽이 적은 것이 사라진다. */
    val covers: CoverStore = synchronized(Library::class.java) { shared ?: CoverStore(File(context.filesDir, "covers")).also { shared = it } }
    private val recordings = File(context.filesDir, "recordings")
    private val shots = ShotLog(File(context.filesDir, "shots"))

    /** 찍은 원본과 귀퉁이를 폰 안(files/shots)에 조금 남긴다 — 저절로 자르기를 고칠 때 본다(→ ISSUE-018). */
    fun keepShot(photo: Bitmap, title: String, how: String, auto: List<Point>?, used: List<Point>?) {
        thread(name = "shot-log") {
            try {
                val name = SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(Date())
                shots.save(name, CoverShot.jpeg(photo), title, how, auto, used)
            } catch (e: Exception) { android.util.Log.w(TAG, "찍은 원본을 남기지 못함", e) }
        }
    }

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
            keep(part, target)
        } catch (e: Exception) { part.delete(); throw e }
    }

    /** 다 쓴 [part] 를 제자리에 놓고, 같은 책의 옛 녹음(이름이 다른 것)을 치운다. */
    private fun keep(part: File, target: File) {
        check(part.renameTo(target)) { "파일 이름을 바꾸지 못함" }
        val key = Titles.key(target.name.substringBeforeLast('.'))
        recordings.listFiles()?.filter { it != target && !it.name.endsWith(".part") && Titles.key(it.name.substringBeforeLast('.')) == key }?.forEach { it.delete() }
    }

    /** 새 녹음을 앱 안에 두고, 공용 음악 폴더에도 한 벌 남긴다(앱을 지워도 남고 FolderSync 가 올릴 수 있다). 화면 스레드에서 부르지 않는다. */
    fun saveRecording(title: String, temp: File): File {
        recordings.mkdirs()
        val name = RecordingImport.safeFileName("그림책 ${title.trim()}.m4a")
        val target = File(recordings, name)
        val part = File(target.path + ".part")
        try {
            temp.copyTo(part, overwrite = true)
            check(part.length() > 0) { "녹음이 비어 있음" }
            keep(part, target)
        } catch (e: Exception) { part.delete(); throw e }
        try {
            val values = ContentValues().apply {
                put(MediaStore.Audio.Media.DISPLAY_NAME, name)
                put(MediaStore.Audio.Media.MIME_TYPE, "audio/mp4")
                put(MediaStore.Audio.Media.RELATIVE_PATH, "Music/그림책녹음")
            }
            val uri = context.contentResolver.insert(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, values) ?: error("미디어 저장소에 추가하지 못함")
            context.contentResolver.openOutputStream(uri, "w")!!.use { output -> target.inputStream().use { it.copyTo(output) } }
        } catch (e: Exception) { android.util.Log.w(TAG, "공용 녹음 저장 실패: $name", e) }
        return target
    }
}

private var shared: CoverStore? = null

const val TAG = "Storybook"
