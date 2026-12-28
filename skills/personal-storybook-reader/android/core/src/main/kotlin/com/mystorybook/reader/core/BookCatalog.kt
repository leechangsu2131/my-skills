package com.mystorybook.reader.core

import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.text.Normalizer

/** 녹음 파일 하나. [uri] 는 폰에서 소리를 틀 때 쓰는 주소(core 는 뜻을 모른다). */
data class AudioFile(val name: String, val uri: String, val size: Long, val modified: Long)

/** 책 한 권. 녹음이 여럿이면 가장 최근 것이 [audio]. */
data class Book(val key: String, val title: String, val audio: AudioFile)

data class Catalog(val books: List<Book>, val excluded: List<Pair<AudioFile, String>>) {
    private val byKey = books.associateBy { it.key }
    fun find(title: String): Book? = byKey[Titles.key(title)]
}

/** 책 이름 규칙. PC 쪽 reader.py 의 norm_title·title_display 와 같아야 한다. */
object Titles {
    fun display(value: String): String = value.trim().replace(Regex("^그림책 "), "")

    fun key(value: String): String {
        val plain = value.trim().replace(Regex("^그림책\\s+"), "")
        return Normalizer.normalize(plain, Normalizer.Form.NFKC).lowercase().filter { it.isLetterOrDigit() }
    }
}

/** 녹음 폴더의 파일 이름만 보고 책 목록을 만든다. 빼는 규칙은 reader.py books_data 와 같다. */
object BookCatalog {
    private val audioTypes = setOf("m4a", "mp3", "wav", "aac", "mp4")
    private const val MAX_BYTES = 30L * 1024 * 1024

    fun build(files: List<AudioFile>): Catalog {
        val excluded = mutableListOf<Pair<AudioFile, String>>()
        val picked = linkedMapOf<String, Book>()
        for (file in files) {
            if (file.name.substringAfterLast('.', "").lowercase() !in audioTypes) continue
            // 맥·일부 동기화 앱은 한글을 자모로 풀어 적는다. 먼저 모아야 규칙이 맞는다.
            val stem = Normalizer.normalize(file.name.substringBeforeLast('.'), Normalizer.Form.NFC)
            val title = Titles.display(stem)
            val key = Titles.key(stem)
            val reason = if (stem.startsWith("그림책 ")) null else excludeReason(stem, file.size)
            if (reason != null || key.isEmpty()) {
                excluded += file to (reason ?: "이름 없음")
                continue
            }
            val old = picked[key]
            if (old == null || file.modified > old.audio.modified) picked[key] = Book(key, title, file)
        }
        return Catalog(picked.values.sortedBy { it.key }, excluded)
    }

    private fun excludeReason(stem: String, size: Long): String? = when {
        Regex("^음성\\s*\\d").containsMatchIn(stem) -> "음성 + 숫자 녹음"
        stem.startsWith("통화 녹음") || stem.startsWith("통화녹음") -> "통화 녹음"
        stem.matches(Regex("\\d+")) -> "숫자뿐인 이름"
        size > MAX_BYTES -> "30 MB 초과"
        else -> null
    }
}

/**
 * 어른 화면의 책장. [todo] 표지를 찍을 책, [done] 표지를 등록한 책, [notBooks] '책이 아님'으로 뺀 것.
 * 뺀 것은 진행 [total] 에 넣지 않는다. 녹음 파일과 [Catalog] 는 그대로라 언제든 되돌릴 수 있다.
 */
data class Shelf(val todo: List<Book>, val done: List<Book>, val notBooks: List<Book>) {
    val total: Int get() = todo.size + done.size
}

/** 표지가 있으면 '책이 아님' 표시가 남아 있어도 책이다: 아기 화면이 그 표지를 읽으므로 목록에서 숨기지 않는다. */
fun Catalog.shelf(coverTitles: Iterable<String>, notBookTitles: Iterable<String>): Shelf {
    val covered = coverTitles.map(Titles::key).toSet()
    val marked = notBookTitles.map(Titles::key).toSet()
    val (done, rest) = books.partition { it.key in covered }
    val (notBooks, todo) = rest.partition { it.key in marked }
    return Shelf(todo, done, notBooks)
}

/** 검색칸에 친 글자가 이름에 든 책. 띄어쓰기·문장부호는 보지 않는다. */
fun List<Book>.matching(query: String): List<Book> = Titles.key(query).let { key -> filter { key in it.key } }

/** '책이 아님'으로 뺀 이름 모음. [file] 에 한 줄에 하나씩 적는다. */
class NotBooks(private val file: File) {
    @Synchronized fun titles(): List<String> = if (file.isFile) file.readLines().filter { it.isNotBlank() } else emptyList()

    @Synchronized fun add(title: String) = save(others(title) + title.replace(Regex("[\\r\\n]"), " "))

    @Synchronized fun remove(title: String) = save(others(title))

    private fun others(title: String) = Titles.key(title).let { key -> titles().filter { Titles.key(it) != key } }

    private fun save(titles: List<String>) {
        val temp = File(file.path + ".tmp")
        temp.writeText(titles.joinToString("") { "$it\n" })
        Files.move(temp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
    }
}
