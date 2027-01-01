package com.mystorybook.reader

import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import com.mystorybook.reader.core.CoverCutter
import com.mystorybook.reader.core.CropQuad
import com.mystorybook.reader.core.SheetSplitter
import org.opencv.android.Utils
import org.opencv.core.Mat
import org.opencv.core.Point
import org.opencv.imgproc.Imgproc
import java.io.ByteArrayOutputStream

/**
 * 표지를 찍은 카메라 사진. 책은 화면의 네모보다 조금 클 수도 있어서 사진 전체를 들고 있는다.
 * 어른이 찍을 때는 [CropDialog] 로 귀퉁이를 확인한 뒤 저장한다.
 */
class CoverShot(val whole: Bitmap) {
    /** 화면의 네모 안 그대로. 어른이 [그대로] 를 눌렀을 때만 저장한다. */
    val box: Bitmap by lazy {
        val c = CropQuad.box(whole.width, whole.height, GUIDE.toDouble())
        Bitmap.createBitmap(whole, c[0].x.toInt(), c[0].y.toInt(), (c[2].x - c[0].x).toInt(), (c[2].y - c[0].y).toInt())
    }

    /** 저절로 자른 것. 못 찾으면 null — 어른이 보지 않고 저장하는 곳(아이 사진, T277)은 이때 저장하지 않는다. 1~2초 걸린다. */
    val cover: Bitmap? by lazy { find(whole)?.let { cut(whole, it) } }

    companion object {
        /** 화면의 네모가 사진에서 차지하는 비율. */
        const val GUIDE = .8f

        fun of(frame: Frame) = CoverShot(frame.color())

        /** 뒤의 바닥을 갈라 표지 귀퉁이 넷을 찾는다. 못 찾으면 null. 1~2초 걸릴 수 있어 화면 스레드에서 부르지 않는다. */
        fun find(photo: Bitmap): List<Point>? {
            val start = SystemClock.elapsedRealtime()
            val found = try { asMat(photo) { CoverCutter.find(it)?.corners } }
                catch (e: Exception) { Log.w(TAG, "배경을 자르지 못함", e); null }
            Log.i(TAG, "배경 자르기: ${if (found == null) "못 찾음" else "찾음"} · ${SystemClock.elapsedRealtime() - start}ms")
            return found
        }

        /** 귀퉁이 넷(왼쪽 위부터 시계 방향) 안을 반듯하게 편 그림. */
        fun cut(photo: Bitmap, corners: List<Point>): Bitmap = asMat(photo) { bgr ->
            val flat = SheetSplitter.cut(bgr, SheetSplitter.Quad(corners))
            try {
                Imgproc.cvtColor(flat, flat, Imgproc.COLOR_BGR2RGBA)
                Bitmap.createBitmap(flat.cols(), flat.rows(), Bitmap.Config.ARGB_8888).also { Utils.matToBitmap(flat, it) }
            } finally { flat.release() }
        }

        fun jpeg(bitmap: Bitmap): ByteArray =
            ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.JPEG, 92, it) }.toByteArray()

        private fun <T> asMat(photo: Bitmap, use: (Mat) -> T): T {
            val m = Mat()
            try {
                Utils.bitmapToMat(photo, m)
                Imgproc.cvtColor(m, m, Imgproc.COLOR_RGBA2BGR)
                return use(m)
            } finally { m.release() }
        }
    }
}
