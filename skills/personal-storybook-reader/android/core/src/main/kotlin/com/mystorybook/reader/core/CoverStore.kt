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
        val id = MessageDigest.getInstance("SHA-256").digest(jpeg).take(8).joinToString("") { "%02x".format(it) }
        val cover = Cover(id, title.replace(Regex("[\\t\\r\\n]"), " "))
        photo(cover).writeBytes(jpeg)
        featureFile(cover).outputStream().use(features::write)
        // 같은 사진을 다른 제목으로 다시 등록하면 새 제목으로 옮긴다(둘 다 남으면 둘 다 '모름'이 된다).
        save(covers().filter { it.id != id } + cover)
        return cover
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

    private fun save(covers: List<Cover>) {
        val temp = File(dir, "covers.tsv.tmp")
        temp.writeText(covers.joinToString("") { "${it.id}\t${it.title}\n" })
        java.nio.file.Files.move(temp.toPath(), list.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING)
    }

    private fun decode(jpeg: ByteArray): Mat? =
        Imgcodecs.imdecode(MatOfByte(*jpeg), Imgcodecs.IMREAD_GRAYSCALE).takeUnless { it.empty() }

    companion object { const val MIN_COVER_FEATURES = 60 }
}
