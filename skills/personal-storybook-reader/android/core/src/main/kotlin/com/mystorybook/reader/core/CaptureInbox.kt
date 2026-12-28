package com.mystorybook.reader.core

import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.imgcodecs.Imgcodecs
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

/**
 * 아이가 보여 준 모르는 책의 사진. 어른이 나중에 맞다고 하거나, 다른 책으로 고치거나, 버린다.
 * [dir] 안에 `<id>.jpg`·`<id>.feat`(같은 책 거르기)·`items.tsv`(id·찍은 때·상태·제목·읽은 글자).
 * id 는 사진의 지문이라 그 사진으로 만든 [CoverStore] 표지의 id 와 같다.
 * 사진을 읽고 견주므로 화면 스레드에서 [add]·[linkAuto]·[confirm] 을 부르지 않는다.
 */
class CaptureInbox(private val dir: File, private val maxOpen: Int = 100) {
    enum class Status { UNKNOWN, AUTO }
    data class Item(val id: String, val atMs: Long, val status: Status, val title: String?, val readText: String, val photo: File)

    private val table = File(dir, "items.tsv")
    init { dir.mkdirs() }

    /** 새것부터. */
    fun list(): List<Item> = read().asReversed().sortedByDescending { it.atMs }

    /**
     * 같은 책이 이미 있으면 새로 담지 않고 그것을 돌려준다(읽은 글자가 비어 있었으면 채운다).
     * 이때 [Item.photo] 는 처음 사진이니, 글자를 읽어 잇는 쪽은 넘긴 사진이 아니라 이 사진을 읽는다.
     */
    fun add(jpeg: ByteArray, atMs: Long, readText: String): Item = synchronized(changing) {
        val id = idOf(jpeg)
        val items = read()
        val gray = decode(jpeg)
        val same = items.firstOrNull { it.id == id } ?: gray?.let { sameBook(items, it) }
        val features = if (same == null) gray?.let { CoverMatcher.extract(it) } else null
        gray?.release()
        if (same != null) {
            val filled = if (same.readText.isEmpty()) same.copy(readText = clean(readText)) else same
            if (filled != same) replaceItem(filled)
            filled
        } else {
            replace(photo(id), jpeg)
            features?.let { featureFile(id).outputStream().use(it::write) }
            val item = Item(id, atMs, Status.UNKNOWN, null, clean(readText), photo(id))
            keepNewest(items + item, id)
            item
        }
    }

    /**
     * 읽은 글자로 저절로 잇는다. 이미 아는 다른 책으로 보이거나, 어른이 등록한 사진이거나,
     * 구별할 그림이 모자라면 잇지 않고 false.
     */
    fun linkAuto(id: String, title: String, covers: CoverStore): Boolean = synchronized(changing) {
        val item = find(id)
        when {
            item == null || title.isBlank() -> false
            item.status == Status.AUTO -> Titles.key(item.title.orEmpty()) == Titles.key(title)
            else -> {
                val jpeg = item.photo.readBytes()
                val known = decode(jpeg)?.let { gray -> covers.matcher().identify(gray).title.also { gray.release() } }
                val free = known == null || Titles.key(known) == Titles.key(title)
                (free && covers.addAuto(title, jpeg) != null).also { linked ->
                    if (linked) replaceItem(item.copy(status = Status.AUTO, title = clean(title)))
                }
            }
        }
    }

    /** [맞아요]·[다른 책]. 어른의 표지가 되고 목록에서 빠진다. 표지로 못 쓰는 사진이면 false 이고 그대로 남는다. */
    fun confirm(id: String, title: String, covers: CoverStore): Boolean = synchronized(changing) {
        val item = find(id)
        if (item == null || title.isBlank()) false else {
            val now = covers.coverById(id)
            val linked = now != null && Titles.key(now.title) == Titles.key(title) || run {
                val jpeg = item.photo.readBytes()
                // 어른 표지를 옮길 때만 add. 그 밖에는 addAuto — 미리 넣은 좋은 표지를 아이가 든 사진 때문에 지우지 않게.
                if (now != null && !covers.isAuto(id)) covers.add(title, jpeg) != null else covers.addAuto(title, jpeg) != null
            }
            if (linked) { covers.confirmAuto(id); remove(id) }
            linked
        }
    }

