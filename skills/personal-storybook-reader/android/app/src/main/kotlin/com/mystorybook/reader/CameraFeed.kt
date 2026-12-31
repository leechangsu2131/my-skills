package com.mystorybook.reader

import android.graphics.Bitmap
import android.graphics.Matrix
import android.util.Size
import androidx.camera.core.AspectRatio
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import java.util.concurrent.Executors

/**
 * 카메라 화면을 보여 주면서 사진을 하나씩 [onFrame] 에 넘긴다(따로 도는 스레드, 바로 세운 방향, 거울 아님).
 * 앞 사진 처리가 끝나야 다음 것이 온다. 미리보기와 사진이 모두 3:4 라서 화면의 네모와 사진 속 자리가 같다.
 */
class CameraFeed(private val owner: LifecycleOwner, private val view: PreviewView, private val onFrame: (Frame) -> Unit) {
    private val worker = Executors.newSingleThreadExecutor()
    private var provider: ProcessCameraProvider? = null
    @Volatile private var closed = false

    fun start(front: Boolean, onError: (Exception) -> Unit) {
        view.scaleType = PreviewView.ScaleType.FIT_CENTER
        val future = ProcessCameraProvider.getInstance(view.context)
        future.addListener({
            if (closed) return@addListener
            try {
                val cameras = future.get().also { provider = it }
                val wanted = if (front) CameraSelector.DEFAULT_FRONT_CAMERA else CameraSelector.DEFAULT_BACK_CAMERA
                val other = if (front) CameraSelector.DEFAULT_BACK_CAMERA else CameraSelector.DEFAULT_FRONT_CAMERA
                val ratio = AspectRatioStrategy(AspectRatio.RATIO_4_3, AspectRatioStrategy.FALLBACK_RULE_AUTO)
                val preview = Preview.Builder()
                    .setResolutionSelector(ResolutionSelector.Builder().setAspectRatioStrategy(ratio).build())
                    .build().also { it.surfaceProvider = view.surfaceProvider }
                val analysis = ImageAnalysis.Builder()
                    .setResolutionSelector(
                        ResolutionSelector.Builder().setAspectRatioStrategy(ratio)
                            .setResolutionStrategy(ResolutionStrategy(Size(1280, 960), ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER)).build()
                    )
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .build()
                analysis.setAnalyzer(worker) { image -> image.use {
                        try { if (!closed) onFrame(Frame(it)) } catch (e: Exception) { android.util.Log.e(TAG, "사진 처리 실패", e) }
                    } }
                cameras.unbindAll()
                cameras.bindToLifecycle(owner, if (cameras.hasCamera(wanted)) wanted else other, preview, analysis)
            } catch (e: Exception) { onError(e) }
        }, ContextCompat.getMainExecutor(view.context))
    }

    fun stop() {
        closed = true
        provider?.unbindAll()
        worker.shutdown()
    }

}

/** 사진 한 장. [CameraFeed] 의 onFrame 안에서만 쓸 수 있다. */
class Frame(private val image: ImageProxy) {
    /** 책을 찾을 때 쓰는 회색 그림. 다 쓰면 release. */
    fun gray(): Mat {
        val plane = image.planes[0]                                 // Y = 밝기 = 회색 그림
        val padded = Mat(image.height, plane.rowStride, CvType.CV_8U)
        val bytes = ByteArray(plane.rowStride * image.height)
        plane.buffer.rewind()
        plane.buffer.get(bytes, 0, minOf(bytes.size, plane.buffer.remaining()))   // 마지막 줄은 여백이 없을 수 있다
        padded.put(0, 0, bytes)
        val gray = Mat()
        val exact = padded.submat(0, image.height, 0, image.width)
        when (image.imageInfo.rotationDegrees) {
            90 -> Core.rotate(exact, gray, Core.ROTATE_90_CLOCKWISE)
            180 -> Core.rotate(exact, gray, Core.ROTATE_180)
            270 -> Core.rotate(exact, gray, Core.ROTATE_90_COUNTERCLOCKWISE)
            else -> exact.copyTo(gray)
        }
        exact.release(); padded.release()
        return gray
    }

    fun color(): Bitmap {
        val raw = image.toBitmap()
        val turn = Matrix().apply { postRotate(image.imageInfo.rotationDegrees.toFloat()) }
        return Bitmap.createBitmap(raw, 0, 0, raw.width, raw.height, turn, true)
    }
}
