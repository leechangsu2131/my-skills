package com.mystorybook.reader.core

import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.imgcodecs.Imgcodecs
import java.io.File
import java.security.MessageDigest

/**
 * 폰에서 찍어 등록한 표지 모음. [dir] 안에 `<이름>.jpg`(보여 줄 사진)·`<이름>.feat`(특징점)·`covers.tsv`(이름 ↔ 책 제목).
 * 특징점 파일은 언제든 사진에서 다시 만들 수 있다.
 * 저절로 이은 '확인 전' 표지의 id 는 `auto.txt` 에 적는다([CaptureInbox]).
 */
class CoverStore(private val dir: File) {
    data class Cover(val id: String, val title: String)
    enum class SeedResult { ADDED, REPLACED, KEPT, UNUSABLE, ALREADY_SEEN }

    private val list = File(dir, "covers.tsv")
    init { dir.mkdirs() }

    /** 저절로 이은 것이 앞이다. 한 책에서 맨 뒤 것을 고르는 쪽(보여 줄 사진)이 어른이 확인한 표지를 먼저 쓴다. */
    @Synchronized fun covers(): List<Cover> = if (!list.isFile) emptyList() else {
        val auto = autoIds()
        list.readLines().mapNotNull { line -> line.split('\t', limit = 2).takeIf { it.size == 2 }?.let { Cover(it[0], it[1]) } }
            .filter { photo(it).isFile }.sortedBy { it.id !in auto }
    }

    fun photo(cover: Cover) = File(dir, "${cover.id}.jpg")

    fun coverOf(title: String): Cover? = Titles.key(title).let { key -> covers().lastOrNull { Titles.key(it.title) == key } }

    /** 구별할 그림이 너무 적으면(빛 반사·흐림) 저장하지 않고 null. */
    @Synchronized fun add(title: String, jpeg: ByteArray): Cover? {
        val features = usable(jpeg) ?: return null
        val id = idOf(jpeg)
        val cover = Cover(id, clean(title))
        val key = Titles.key(title)
        // 미리 넣은 그림만 치운다. 직접 찍은 것은 여러 장이어도 함께 쓴다.
        val seeds = seedIds()
        covers().filter { Titles.key(it.title) == key && it.id in seeds }.forEach { photo(it).delete(); featureFile(it).delete() }
        write(cover, jpeg, features)
        // 같은 사진을 다른 제목으로 다시 등록하면 새 제목으로 옮긴다(둘 다 남으면 둘 다 '모름'이 된다).
        save(covers().filter { it.id != id } + cover)
        unmarkAuto(setOf(id))
        return cover
    }

    /**
     * [oldId] 표지의 사진만 바꾼다(다시 자르기). 같은 책의 다른 표지와 미리 넣은 표지는 그대로이고 차례도 지킨다.
     * 없는 표지이거나 새 사진이 표지로 못 쓸 만큼 밋밋하면 false 이고 아무것도 바꾸지 않는다.
     */
    @Synchronized fun replace(oldId: String, jpeg: ByteArray): Boolean {
        val old = coverById(oldId) ?: return false
        val features = usable(jpeg) ?: return false
        val cover = Cover(idOf(jpeg), old.title)
        write(cover, jpeg, features)
        save(covers().filter { it.id == oldId || it.id != cover.id }.map { if (it.id == oldId) cover else it })
        if (cover.id != oldId) { photo(old).delete(); featureFile(old).delete() }
        unmarkAuto(setOf(oldId, cover.id))   // 어른이 보고 고친 것
        return true
    }

    /**
     * 저절로 이은 '확인 전' 표지. 미리 넣은 표지·어른이 등록한 표지는 지우지도 바꾸지도 않는다.
     * 같은 사진이 이미 어른 것이거나 구별할 그림이 모자라면 null.
     */
    @Synchronized fun addAuto(title: String, jpeg: ByteArray): Cover? {
        val id = idOf(jpeg)
        if (title.isBlank() || (!isAuto(id) && coverById(id) != null)) return null
        val features = usable(jpeg) ?: return null
        val cover = Cover(id, clean(title))
        write(cover, jpeg, features)
        writeIds(autoList, autoIds() + id)   // 목록보다 먼저 — 그 사이에 꺼져도 어른 표지로 보이지 않게
        save(covers().filter { it.id != id } + cover)
        return cover
    }

