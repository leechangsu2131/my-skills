package com.mystorybook.reader.core

import org.opencv.core.Point
import java.io.File
import kotlin.math.roundToInt

/**
 * 표지를 찍은 원본과 귀퉁이를 폰 안에 조금 남겨, 저절로 자르기가 어디서 틀리는지 볼 수 있게 한다(→ ISSUE-018).
 * 아이나 방이 찍힐 수 있으니 PC 로 가져오기 전에 선생님께 여쭌다. 새 것부터 [keep] 장만 둔다.
 */
class ShotLog(private val dir: File, private val keep: Int = 40) {
    /**
     * [name] 은 찍은 시각(늦은 것이 뒤에 온다). `<name>.jpg` 와 `<name>.txt` 를 쓴다.
     * [auto] 는 저절로 찾은 귀퉁이, [used] 는 자를 때 쓴 귀퉁이. 없으면 `-`.
     */
    @Synchronized fun save(name: String, jpeg: ByteArray, title: String, how: String, auto: List<Point>?, used: List<Point>?) {
        dir.mkdirs()
        File(dir, "$name.jpg").writeBytes(jpeg)
        File(dir, "$name.txt").writeText("title=${oneLine(title)}\nhow=${oneLine(how)}\nauto=${text(auto)}\nused=${text(used)}\n")
        dir.listFiles().orEmpty().filter { it.name.endsWith(".jpg") }.sortedBy { it.name }.dropLast(keep).forEach {
            File(dir, it.name.removeSuffix(".jpg") + ".txt").delete()
            it.delete()
        }
    }

    private fun oneLine(s: String) = s.replace(Regex("[\\r\\n]"), " ")

    private fun text(corners: List<Point>?) = corners?.joinToString(" ") { "${it.x.roundToInt()},${it.y.roundToInt()}" } ?: "-"
}
