package com.mystorybook.reader

import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import com.mystorybook.reader.core.CoverCutter
import com.mystorybook.reader.core.SheetSplitter
import org.opencv.android.Utils
import org.opencv.core.Mat
import org.opencv.imgproc.Imgproc
import java.io.ByteArrayOutputStream

/**
 * 표지로 기억할 사진. [cover] 는 뒤의 바닥을 잘라 낸 것(못 찾으면 null), [box] 는 화면의 네모 안 그대로.
 * 책은 네모보다 조금 클 수도 있어서 카메라 사진 전체에서 찾는다.
 */
class CoverShot(val cover: Bitmap?, val box: Bitmap) {
    val best get() = cover ?: box

    companion object {
        /** 화면의 네모가 사진에서 차지하는 비율. */
        const val GUIDE = .8f

        /** 폰에서 1~2초 걸릴 수 있다. 화면 스레드에서 부르지 않는다. [onBox] 는 자르기 전에 먼저 받는 네모 사진. */
        fun of(frame: Frame, onBox: (Bitmap) -> Unit = {}): CoverShot {
            val whole = frame.color()
            val w = (whole.width * GUIDE).toInt(); val h = (whole.height * GUIDE).toInt()
            val box = Bitmap.createBitmap(whole, (whole.width - w) / 2, (whole.height - h) / 2, w, h)
            onBox(box)
            val start = SystemClock.elapsedRealtime()
            val cover = try { cut(whole) } catch (e: Exception) { Log.w(TAG, "배경을 자르지 못함", e); null }
            Log.i(TAG, "배경 자르기: ${if (cover == null) "못 찾음" else "${cover.width}×${cover.height}"} · ${SystemClock.elapsedRealtime() - start}ms")
            return CoverShot(cover, box)
        }

        fun jpeg(bitmap: Bitmap): ByteArray =
            ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.JPEG, 92, it) }.toByteArray()

        private fun cut(whole: Bitmap): Bitmap? {
            val photo = Mat()
            try {
                Utils.bitmapToMat(whole, photo)
                Imgproc.cvtColor(photo, photo, Imgproc.COLOR_RGBA2BGR)
                val quad = CoverCutter.find(photo) ?: return null
                val flat = SheetSplitter.cut(photo, quad)
                try {
                    Imgproc.cvtColor(flat, flat, Imgproc.COLOR_BGR2RGBA)
                    return Bitmap.createBitmap(flat.cols(), flat.rows(), Bitmap.Config.ARGB_8888).also { Utils.matToBitmap(flat, it) }
                } finally { flat.release() }
            } finally { photo.release() }
        }
    }
}
