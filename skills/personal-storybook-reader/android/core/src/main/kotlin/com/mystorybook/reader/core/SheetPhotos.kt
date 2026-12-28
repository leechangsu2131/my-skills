package com.mystorybook.reader.core

import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 원본 여러 권 사진의 안전한 저장과 마지막 사진 삭제. */
class SheetPhotos(private val directory: File) {
    fun save(bytes: ByteArray, timestamp: Long, rotationDegrees: Int): File {
        require(rotationDegrees in setOf(0, 90, 180, 270))
        check(directory.isDirectory || directory.mkdirs()) { "사진 폴더를 만들지 못함" }
        val format = SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.ROOT)
        var uniqueTimestamp = timestamp
        var target: File
        do {
            val stamp = format.format(Date(uniqueTimestamp))
            target = File(directory, "${stamp}_r${rotationDegrees}.jpg")
            uniqueTimestamp++
        } while (target.exists())
        val temp = File(directory, target.name + ".tmp")
        try {
            FileOutputStream(temp).use { it.write(bytes); it.fd.sync() }
            check(temp.renameTo(target)) { "사진 이름을 바꾸지 못함" }
            return target
        } finally { if (temp.exists()) temp.delete() }
    }

    fun count(): Int = directory.listFiles()?.count { it.isFile && it.name.endsWith(".jpg") } ?: 0

    fun delete(name: String): Boolean {
        if (!Regex("[0-9]{8}-[0-9]{6}-[0-9]{3}(?:-[0-9]+)?_r(?:0|90|180|270)\\.jpg").matches(name)) return false
        return File(directory, name).delete()
    }
}