    /** [버리기]. 저절로 이은 표지도 같이 지운다. 어른이 확인한 표지는 지우지 않는다. */
    fun drop(id: String, covers: CoverStore): Unit = synchronized(changing) {
        if (find(id) != null) {
            if (covers.isAuto(id)) covers.removeById(id)
            remove(id)
        }
    }

    private fun sameBook(items: List<Item>, gray: Mat): Item? {
        val known = items.mapNotNull { item ->
            featureFile(item.id).takeIf { it.isFile }?.inputStream()?.use(CoverFeatures::read)?.let { item.id to it }
        }
        val id = CoverMatcher(known).identify(gray).title
        return items.firstOrNull { it.id == id }
    }

    /** [maxOpen] 을 넘으면 오래된 것부터, 아직 못 이은 것부터 지운다. 방금 담은 것은 남긴다. 이은 표지는 남는다. */
    private fun keepNewest(items: List<Item>, newest: String) {
        val gone = items.filter { it.id != newest }
            .sortedWith(compareBy<Item> { it.status != Status.UNKNOWN }.thenBy { it.atMs })
            .take((items.size - maxOpen).coerceAtLeast(0))
        write(items - gone.toSet())
        gone.forEach { deleteFiles(it.id) }
    }

    private fun find(id: String) = read().firstOrNull { it.id == id }

    private fun replaceItem(item: Item) = write(read().map { if (it.id == item.id) item else it })

    private fun remove(id: String) {
        write(read().filter { it.id != id })
        deleteFiles(id)
    }

    private fun deleteFiles(id: String) { photo(id).delete(); featureFile(id).delete() }

    private fun read(): List<Item> = if (!table.isFile) emptyList() else table.readLines().mapNotNull { line ->
        val parts = line.split('\t', limit = 5)
        if (parts.size != 5 || !ID.matches(parts[0])) return@mapNotNull null
        val at = parts[1].toLongOrNull() ?: return@mapNotNull null
        val status = Status.values().firstOrNull { it.name == parts[2] } ?: return@mapNotNull null
        Item(parts[0], at, status, parts[3].ifEmpty { null }, parts[4], photo(parts[0])).takeIf { it.photo.isFile }
    }

    private fun write(items: List<Item>) = replace(
        table,
        items.joinToString("") { "${it.id}\t${it.atMs}\t${it.status.name}\t${it.title.orEmpty()}\t${it.readText}\n" }.toByteArray(),
    )

    /** 다 쓴 뒤 이름을 바꿔서, 읽는 쪽이 반쯤 쓴 파일을 보지 않게. */
    private fun replace(target: File, bytes: ByteArray) {
        val temp = File(target.path + ".tmp")
        temp.writeBytes(bytes)
        Files.move(temp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
    }

    private fun clean(text: String) = text.replace(Regex("[\\t\\r\\n]+"), " ").trim()

    private fun photo(id: String) = File(dir, "$id.jpg")

    private fun featureFile(id: String) = File(dir, "$id.feat")

    private fun idOf(jpeg: ByteArray) = MessageDigest.getInstance("SHA-256").digest(jpeg).take(8).joinToString("") { "%02x".format(it) }

    private fun decode(jpeg: ByteArray): Mat? =
        Imgcodecs.imdecode(MatOfByte(*jpeg), Imgcodecs.IMREAD_GRAYSCALE).takeUnless { it.empty() }

    private companion object {
        val ID = Regex("[0-9a-f]{16}")
        /** 담기·잇기·버리기는 한 번에 하나씩. 화면마다 따로 만들어 써도 함께 쓴다. */
        val changing = Any()
    }
}
