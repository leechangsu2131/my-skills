package com.mystorybook.reader

import android.graphics.Bitmap
import android.os.Bundle
import android.util.Log
import android.view.View
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.mystorybook.reader.databinding.ActivityRegisterBinding
import org.opencv.android.OpenCVLoader
import java.io.ByteArrayOutputStream
import kotlin.concurrent.thread
import kotlin.math.min

/**
 * 표지 한 장 찍기. 네모 안만 잘라 쓴다 — 뒤에 보이는 방까지 등록하면 다른 책을 들어도 같은 방이라 이 책으로 잘못 안다.
 * 읽을 때와 같은 카메라로 찍는다.
 */
class RegisterActivity : AppCompatActivity() {
    private lateinit var ui: ActivityRegisterBinding
    private lateinit var library: Library
    private lateinit var title: String
    private var camera: CameraFeed? = null
    @Volatile private var wanted = false
    private var jpeg: ByteArray? = null

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        check(OpenCVLoader.initLocal()) { "OpenCV 를 열지 못함" }
        ui = ActivityRegisterBinding.inflate(layoutInflater).also { setContentView(it.root) }
        library = Library(this)
        title = intent.getStringExtra("title").orEmpty()
        ui.title.text = title
        ui.preview.addOnLayoutChangeListener { v, l, t, r, b, _, _, _, _ -> v.post { placeGuide(r - l, b - t) } }
        ui.take.setOnClickListener { wanted = true }
        ui.retake.setOnClickListener { showShot(null) }
        ui.use.setOnClickListener { save() }
    }

    override fun onStart() {
        super.onStart()
        camera = CameraFeed(this, ui.preview, ::onFrame).also { it.start(library.frontCamera) { e -> Log.e(TAG, "카메라를 열지 못함", e) } }
    }

    override fun onStop() { super.onStop(); camera?.stop(); camera = null }

    /** 카메라 그림은 3:4 로 가운데에 놓인다. 그 안에서 [GUIDE] 만큼이 네모. */
    private fun placeGuide(width: Int, height: Int) {
        val imageWidth = min(width.toFloat(), height * 3f / 4)
        val w = (imageWidth * GUIDE).toInt(); val h = (imageWidth * 4 / 3 * GUIDE).toInt()
        val params = ui.guide.layoutParams
        if (params.width == w && params.height == h) return
        params.width = w; params.height = h
        ui.guide.layoutParams = params
    }

    private fun onFrame(frame: Frame) {
        if (!wanted) return
        wanted = false
        val whole = frame.color()
        val w = (whole.width * GUIDE).toInt(); val h = (whole.height * GUIDE).toInt()
        val crop = Bitmap.createBitmap(whole, (whole.width - w) / 2, (whole.height - h) / 2, w, h)
        val bytes = ByteArrayOutputStream().also { crop.compress(Bitmap.CompressFormat.JPEG, 92, it) }.toByteArray()
        runOnUiThread { jpeg = bytes; showShot(crop) }
    }

    private fun showShot(bitmap: Bitmap?) {
        ui.shot.setImageBitmap(bitmap)
        ui.shot.visibility = if (bitmap == null) View.GONE else View.VISIBLE
        ui.confirm.visibility = ui.shot.visibility
        ui.take.visibility = if (bitmap == null) View.VISIBLE else View.GONE
        ui.hint.setText(R.string.fit_cover)
    }

    private fun save() {
        val bytes = jpeg ?: return
        ui.use.isEnabled = false
        thread(name = "register") {
            val saved = library.covers.add(title, bytes) != null
            Log.i(TAG, "표지 등록: $title · ${if (saved) "됨" else "흐림"}")
            runOnUiThread {
                ui.use.isEnabled = true
                if (saved) { Toast.makeText(this, R.string.cover_saved, Toast.LENGTH_SHORT).show(); finish() }
                else { showShot(null); ui.hint.setText(R.string.cover_too_plain) }
            }
        }
    }

    private companion object { const val GUIDE = .8f }
}
