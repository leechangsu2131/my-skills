package com.mystorybook.reader.core

import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption

/**
 * 말 ↔ 책으로 배운 것과 못 알아들은 말. 폰 안의 파일 하나(한 줄에 하나, 탭으로 나눔)에만 있다.
 * 말소리는 남기지 않는다. 설계: references/voice.md 5·6절.
 */
class SpokenWords(private val file: File) {
    /**
     * [kind] 는 alias(어른이 정함)·yes(맞다고 함)·no(아니라고 함)·miss(못 알아들음). [heard] 는 알아들은 글 그대로,
     * [book] 은 책 key(miss 는 빈칸), [who] 는 누가 말했는지(2단계 전까지 빈칸).
     */
    data class Entry(val kind: String, val heard: String, val book: String, val who: String = "", val count: Int = 1, val atMs: Long = 0)

    @Synchronized fun entries(): List<Entry> = if (file.isFile) file.readLines().mapNotNull(::parse) else emptyList()

    fun aliases(): Map<String, String> = entries().filter { it.kind == ALIAS }.associate { Titles.key(it.heard) to it.book }

    /** 두 번 넘게 맞다고 했고, 아니라고 한 것보다 많은 말 → 책. */
    fun learned(): Map<String, String> {
        val all = entries()
        val no = all.filter { it.kind == NO }.associate { (Titles.key(it.heard) to it.book) to it.count }
        return all.filter { it.kind == YES && it.count >= ENOUGH && it.count > (no[Titles.key(it.heard) to it.book] ?: 0) }
            .groupBy { Titles.key(it.heard) }
            .mapValues { (_, same) -> same.maxByOrNull { it.count }!!.book }
    }

    /** 이 말에는 '맞다'보다 '아니'가 많았던 책들. */
    fun avoid(heard: String): Set<String> {
        val key = Titles.key(heard)
        val mine = entries().filter { Titles.key(it.heard) == key }
        val yes = mine.filter { it.kind == YES }.associate { it.book to it.count }
        return mine.filter { it.kind == NO && it.count > (yes[it.book] ?: 0) }.map { it.book }.toSet()
    }

    /** 아이가 '응'이라고 했거나 그림을 눌러 맞다고 함. */
    fun confirm(heard: String, book: Book) = count(YES, heard, book)

    fun reject(heard: String, book: Book) = count(NO, heard, book)

    /** 어른이 이 말은 이 책이라고 정함. 못 알아들은 말 목록에서는 뺀다. */
    @Synchronized fun link(heard: String, book: Book) {
        val text = clean(heard) ?: return
        val key = Titles.key(text)
        save(entries().filterNot { Titles.key(it.heard) == key && (it.kind == ALIAS || it.kind == MISS) } +
            Entry(ALIAS, text, book.key))
    }

    /** 이 말로 배운 것을 모두 지운다. */
    @Synchronized fun remove(heard: String) {
        val key = Titles.key(heard)
        save(entries().filterNot { Titles.key(it.heard) == key })
    }

    /** 어느 책인지 모른 말. 같은 말은 한 번만, 새것 [KEEP_MISSED] 개만 남긴다. */
    @Synchronized fun addMissed(heard: String, atMs: Long) {
        val text = clean(heard) ?: return
        val key = Titles.key(text)
        val (missed, others) = entries().partition { it.kind == MISS }
        val kept = (missed.filterNot { Titles.key(it.heard) == key } + Entry(MISS, text, "", atMs = atMs))
            .sortedBy { it.atMs }.takeLast(KEEP_MISSED)
        save(others + kept)
    }

    /** 못 알아들은 말과 그때, 새것부터. */
    fun missed(): List<Pair<String, Long>> = entries().filter { it.kind == MISS }.sortedByDescending { it.atMs }.map { it.heard to it.atMs }

    @Synchronized private fun count(kind: String, heard: String, book: Book) {
        val text = clean(heard) ?: return
        val key = Titles.key(text)
        val all = entries()
        val old = all.firstOrNull { it.kind == kind && Titles.key(it.heard) == key && it.book == book.key }
        val next = Entry(kind, text, book.key, count = (old?.count ?: 0) + 1)
        // 알아들은 말이 못 알아들은 목록에 있었으면 뺀다(이제 어느 책인지 안다).
        val rest = all.filterNot { it === old || (kind == YES && it.kind == MISS && Titles.key(it.heard) == key) }
        save(rest + next)
    }

    private fun clean(heard: String): String? =
        heard.replace(Regex("[\\t\\r\\n]+"), " ").trim().takeIf { Titles.key(it).isNotEmpty() }

    private fun parse(line: String): Entry? {
        val part = line.split('\t')
        if (part.size != 6 || part[0] !in KINDS || Titles.key(part[1]).isEmpty()) return null
        return Entry(part[0], part[1], part[2], part[3], part[4].toIntOrNull() ?: return null, part[5].toLongOrNull() ?: return null)
    }

    private fun save(entries: List<Entry>) {
        file.parentFile?.mkdirs()
        val temp = File(file.path + ".tmp")
        temp.writeText(entries.joinToString("") { "${it.kind}\t${it.heard}\t${it.book}\t${it.who}\t${it.count}\t${it.atMs}\n" })
        Files.move(temp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
    }

    companion object {
        const val ALIAS = "alias"
        const val YES = "yes"
        const val NO = "no"
        const val MISS = "miss"
        private val KINDS = setOf(ALIAS, YES, NO, MISS)
        private const val ENOUGH = 2          // 이만큼 확인돼야 배운 말로 친다(한 번 '응'으로 바로 배우지 않게)
        private const val KEEP_MISSED = 20
    }
}
