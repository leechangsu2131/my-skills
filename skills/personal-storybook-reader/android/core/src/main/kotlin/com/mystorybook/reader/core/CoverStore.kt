package com.mystorybook.reader.core

import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.imgcodecs.Imgcodecs
import java.io.File
import java.security.MessageDigest

/**
 * 폰에서 찍어 등록한 표지 모음. [dir] 안에 `<이름>.jpg`(보여 줄 사진)·`<이름>.feat`(특징점)·`covers.tsv`(이름 ↔ 책 제목).
 * 특징점 파일은 언제든 사진에서 다시 만들 수 있다.
 */
class CoverStore(private val dir: File) {
    data class Cover(val id: String, val title: String)
    enum class SeedResult { ADDED, REPLACED, KEPT, UNUSABLE, ALREADY_SEEN }

    private val list = File(dir, "covers.tsv")
    init { dir.mkdirs() }

    @Synchronized fun covers(): List<Cover> = if (!list.isFile) emptyList() else
        list.readLines().mapNotNull { line -> line.split('\t', limit = 2).takeIf { it.size == 2 }?.let { Cover(it[0], it[1]) } }
            .filter { photo(it).isFile }

    fun photo(cover: Cover) = File(dir, "${cover.id}.jpg")

    fun coverOf(title: String): Cover? = Titles.key(title).let { key -> covers().lastOrNull { Titles.key(it.title) == key } }

    /** 구별할 그림이 너무 적으면(빛 반사·흐림) 저장하지 않고 null. */
    @Synchronized fun add(title: String, jpeg: ByteArray): Cover? {
        val features = decode(jpeg)?.let { gray -> CoverMatcher.extract(gray).also { gray.release() } } ?: return null
        if (features.count < MIN_COVER_FEATURES) return null
        val id = idOf(jpeg)
        val cover = Cover(id, title.replace(Regex("[\\t\\r\\n]"), " "))
        val key = Titles.key(title)
        // 미리 넣은 그림만 치운다. 직접 찍은 것은 여러 장이어도 함께 쓴다.
        val seeds = seedIds()
        covers().filter { Titles.key(it.title) == key && it.id in seeds }.forEach { photo(it).delete(); featureFile(it).delete() }
        photo(cover).writeBytes(jpeg)
        featureFile(cover).outputStream().use(features::write)
        // 같은 사진을 다른 제목으로 다시 등록하면 새 제목으로 옮긴다(둘 다 남으면 둘 다 '모름'이 된다).
        save(covers().filter { it.id != id } + cover)
        return cover
    }

    /** 사전 표지는 한 번 확인한 그림 id를 기록해 지운 표지가 되살아나지 않게 한다. */
    @Synchronized fun seed(title: String, jpeg: ByteArray): SeedResult {
        val id = idOf(jpeg)
        val before = seedIds()
        if (id in before) return SeedResult.ALREADY_SEEN
        val ids = before + id
        val key = Titles.key(title)
        val existing = covers().filter { Titles.key(it.title) == key }
        if (existing.any { it.id !in before }) {
            writeSeedIds(ids)
            return SeedResult.KEPT
        }
        val features = decode(jpeg)?.let { gray -> CoverMatcher.extract(gray).also { gray.release() } }
        if (features == null || features.count < MIN_COVER_FEATURES) {
            writeSeedIds(ids)
            return SeedResult.UNUSABLE
        }
        existing.forEach { photo(it).delete(); featureFile(it).delete() }
        val cover = Cover(id, title.replace(Regex("[\\t\\r\\n]"), " "))
        photo(cover).writeBytes(jpeg)
        featureFile(cover).outputStream().use(features::write)
        save(covers().filter { it.id != id } + cover)
        writeSeedIds(ids)
        return if (existing.isEmpty()) SeedResult.ADDED else SeedResult.REPLACED
    }

    @Synchronized fun remove(title: String) {
        val key = Titles.key(title)
        val (gone, kept) = covers().partition { Titles.key(it.title) == key }
        save(kept)
        gone.forEach { photo(it).delete(); featureFile(it).delete() }
    }

    fun matcher(): CoverMatcher = CoverMatcher(covers().mapNotNull { cover -> features(cover)?.let { cover.title to it } })

    private fun features(cover: Cover): CoverFeatures? {
        val file = featureFile(cover)
        if (file.isFile) file.inputStream().use(CoverFeatures::read)?.let { return it }
        val gray = decode(photo(cover).readBytes()) ?: return null
        return CoverMatcher.extract(gray).also { f -> gray.release(); file.outputStream().use(f::write) }
    }

    private fun featureFile(cover: Cover) = File(dir, "${cover.id}.feat")

    private fun idOf(jpeg: ByteArray) = MessageDigest.getInstance("SHA-256").digest(jpeg).take(8).joinToString("") { "%02x".format(it) }

    private val seedList = File(dir, "seeded.txt")
    private fun seedIds(): Set<String> = if (seedList.isFile) seedList.readLines().toSet() else emptySet()

    private fun writeSeedIds(ids: Set<String>) {
        val temp = File(seedList.path + ".tmp")
        temp.writeText(ids.joinToString("\n", postfix = "\n"))
        java.nio.file.Files.move(temp.toPath(), seedList.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING)
    }

    private fun save(covers: List<Cover>) {
        val temp = File(dir, "covers.tsv.tmp")
        temp.writeText(covers.joinToString("") { "${it.id}\t${it.title}\n" })
        java.nio.file.Files.move(temp.toPath(), list.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING)
    }

    private fun decode(jpeg: ByteArray): Mat? =
        Imgcodecs.imdecode(MatOfByte(*jpeg), Imgcodecs.IMREAD_GRAYSCALE).takeUnless { it.empty() }

    companion object { const val MIN_COVER_FEATURES = 60 }
}
