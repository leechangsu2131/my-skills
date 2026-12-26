package com.mystorybook.reader.core

/** 가져오기 후보와 이미 보관한 녹음을 비교한다. 파일 접근·복사는 앱 쪽에서 한다. */
data class RecordingImportResult(
    val books: List<Book>,
    val alreadyPresent: Int,
    val notBooks: Int,
)

object RecordingImport {
    fun plan(selected: List<AudioFile>, existing: List<AudioFile>): RecordingImportResult {
        val chosen = BookCatalog.build(selected).books
        val old = BookCatalog.build(existing).books.associateBy { it.key }
        val pending = chosen.filter { candidate ->
            val current = old[candidate.key]?.audio ?: return@filter true
            val incoming = candidate.audio
            when {
                // 안드로이드 10 은 파일 날짜를 초까지만 돌려줄 수 있다. 밀리초로 견주면 가져온 것이 늘 옛것으로 보인다.
                incoming.modified > 0 -> incoming.modified / 1000 > current.modified / 1000
                incoming.size > 0 && current.size > 0 -> incoming.size != current.size
                else -> false
            }
        }
        val validFiles = selected.count { BookCatalog.build(listOf(it)).books.isNotEmpty() }
        val excludedFiles = selected.size - validFiles
        return RecordingImportResult(pending, chosen.size - pending.size + (validFiles - chosen.size), excludedFiles)
    }

    /** 내부 파일 이름으로 쓸 수 없는 문자를 바꾸고 확장자는 보존한다. */
    fun safeFileName(name: String): String {
        val extension = name.substringAfterLast('.', "").takeIf { it.isNotEmpty() }
        val rawBase = if (extension == null) name else name.substringBeforeLast('.')
        val base = rawBase.replace(Regex("[\\\\/:*?\"<>|\\p{Cc}]"), "_").trim().let {
            if (it.isEmpty() || it == "." || it == "..") "녹음" else it
        }
        val safeExtension = extension?.replace(Regex("[\\\\/:*?\"<>|\\p{Cc}]"), "_")
        return if (safeExtension.isNullOrEmpty()) base else "$base.$safeExtension"
    }
}
