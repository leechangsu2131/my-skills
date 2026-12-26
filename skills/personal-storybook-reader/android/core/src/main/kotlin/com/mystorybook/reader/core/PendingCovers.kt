package com.mystorybook.reader.core

import java.io.File

/**
 * 잘랐지만 아직 이름을 못 붙인 표지. [dir] 안에 `<id>.jpg`. 뼈대만 있음 — T267 이 채운다.
 * 이름은 폰에서 고르거나, 집 PC 가 `<id>.title`(UTF-8 한 줄)을 넣어 주면 앱이 [applyTitles] 로 등록한다.
 */
class PendingCovers(private val dir: File) {
    data class Pending(val id: String, val photo: File)

    /** 찍은 차례대로. */
    fun list(): List<Pending> = emptyList()

    fun add(jpeg: ByteArray): Pending = TODO("T267")

    fun drop(id: String) { TODO("T267") }

    /** 됨이면 여기서 지우고 true. 흐려서 못 쓰면 그대로 두고 false. */
    fun register(id: String, title: String, covers: CoverStore): Boolean = TODO("T267")

    /** `<id>.title` 이 있는 것을 모두 등록하고 등록한 수를 돌려준다. */
    fun applyTitles(covers: CoverStore): Int = 0
}
