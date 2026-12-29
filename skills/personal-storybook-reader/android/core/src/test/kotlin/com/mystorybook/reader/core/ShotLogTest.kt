package com.mystorybook.reader.core

import org.opencv.core.Point
import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals

class ShotLogTest {
    @Test fun `원본과 귀퉁이를 남기고 오래된 것부터 지운다`() {
        val dir = Files.createTempDirectory("shots").toFile().resolve("shots")
        val log = ShotLog(dir, keep = 2)
        val corners = listOf(Point(1.4, 2.6), Point(10.0, 2.0), Point(10.0, 20.0), Point(1.0, 20.0))
        log.save("20261230-100000-000", byteArrayOf(1), "학생 책", "네모 그대로", null, null)
        log.save("20261230-100001-000", byteArrayOf(2), "사과", "배경 자름", corners, corners)
        log.save("20261230-100002-000", byteArrayOf(3), "콩\n사과", "손으로 맞춤", null, corners)
        assertEquals(listOf("20261230-100001-000.jpg", "20261230-100001-000.txt", "20261230-100002-000.jpg", "20261230-100002-000.txt"),
            dir.list()!!.sorted())
        assertEquals("title=콩 사과\nhow=손으로 맞춤\nauto=-\nused=1,3 10,2 10,20 1,20\n", dir.resolve("20261230-100002-000.txt").readText())
        dir.parentFile.deleteRecursively()
    }
}
