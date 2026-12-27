package com.mystorybook.reader.core

import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfByte
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Rect
import org.opencv.core.Scalar
import org.opencv.core.Size
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import java.nio.file.Files
import java.util.stream.Collectors
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

/** 가짜 바닥 사진(4032×3024)에 도형으로 그린 표지를 놓고 시험한다. 진짜 표지·사진은 저장소에 두지 않는다. */
class SheetSplitterTest {
    companion object {
        init { nu.pattern.OpenCV.loadLocally() }
        private const val W = 4032
        private const val H = 3024
    }

    private class Book(val kind: String, val art: Mat, val at: Array<Point>)

    private fun color(r: Random, from: Int = 0, to: Int = 255) =
        Scalar(r.nextInt(from, to).toDouble(), r.nextInt(from, to).toDouble(), r.nextInt(from, to).toDouble())

    private fun shapes(m: Mat, r: Random, x0: Int, y0: Int, x1: Int, y1: Int, n: Int) {
        val part = m.submat(Rect(x0, y0, x1 - x0, y1 - y0))
        val w = m.cols()
        repeat(n) {
            val p = Point(r.nextInt(part.cols()).toDouble(), r.nextInt(part.rows()).toDouble())
            val size = r.nextInt(w / 40, w / 12)
            if (r.nextBoolean()) Imgproc.circle(part, p, size, color(r), -1)
            else Imgproc.rectangle(part, p, Point(p.x + size, p.y + size * 1.4), color(r), -1)
        }
        part.release()
    }

    /** plain: 가득 찬 그림 · white/frame: 흰 표지 안의 네모 그림 · band: 위아래가 다른 색. */
    private fun art(r: Random, w: Int, h: Int, kind: String): Mat {
        val framed = kind == "white" || kind == "frame"
        val m = Mat(h, w, CvType.CV_8UC3, if (kind == "white") Scalar(228.0, 228.0, 228.0) else color(r, 30, 230))
        when {
            framed -> {
                val x0 = (w * .13).toInt(); val y0 = (h * .27).toInt(); val x1 = (w * .87).toInt(); val y1 = (h * .86).toInt()
                Imgproc.rectangle(m, Point(x0.toDouble(), y0.toDouble()), Point(x1.toDouble(), y1.toDouble()), color(r, 40, 200), -1)
                shapes(m, r, x0, y0, x1, y1, 45)
                for (i in 0 until 6) Imgproc.circle(m, Point(w * (.2 + .12 * i), h * .14), (w * .045).toInt(), color(r, 0, 150), -1)
            }
            kind == "band" -> {
                Imgproc.rectangle(m, Point(0.0, h * .55), Point(w.toDouble(), h.toDouble()), color(r, 30, 230), -1)
                shapes(m, r, 0, 0, w, h, 50)
            }
            else -> shapes(m, r, (w * .04).toInt(), (h * .04).toInt(), (w * .96).toInt(), (h * .96).toInt(), 60)
        }
        return m
    }

    /** 고른 잡음을 [cols]×[rows] 로 만들어 사진 크기로 늘린 것(세 채널 같은 값). */
    private fun noise(cols: Int, rows: Int, amp: Double): Mat {
        val small = Mat(rows, cols, CvType.CV_32F); Core.randn(small, 0.0, amp)
        val big = Mat(); Imgproc.resize(small, big, Size(W.toDouble(), H.toDouble()), 0.0, 0.0, Imgproc.INTER_CUBIC)
        val out = Mat(); Core.merge(listOf(big, big, big), out)
        small.release(); big.release()
        return out
    }

