package com.mystorybook.reader.core

import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class SheetPhotosTest {
    @Test fun `이름과 바이트를 보존하고 개수를 센다`() {
        val root = Files.createTempDirectory("sheet-photos").toFile()
        try {
            val photos = SheetPhotos(root)
            val bytes = byteArrayOf(0, -1, 12, 4)
            val first = photos.save(bytes, 1_735_689_600_123, 90)
            val second = photos.save(bytes, 1_735_689_600_123, 90)
            assertTrue(first.name.matches(Regex("[0-9]{8}-[0-9]{6}-[0-9]{3}_r90\\.jpg")))
            assertEquals(bytes.toList(), first.readBytes().toList())
            assertTrue(second.exists())
            assertEquals(2, photos.count())
            assertTrue(photos.delete(second.name))
            assertFalse(second.exists())
            assertEquals(1, photos.count())
            assertFalse(photos.delete("../other.jpg"))
        } finally { root.deleteRecursively() }
    }
}
