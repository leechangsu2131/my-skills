package com.mystorybook.reader.core

import org.opencv.core.Mat
import org.opencv.core.Point

/**
 * 책 여러 권을 바닥에 펼쳐 놓고 위에서 찍은 사진 한 장에서 표지를 하나씩 찾는다. 뼈대만 있음 — T266 이 채운다.
 * 엉뚱한 조각을 내놓는 것보다 못 찾는 쪽이 낫다(못 찾은 책은 다시 찍으면 된다).
 */
object SheetSplitter {
    /** 표지 네 모서리. 사진 속 자리(픽셀), 왼쪽 위부터 시계 방향. */
    data class Quad(val corners: List<Point>) { init { require(corners.size == 4) } }

    /** [photo] 는 BGR 컬러. 윗줄 왼쪽부터 차례로. 없으면 빈 목록. */
    fun find(photo: Mat): List<Quad> = emptyList()

    /** 비스듬한 표지를 반듯하게 편 그림(BGR). 다 쓰면 release. */
    fun cut(photo: Mat, quad: Quad): Mat = TODO("T266")
}
