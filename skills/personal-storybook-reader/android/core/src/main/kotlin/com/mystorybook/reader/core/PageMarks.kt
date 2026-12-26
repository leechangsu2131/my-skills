package com.mystorybook.reader.core

import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.sin

/** 녹음 하나의 책장 넘김 시각(ms). [byHand] 면 어른이 정한 것(`직접`), 아니면 PC 가 찾은 후보(`추정`). */
data class PageMarks(val durationMs: Long, val byHand: Boolean, val times: List<Long>) {
    /** 길이가 1초 넘게 다르면 다른 녹음이다. */
    fun fits(audioDurationMs: Long) = abs(durationMs - audioDurationMs) <= 1000

    companion object {
        /** 사람은 조금 늦게 누른다. 누른 시각을 이만큼 앞으로 당긴다. */
        const val TAP_LEAD_MS = 300L

        fun fromTaps(taps: List<Long>, durationMs: Long) =
            PageMarks(durationMs, true, taps.map { (it - TAP_LEAD_MS).coerceIn(0, durationMs) }.distinct().sorted())
    }
}

/**
 * [dir] 안의 `<녹음 파일 이름에서 .m4a 를 뺀 것>.tsv`. PC(page_gaps.py)와 함께 쓰는 모양(ISSUE-014):
 * 첫 줄 `v1<탭>녹음 길이<탭>직접|추정`, 다음 줄부터 시각 하나씩.
 */
class MarkStore(private val dir: File) {
    private fun file(audioName: String) = File(dir, audioName.removeSuffix(".m4a") + ".tsv")

    /** 표시가 없거나, 읽지 못하거나, 다른 녹음의 것이면 null. */
    fun load(audioName: String, durationMs: Long): PageMarks? = read(file(audioName))?.takeIf { it.fits(durationMs) }

    /** 같은 녹음의 `직접` 표시는 `추정`으로 덮지 않고 false. */
    fun save(audioName: String, marks: PageMarks): Boolean {
        if (!marks.byHand && load(audioName, marks.durationMs)?.byHand == true) return false
        dir.mkdirs()
        val target = file(audioName)
        val temp = File(target.path + ".tmp")
        val head = "v1\t${marks.durationMs}\t${if (marks.byHand) HAND else GUESS}\n"
        temp.writeText(head + marks.times.joinToString("") { "$it\n" }, Charsets.UTF_8)
        Files.move(temp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
        return true
    }

    fun delete(audioName: String) { file(audioName).delete() }

    private fun read(file: File): PageMarks? {
        if (!file.isFile) return null
        val lines = try { file.readLines(Charsets.UTF_8) } catch (_: java.io.IOException) { return null }
        val head = lines.firstOrNull()?.removePrefix("\uFEFF")?.split('\t') ?: return null
        if (head.size != 3 || head[0] != "v1" || (head[2] != HAND && head[2] != GUESS)) return null
        val duration = head[1].toLongOrNull() ?: return null
        val times = lines.drop(1).mapNotNull { it.trim().toLongOrNull() }.filter { it in 0..duration }
        return PageMarks(duration, head[2] == HAND, times.distinct().sorted())
    }

    private companion object { const val HAND = "직접"; const val GUESS = "추정" }
}

/**
 * 지난번 본 시각과 지금 시각 사이에 표시가 있으면 한 번만 true.
 * 틀기 시작할 때(처음부터·3초 앞부터)는 [start]. 멈췄다 이어 들을 때는 그대로 [reached] 를 부른다.
 */
class PageCue(private val times: List<Long>) {
    private var last = -1L

    fun start(fromMs: Long) { last = fromMs - 1 }

    /** 재생기의 시각이 살짝 뒤로 가도 되돌아가지 않는다(같은 표시가 두 번 울리지 않게). */
    fun reached(nowMs: Long): Boolean {
        if (nowMs <= last) return false
        val hit = times.any { it > last && it <= nowMs }
        last = nowMs
        return hit
    }
}

/** 넘김 소리. 파일 없이 만든다: 부드럽게 시작해 잦아드는 두 음(16비트, 한 채널). */
object Chime {
    const val SAMPLE_RATE = 22_050

    fun samples(): ShortArray = ShortArray(SAMPLE_RATE * 35 / 100) { i ->
        val t = i.toDouble() / SAMPLE_RATE
        val envelope = minOf(1.0, t / 0.015) * exp(-t * 11) * minOf(1.0, (0.35 - t) / 0.02)
        val wave = 0.7 * sin(2 * PI * 880 * t) + 0.3 * sin(2 * PI * 1320 * t)
        (wave * envelope * 0.18 * Short.MAX_VALUE).toInt().toShort()
    }
}