    /**
     * 아이가 든 사진에 어른(또는 집 PC)이 이름을 붙임. 어른 표지가 되지만 미리 넣은 좋은 표지는 지우지 않는다.
     * 이미 어른 표지인 사진을 다른 책으로 옮길 때만 [add] 와 같다. 표지로 못 쓰는 사진이면 false.
     */
    @Synchronized fun addKeepingSeeds(title: String, jpeg: ByteArray): Boolean {
        val id = idOf(jpeg)
        val now = coverById(id)
        val linked = title.isNotBlank() && when {
            now != null && Titles.key(now.title) == Titles.key(title) -> true
            now != null && !isAuto(id) -> add(title, jpeg) != null
            else -> addAuto(title, jpeg) != null
        }
        if (linked) confirmAuto(id)
        return linked
    }

    @Synchronized fun isAuto(id: String): Boolean = id in autoIds()

    @Synchronized fun coverById(id: String): Cover? = covers().firstOrNull { it.id == id }

    /** 어른이 맞다고 함. 이제 어른이 등록한 표지와 같다. */
    @Synchronized fun confirmAuto(id: String) = unmarkAuto(setOf(id))

    @Synchronized fun removeById(id: String) {
        val (gone, kept) = covers().partition { it.id == id }
        save(kept)
        gone.forEach { photo(it).delete(); featureFile(it).delete() }
        unmarkAuto(setOf(id))
    }

    /** 사전 표지는 한 번 확인한 그림 id를 기록해 지운 표지가 되살아나지 않게 한다. */
    @Synchronized fun seed(title: String, jpeg: ByteArray): SeedResult {
        val id = idOf(jpeg)
        val before = seedIds()
        if (id in before) return SeedResult.ALREADY_SEEN
        val ids = before + id
        val key = Titles.key(title)
        val auto = autoIds()   // '확인 전' 표지는 미리 넣기를 막지 않고, 지워지지도 않는다
        val existing = covers().filter { Titles.key(it.title) == key && it.id !in auto }
        if (existing.any { it.id !in before }) {
            writeIds(seedList, ids)
            return SeedResult.KEPT
        }
        val features = usable(jpeg)
        if (features == null) {
            writeIds(seedList, ids)
            return SeedResult.UNUSABLE
        }
        existing.forEach { photo(it).delete(); featureFile(it).delete() }
        val cover = Cover(id, clean(title))
        write(cover, jpeg, features)
        save(covers().filter { it.id != id } + cover)
        writeIds(seedList, ids)
        return if (existing.isEmpty()) SeedResult.ADDED else SeedResult.REPLACED
    }

    @Synchronized fun remove(title: String) {
        val key = Titles.key(title)
        val (gone, kept) = covers().partition { Titles.key(it.title) == key }
        save(kept)
        gone.forEach { photo(it).delete(); featureFile(it).delete() }
        unmarkAuto(gone.map { it.id }.toSet())
    }

    fun matcher(): CoverMatcher = CoverMatcher(covers().mapNotNull { cover -> features(cover)?.let { cover.title to it } })

    private fun features(cover: Cover): CoverFeatures? {
        val file = featureFile(cover)
        if (file.isFile) file.inputStream().use(CoverFeatures::read)?.let { return it }
        val gray = decode(photo(cover).readBytes()) ?: return null
        return CoverMatcher.extract(gray).also { f -> gray.release(); file.outputStream().use(f::write) }
    }

    private fun featureFile(cover: Cover) = File(dir, "${cover.id}.feat")

    private fun usable(jpeg: ByteArray): CoverFeatures? = decode(jpeg)
        ?.let { gray -> CoverMatcher.extract(gray).also { gray.release() } }
        ?.takeIf { it.count >= MIN_COVER_FEATURES }

    private fun clean(title: String) = title.replace(Regex("[\\t\\r\\n]"), " ")

    private fun write(cover: Cover, jpeg: ByteArray, features: CoverFeatures) {
        photo(cover).writeBytes(jpeg)
        featureFile(cover).outputStream().use(features::write)
    }

    private fun idOf(jpeg: ByteArray) = MessageDigest.getInstance("SHA-256").digest(jpeg).take(8).joinToString("") { "%02x".format(it) }

    private val seedList = File(dir, "seeded.txt")
    private fun seedIds(): Set<String> = if (seedList.isFile) seedList.readLines().toSet() else emptySet()

    private val autoList = File(dir, "auto.txt")
    private fun autoIds(): Set<String> = if (autoList.isFile) autoList.readLines().toSet() else emptySet()

    private fun unmarkAuto(ids: Set<String>) {
        val before = autoIds()
        if (before.any { it in ids }) writeIds(autoList, before - ids)
    }

    private fun writeIds(file: File, ids: Set<String>) {
        val temp = File(file.path + ".tmp")
        temp.writeText(ids.joinToString("") { "$it\n" })
        java.nio.file.Files.move(temp.toPath(), file.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING)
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
