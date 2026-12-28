package com.mystorybook.reader.core

import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

/**
 * 잘랐지만 아직 이름을 못 붙인 표지. [dir] 안에 `<id>.jpg` 와 담은 차례를 적은 `order.txt`.
 * 아이가 든 사진은 `<id>.child` 를 함께 두어, 등록해도 미리 넣은 표지가 남게 한다.
 * 이름은 폰에서 고르거나, 집 PC 가 `<id>.title`(UTF-8 한 줄)을 넣어 주면 앱이 [applyTitles] 로 등록한다.
 * 화면과 백그라운드가 각자 만들어 써도 되게 잠금은 모든 인스턴스가 함께 쓴다.
 */
class PendingCovers(private val dir: File) {
    data class Pending(val id: String, val photo: File)

    private val order = File(dir, "order.txt")

    init { dir.mkdirs() }

    /** 찍은 차례대로. */
    fun list(): List<Pending> = synchronized(files) { ids().map { Pending(it, photo(it)) } }

    /** 같은 그림을 다시 담으면 한 장 그대로이고 처음 자리를 지킨다. */
    fun add(jpeg: ByteArray, fromChild: Boolean = false): Pending = synchronized(files) {
        val id = MessageDigest.getInstance("SHA-256").digest(jpeg).take(8).joinToString("") { "%02x".format(it) }
        val before = ids()
        if (fromChild) childMark(id).writeText("")   // 사진보다 먼저 — 그 사이에 꺼져도 표시 없는 사진이 남지 않게
        if (id !in before) {
            replace(photo(id), jpeg)
            saveOrder(before + id)
        }
        Pending(id, photo(id))
    }

    fun drop(id: String): Unit = synchronized(registering) { remove(id) }

    /** 됨이면 여기서 지우고 true. 흐려서 못 쓰면 그대로 두고 false. */
    fun register(id: String, title: String, covers: CoverStore): Boolean = synchronized(registering) {
        // 특징점을 뽑는 동안 [files] 는 잡지 않는다. 화면이 부르는 list() 가 기다리지 않게.
        val jpeg = synchronized(files) { photo(id).takeIf { ID.matches(id) && it.isFile }?.readBytes() }
        if (jpeg == null || title.isBlank()) return@synchronized false
        val saved = if (childMark(id).isFile) covers.addKeepingSeeds(title.trim(), jpeg) else covers.add(title.trim(), jpeg) != null
        if (saved) remove(id)
        saved
    }

    /** `<id>.title` 이 있는 것을 모두 등록하고 등록한 수를 돌려준다. 못 한 것은 그대로 남는다. */
    fun applyTitles(covers: CoverStore): Int = list().count { pending ->
        synchronized(registering) {
            val title = titleOf(pending.id)
            title != null && try { register(pending.id, title, covers) } catch (e: IOException) { false }
        }
    }

    /** 다 옮겨진 `.title` 만 읽는다. 옮기는 중인 것은 이름이 `.title.tmp` 이다. */
    private fun titleOf(id: String): String? = synchronized(files) {
        val file = File(dir, "$id.title")
        if (!file.isFile) return@synchronized null
        val text = file.readText(Charsets.UTF_8).removePrefix("\uFEFF").lineSequence().firstOrNull().orEmpty().trim()
        // U+FFFD = 글자 중간에서 잘렸거나 UTF-8 이 아님
        text.takeIf { it.isNotEmpty() && '\uFFFD' !in it }
    }

    private fun remove(id: String): Unit = synchronized(files) {
        if (!ID.matches(id)) return@synchronized
        val kept = ids().filter { it != id }
        photo(id).delete()
        File(dir, "$id.title").delete()
        File(dir, "$id.title.tmp").delete()
        childMark(id).delete()
        saveOrder(kept)
    }

    /** 차례 파일에 없는 사진(적기 전에 앱이 꺼진 것)은 뒤에 붙인다. [files] 를 잡고 부른다. */
    private fun ids(): List<String> {
        val present = dir.list().orEmpty().filter { it.endsWith(".jpg") }.map { it.removeSuffix(".jpg") }.filter(ID::matches).toSet()
        val listed = if (order.isFile) order.readLines().filter { it in present }.distinct() else emptyList()
        val rest = (present - listed.toSet()).sortedWith(compareBy<String> { photo(it).lastModified() }.thenBy { it })
        return listed + rest
    }

    private fun photo(id: String) = File(dir, "$id.jpg")

    private fun childMark(id: String) = File(dir, "$id.child")

    private fun saveOrder(ids: List<String>) = replace(order, ids.joinToString("") { "$it\n" }.toByteArray())

    private fun replace(target: File, bytes: ByteArray) {
        val temp = File(target.path + ".tmp")
        temp.writeBytes(bytes)
        Files.move(temp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
    }

    private companion object {
        val ID = Regex("[0-9a-f]{16}")
        /** 파일을 읽고 쓰는 잠깐. */
        val files = Any()
        /** 등록·버리기를 한 번에 하나씩. 잡는 차례는 registering → files. */
        val registering = Any()
    }
}