    private fun floorOf(kind: String, r: Random): Mat {
        val (base, grain) = when (kind) {
            "white" -> Scalar(212.0, 215.0, 216.0) to noise(W / 200, H / 200, 3.0)
            "wood" -> Scalar(95.0, 150.0, 195.0) to noise(W / 300, H / 6, 14.0)
            "wood2" -> Scalar(95.0, 150.0, 195.0) to noise(W / 6, H / 300, 14.0)
            "blanket" -> Scalar(170.0, 190.0, 215.0) to noise(W / 60, H / 60, 4.0)
            else -> Scalar(75.0, 80.0, 85.0) to noise(W / 25, H / 25, 5.0)
        }
        val f = Mat(H, W, CvType.CV_32FC3, base)
        Core.add(f, grain, f); grain.release()
        if (kind == "blanket") for (y in 0 until H step 260) for (x in 0 until W step 260)
            Imgproc.circle(f, Point((x + 130 * ((y / 260) % 2)).toDouble(), y.toDouble()), 45, Scalar(150.0, 165.0, 200.0), -1)
        if (kind.startsWith("wood")) {
            var at = r.nextInt(100, 500)
            val end = if (kind == "wood") H else W
            while (at + 8 < end) {
                val seam = f.submat(if (kind == "wood") Rect(0, at, W, 8) else Rect(at, 0, 8, H))
                Core.subtract(seam, Scalar(45.0, 45.0, 45.0), seam); seam.release()
                at += 520
            }
        }
        return f
    }

    private fun tilted(r: Random, cx: Double, cy: Double, w: Double, h: Double): Array<Point> {
        val a = Math.toRadians(r.nextDouble(-18.0, 18.0))
        return listOf(-w / 2 to -h / 2, w / 2 to -h / 2, w / 2 to h / 2, -w / 2 to h / 2).map { (x, y) ->
            Point(cx + x * cos(a) - y * sin(a) + r.nextDouble(-.02, .02) * w, cy + x * sin(a) + y * cos(a) + r.nextDouble(-.02, .02) * w)
        }.toTypedArray()
    }

    private fun straight(x: Double, y: Double, w: Double, h: Double) =
        arrayOf(Point(x, y), Point(x + w, y), Point(x + w, y + h), Point(x, y + h))

    /** 모서리가 둥근 보드북과 옅은 그림자를 바닥 [floor] 에 얹는다. */
    private fun place(r: Random, floor: Mat, art: Mat, at: Array<Point>) {
        val w = art.cols(); val h = art.rows()
        val box = Rect(
            max(0, at.minOf { it.x }.toInt() - 60), max(0, at.minOf { it.y }.toInt() - 60), 0, 0,
        ).also {
            it.width = min(W, at.maxOf { p -> p.x }.toInt() + 60) - it.x
            it.height = min(H, at.maxOf { p -> p.y }.toInt() + 60) - it.y
        }
        val roi = floor.submat(box)
        val size = box.size()
        val from = MatOfPoint2f(Point(0.0, 0.0), Point(w.toDouble(), 0.0), Point(w.toDouble(), h.toDouble()), Point(0.0, h.toDouble()))
        val to = MatOfPoint2f(*at.map { Point(it.x - box.x, it.y - box.y) }.toTypedArray())
        val m = Imgproc.getPerspectiveTransform(from, to)

        val round = (min(w, h) * r.nextDouble(.02, .08)).toInt()
        val shape = Mat.zeros(h, w, CvType.CV_8U)
        Imgproc.rectangle(shape, Point(round.toDouble(), 0.0), Point(w - 1.0 - round, h - 1.0), Scalar(255.0), -1)
        Imgproc.rectangle(shape, Point(0.0, round.toDouble()), Point(w - 1.0, h - 1.0 - round), Scalar(255.0), -1)
        for (x in listOf(round, w - 1 - round)) for (y in listOf(round, h - 1 - round))
            Imgproc.circle(shape, Point(x.toDouble(), y.toDouble()), round, Scalar(255.0), -1)
        val bytes = Mat(); Imgproc.warpPerspective(shape, bytes, m, size)
        val alpha = Mat(); bytes.convertTo(alpha, CvType.CV_32F, 1.0 / 255)

        fun off() = r.nextDouble(10.0, 28.0) * if (r.nextBoolean()) 1 else -1
        val move = Mat(2, 3, CvType.CV_32F).also { it.put(0, 0, floatArrayOf(1f, 0f, off().toFloat(), 0f, 1f, off().toFloat())) }
        val shadow = Mat(); Imgproc.warpAffine(alpha, shadow, move, size)
        Imgproc.GaussianBlur(shadow, shadow, Size(0.0, 0.0), 9.0)

        val pic8 = Mat(); Imgproc.warpPerspective(art, pic8, m, size, Imgproc.INTER_LINEAR, Core.BORDER_REPLICATE, Scalar(0.0))
        val pic = Mat(); pic8.convertTo(pic, CvType.CV_32F)
        val a3 = Mat(); Core.merge(listOf(alpha, alpha, alpha), a3)
        val s3 = Mat(); Core.merge(listOf(shadow, shadow, shadow), s3)
        val keep = Mat(); Core.subtract(Mat(size, CvType.CV_32FC3, Scalar(1.0, 1.0, 1.0)), a3, keep)
        // floor *= 1 - .28 * shadow * (1 - alpha); floor = floor * (1 - alpha) + pic * alpha
        val dim = Mat(); Core.multiply(s3, keep, dim, .28)
        Core.subtract(Mat(size, CvType.CV_32FC3, Scalar(1.0, 1.0, 1.0)), dim, dim)
        Core.multiply(roi, dim, roi)
        Core.multiply(roi, keep, roi)
        Core.multiply(pic, a3, pic)
        Core.add(roi, pic, roi)
        listOf(roi, from, to, m, shape, bytes, alpha, move, shadow, pic8, pic, a3, s3, keep, dim).forEach { it.release() }
    }

