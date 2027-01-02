package com.mystorybook.reader.core

import java.text.Normalizer

/**
 * 표지에서 읽은 글자 줄 → 녹음 제목 하나 또는 모름(null).
 * 엉뚱한 책을 트는 것이 '모름'보다 나쁘므로, 제목이 거의 다 읽히고 2등과 차이가 뚜렷할 때만 답한다.
 * 문턱들은 처음 값이다(진짜 표지로 재서 다시 정한다 — T271).
 */
object TitleMatcher {
    /** 읽은 줄과 그 글자 높이. 위에서 아래 차례로 넘긴다. 큰 글자일수록 제목일 가능성이 높다. */
    data class Line(val text: String, val height: Int)

    private const val MIN_SCORE = 0.85   // 자모로 풀어 견줌: 12자모 제목이면 한 자모 틀림까지
    private const val MIN_MARGIN = 0.10
    private const val SHORT_KEY = 2      // 이 글자 수 이하 제목은 똑같아야 함
    private const val BIG = 0.5          // 가장 큰 글자의 절반 이상이어야 제목으로 봄
    private const val MAX_JOIN = 3       // 제목이 나뉘어 적힌 줄 수
    private const val LEFT_OVER = 0.7    // 맞춘 글자 높이의 이 비율 이상인 줄이 남으면 다른 책 제목의 일부일 수 있음

    private class Piece(val key: String, val height: Int, val lines: List<Int>)
    private class Found(val title: String, val key: String, val score: Double, val piece: Piece)

    fun match(lines: List<Line>, titles: List<String>): String? {
        val read = lines.map { Line(Titles.key(it.text), it.height) }.filter { it.text.isNotEmpty() }
        if (read.isEmpty()) return null
        val tallest = read.maxOf { it.height }
        val big = read.indices.filter { read[it].height >= tallest * BIG }
        // 차례대로 이어 붙인 1~3줄. 큰 글자만 따로 이어 붙인 것도 본다(사이에 작은 글이 낀 제목).
        val pieces = (windows(read.indices.toList()) + windows(big)).distinct().map { at ->
            Piece(at.joinToString("") { read[it].text }, at.maxOf { read[it].height }, at)
        }.filter { it.height >= tallest * BIG }
        val alone = read.map { it.text }.filter { text -> text.all { it.isDigit() } }.toSet()

        val keys = titles.associateWith(Titles::key).filterValues { it.isNotEmpty() }
        val found = keys.mapNotNull { (title, key) -> best(title, key, pieces, alone) }
            .sortedWith(compareByDescending<Found> { it.score }.thenByDescending { it.key.length })
        var top = found.firstOrNull() ?: return null
        if (top.score < MIN_SCORE) return null

        // '아기 오리' 와 '아기 오리 삼형제' 가 다 맞으면, 읽은 글을 더 많이 설명하는 긴 쪽.
        found.filter { it.score >= MIN_SCORE && it.key != top.key && top.key in it.key }
            .maxByOrNull { it.key.length }?.let { top = it }
        // 다른 제목의 일부이기도 한 제목인데 큰 글자가 남아 있으면, 뒷부분을 못 읽은 것일 수 있다.
        val partOfAnother = keys.values.any { it != top.key && top.key in it }
        if (partOfAnother && big.any { it !in top.piece.lines && !read[it].text.all(Char::isDigit) }) return null

        val rival = found.firstOrNull { it.key != top.key && it.key !in top.key }
        if (rival != null && top.score - rival.score < MIN_MARGIN) return null
        // 녹음 없는 책의 긴 제목 가운데 한 줄만 맞은 것일 수 있다(숫자만인 줄은 전집 번호라 뺀다).
        val leftOver = read.indices.any { at ->
            at !in top.piece.lines && read[at].height >= top.piece.height * LEFT_OVER && !read[at].text.all(Char::isDigit)
        }
        if (leftOver) return null
        return top.title
    }

    private fun windows(at: List<Int>): List<List<Int>> =
        (1..MAX_JOIN).flatMap { size -> if (at.size < size) emptyList() else at.windowed(size) }

    /** 이 제목에 가장 잘 맞는 줄 묶음. 권 번호가 다르면 아무리 비슷해도 아니다. */
    private fun best(title: String, key: String, pieces: List<Piece>, alone: Set<String>): Found? {
        val jamo = jamo(key)
        val numbers = numbers(key)
        var result: Found? = null
        for (piece in pieces) {
            val here = numbers(piece.key)
            val sameNumbers = here == numbers ||
                (here.isEmpty() && numbers.size == 1 && numbers[0] in alone)
            if (!sameNumbers) continue
            if (key.length <= SHORT_KEY && piece.key != key) continue
            val other = jamo(piece.key)
            val longest = maxOf(jamo.length, other.length)
            // 길이 차이만으로 문턱을 못 넘으면 셈하지 않는다.
            if (kotlin.math.abs(jamo.length - other.length) > longest * 0.3) continue
            val score = 1.0 - distance(jamo, other).toDouble() / longest
            val old = result
            if (old == null || score > old.score) result = Found(title, key, score, piece)
        }
        return result
    }

    private fun jamo(key: String): String = Normalizer.normalize(key, Normalizer.Form.NFD)

    private fun numbers(key: String): List<String> = Regex("\\d+").findAll(key).map { it.value }.toList()

    internal fun distance(a: String, b: String): Int {   // SpokenTitle 도 같은 셈을 쓴다
        var above = IntArray(b.length + 1) { it }
        var row = IntArray(b.length + 1)
        for (i in 1..a.length) {
            row[0] = i
            for (j in 1..b.length) {
                val change = above[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1
                row[j] = minOf(change, above[j] + 1, row[j - 1] + 1)
            }
            val swap = above
            above = row
            row = swap
        }
        return above[b.length]
    }
}
