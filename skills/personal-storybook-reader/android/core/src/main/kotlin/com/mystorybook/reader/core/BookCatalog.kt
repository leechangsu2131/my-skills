package com.mystorybook.reader.core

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