    /** 기운 조명과 알갱이 잡음을 얹어 사진으로. */
    private fun shoot(r: Random, floor: Mat): Mat {
        val angle = r.nextDouble(6.28); val strength = r.nextDouble(.04, .12)
        val lw = 64; val lh = 48
        val values = FloatArray(lw * lh) {
            (1 + strength * ((it % lw / (lw - 1.0) - .5) * cos(angle) + (it / lw / (lh - 1.0) - .5) * sin(angle)) * 2).toFloat()
        }
        val small = Mat(lh, lw, CvType.CV_32F).also { it.put(0, 0, values) }
        val light = Mat(); Imgproc.resize(small, light, Size(W.toDouble(), H.toDouble()))
        val l3 = Mat(); Core.merge(listOf(light, light, light), l3)
        Core.multiply(floor, l3, floor)
        val grain = noise(W / 2, H / 2, 3.0); Core.add(floor, grain, floor)
        val out = Mat(); floor.convertTo(out, CvType.CV_8UC3)
        listOf(small, light, l3, grain, floor).forEach { it.release() }
        return out
    }

    /** 4~6권을 세 칸 두 줄에 띄워 놓은 사진. */
    private fun sheet(seed: Int): Triple<String, Mat, List<Book>> {
        val r = Random(seed); Core.setRNGSeed(seed + 1)
        val ground = listOf("white", "wood", "dark", "blanket", "white", "wood2")[seed % 6]
        val floor = floorOf(ground, r)
        val cells = (0 until 6).shuffled(r).take(r.nextInt(4, 7))
        val books = cells.mapIndexed { i, cell ->
            val w = r.nextDouble(720.0, 1000.0); val h = w * r.nextDouble(.82, 1.32)
            val cx = W / 3.0 * (cell % 3 + .5) + r.nextDouble(-40.0, 40.0)
            val cy = H / 2.0 * (cell / 3 + .5) + r.nextDouble(-30.0, 30.0)
            val kind = if (ground == "white" && i == 0) "white" else listOf("plain", "frame", "white", "band", "plain")[r.nextInt(5)]
            val art = art(r, w.toInt(), h.toInt(), kind)
            val at = tilted(r, cx, cy, w, h)
            place(r, floor, art, at)
            Book(kind, art, at)
        }
        return Triple(ground, shoot(r, floor), books)
    }

    private fun iou(a: Array<Point>, b: List<Point>): Double {
        val x = MatOfPoint2f(*a); val y = MatOfPoint2f(*b.toTypedArray()); val out = Mat()
        val both = Imgproc.intersectConvexConvex(x, y, out).toDouble()
        val total = Imgproc.contourArea(x) + Imgproc.contourArea(y) - both
        x.release(); y.release(); out.release()
        return both / total
    }

    /** 어느 책과도 맞지 않는 조각. */
    private fun junk(found: List<SheetSplitter.Quad>, books: List<Array<Point>>) =
        found.count { q -> books.none { iou(it, q.corners) >= .85 } }

    private fun has(found: List<SheetSplitter.Quad>, at: Array<Point>) = found.any { iou(at, it.corners) >= .85 }

    @Test fun `가짜 사진 30장에서 95퍼센트 넘게 찾고 책 아닌 조각이 없다`() {
        var total = 0; var hit = 0; var wrong = 0; var ms = 0L
        val missed = ArrayList<String>()
        // 사진 만들기가 찾기보다 오래 걸려 몇 장씩 함께 만든다(난수는 스레드마다 따로라 결과는 같다).
        for (some in (0 until 30).chunked(Runtime.getRuntime().availableProcessors().coerceIn(1, 4))) {
            val made = some.parallelStream().map { it to sheet(it) }.collect(Collectors.toList())
            for ((seed, scene) in made) {
                val (ground, photo, books) = scene
                val start = System.nanoTime()
                val found = SheetSplitter.find(photo)
                ms += (System.nanoTime() - start) / 1_000_000
                total += books.size
                for (b in books) if (has(found, b.at)) hit++ else missed += "사진 $seed($ground) ${b.kind}"
                val bad = junk(found, books.map { it.at })
                if (bad > 0) missed += "사진 $seed($ground) 조각 $bad"
                wrong += bad
                photo.release(); books.forEach { it.art.release() }
            }
        }
        println("30장 · 책 ${total}권 중 ${hit}권 (${"%.1f".format(hit * 100.0 / total)}%) · 조각 $wrong · 한 장 평균 ${ms / 30}ms\n못 찾음: $missed")
        assertEquals(0, wrong, "$missed")
        assertTrue(hit >= total * .95, "찾음 $hit/$total: $missed")
    }

    @Test fun `붙거나 겹친 두 권은 하나로 묶지 않고 잘린 책은 버린다`() {
        var lone = 0
        for ((n, ground) in listOf("white", "wood", "dark", "blanket").withIndex()) {
            // (둘째 책 폭, 높이, 틈): 같은 크기 · 작은 책 · 겹침 · 좁고 긴 책 둘(합쳐도 책 비율)
            for ((i, pair) in listOf(
                intArrayOf(900, 1050, 0), intArrayOf(700, 800, 0), intArrayOf(900, 1050, -120), intArrayOf(700, 1050, 0),
            ).withIndex()) {
                val r = Random(100 + n * 10 + i); Core.setRNGSeed(100 + n * 10 + i)
                val floor = floorOf(ground, r)
                val firstWidth = if (i == 3) 700.0 else 900.0
                val spots = listOf(
                    tilted(r, 900.0, 800.0, 900.0, 1050.0),
                    straight(1400.0, 1800.0, firstWidth, 1050.0),
                    straight(1400.0 + firstWidth + pair[2], 1800.0, pair[0].toDouble(), pair[1].toDouble()),
                    tilted(r, W - 250.0, 1000.0, 900.0, 1050.0),   // 오른쪽에서 잘림
                )
                for ((k, at) in spots.withIndex()) {
                    val w = if (k == 1) firstWidth.toInt() else if (k == 2) pair[0] else 900
                    place(r, floor, art(r, w, if (k == 2) pair[1] else 1050, "plain"), at)
                }
                val photo = shoot(r, floor)
                val found = SheetSplitter.find(photo)
                // 붙은 두 권은 저마다 찾아지면 괜찮지만, 둘을 묶은 조각은 안 된다. 잘린 책은 어떤 조각도 안 된다.
                assertEquals(0, junk(found, spots.take(3)), "$ground $i: ${found.map { it.corners }}")
                if (has(found, spots[0])) lone++
                photo.release()
            }
        }
        assertTrue(lone >= 15, "같은 사진의 떨어진 책 $lone/16")
    }

    @Test fun `빈 바닥에서는 아무것도 내놓지 않는다`() {
        for ((n, ground) in listOf("white", "wood", "wood2", "dark", "blanket").withIndex()) {
            val r = Random(n); Core.setRNGSeed(n + 1)
            val photo = shoot(r, floorOf(ground, r))
            assertEquals(emptyList(), SheetSplitter.find(photo), ground)
            photo.release()
        }
        assertEquals(emptyList(), SheetSplitter.find(Mat(100, 100, CvType.CV_8UC3, Scalar(0.0, 0.0, 0.0))))
    }

    @Test fun `윗줄 왼쪽부터 차례로, 모서리는 왼쪽 위부터 시계 방향, 원본에서 편다`() {
        val r = Random(7); Core.setRNGSeed(7)
        val floor = floorOf("dark", r)
        val spots = listOf(2900.0 to 500.0, 500.0 to 450.0, 600.0 to 1900.0, 2400.0 to 1950.0)
            .map { (x, y) -> straight(x, y, 700.0, 900.0) }
        spots.forEach { place(r, floor, art(r, 700, 900, "plain"), it) }
        val photo = shoot(r, floor)
        val found = SheetSplitter.find(photo)
        assertEquals(4, found.size)
        listOf(1, 0, 2, 3).forEachIndexed { n, i ->
            for (k in 0 until 4) {
                val p = found[n].corners[k]; val t = spots[i][k]
                assertTrue(kotlin.math.hypot(p.x - t.x, p.y - t.y) < 25, "책 $n 모서리 $k: $p / $t")
            }
        }
        val flat = SheetSplitter.cut(photo, found[0])
        assertEquals(700.0, flat.cols().toDouble(), 20.0)
        assertEquals(900.0, flat.rows().toDouble(), 20.0)
        assertEquals(3, flat.channels())
        flat.release(); photo.release()
    }

    @Test fun `잘라 낸 표지를 등록하면 그 책을 알아본다`() {
        val dir = Files.createTempDirectory("낱장").toFile()
        val store = CoverStore(dir)
        val originals = ArrayList<Pair<String, Mat>>()
        for (seed in 0 until 3) {
            val (_, photo, books) = sheet(seed)
            for (quad in SheetSplitter.find(photo)) {
                val book = books.first { iou(it.at, quad.corners) >= .85 }
                val title = "책 $seed-${books.indexOf(book)}"
                val flat = SheetSplitter.cut(photo, quad)
                val jpeg = MatOfByte().also { Imgcodecs.imencode(".jpg", flat, it) }
                assertNotNull(store.add(title, jpeg.toArray()), title)
                originals += title to book.art
                flat.release(); jpeg.release()
            }
            photo.release()
        }
        assertTrue(originals.size >= 10, "${originals.size}")
        val matcher = store.matcher()
        for ((n, pair) in originals.withIndex()) {
            val (title, art) = pair
            // 나중에 그 책을 비스듬히 들어 보여 준 사진.
            val r = Random(n); val view = Mat()
            val gray = Mat(); Imgproc.cvtColor(art, gray, Imgproc.COLOR_BGR2GRAY)
            val w = art.cols().toDouble(); val h = art.rows().toDouble()
            fun j() = r.nextDouble(-40.0, 40.0)
            val from = MatOfPoint2f(Point(0.0, 0.0), Point(w, 0.0), Point(w, h), Point(0.0, h))
            val th = 660.0; val tw = th * w / h; val left = 640 - tw / 2   // 책의 가로세로 비율은 그대로
            val to = MatOfPoint2f(Point(left + j(), 120 + j()), Point(left + tw + j(), 140 + j()), Point(left + tw - 20 + j(), 140 + th + j()), Point(left - 20 + j(), 120 + th + j()))
            val m = Imgproc.getPerspectiveTransform(from, to)
            Imgproc.warpPerspective(gray, view, m, Size(1280.0, 960.0), Imgproc.INTER_LINEAR, Core.BORDER_CONSTANT, Scalar(120.0))
            assertEquals(title, matcher.identify(view).title)
            listOf(view, gray, from, to, m).forEach { it.release() }
        }
        dir.deleteRecursively()
    }
}
