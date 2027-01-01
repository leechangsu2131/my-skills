package com.mystorybook.reader

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PointF
import android.graphics.RectF
import android.util.AttributeSet
import android.view.MotionEvent
import android.view.View
import android.widget.Magnifier
import com.mystorybook.reader.core.CropState
import org.opencv.core.Point
import kotlin.math.hypot
import kotlin.math.min

/**
 * 사진과 그 위의 네모(귀퉁이 점 넷). 점 가까이를 누르고 끌면 그 점이 손가락이 움직인 만큼 따라온다
 * (손가락이 점을 가리지 않게). 끄는 동안 돋보기가 그 귀퉁이를 크게 보여 준다. 좌표 규칙은 [CropState].
 */
class CornerView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    private val dp = resources.displayMetrics.density
    private var photo: Bitmap? = null
    private var state: CropState? = null
    private var onMove: () -> Unit = {}
    /** 화면에서 사진이 그려지는 자리. */
    private val area = RectF()
    private val outline = Path()
    private val picture = Paint(Paint.FILTER_BITMAP_FLAG)
    private val shade = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 5 * dp; color = 0x80000000.toInt() }
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 2.5f * dp; color = context.getColor(R.color.accent) }

    /** 잡고 있는 점. 없으면 -1. */
    private var grabbed = -1
    private var dragging = false
    private var downX = 0f
    private var downY = 0f
    private var gripX = 0f
    private var gripY = 0f
    private var magnifier: Magnifier? = null

    fun show(photo: Bitmap, state: CropState, onMove: () -> Unit) {
        this.photo = photo
        this.state = state
        this.onMove = onMove
        invalidate()
    }

    /** 사진을 가운데에 맞춰 놓고 배율을 돌려준다. 귀퉁이가 끝에 있어도 잡히게 둘레를 비운다. */
    private fun place(photo: Bitmap): Float {
        val margin = 24 * dp
        val scale = min((width - 2 * margin) / photo.width, (height - 2 * margin) / photo.height)
        val w = photo.width * scale; val h = photo.height * scale
        area.set((width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2)
        return scale
    }

    private fun onScreen(p: Point, scale: Float) = PointF(area.left + p.x.toFloat() * scale, area.top + p.y.toFloat() * scale)

    override fun onDraw(canvas: Canvas) {
        val photo = photo ?: return
        val state = state ?: return
        val scale = place(photo)
        canvas.drawBitmap(photo, null, area, picture)
        val corners = state.corners.map { onScreen(it, scale) }
        outline.reset()
        corners.forEachIndexed { i, p -> if (i == 0) outline.moveTo(p.x, p.y) else outline.lineTo(p.x, p.y) }
        outline.close()
        canvas.drawPath(outline, shade)
        canvas.drawPath(outline, line)
        // 속을 비운 동그라미라 귀퉁이가 가려지지 않는다.
        corners.forEach { canvas.drawCircle(it.x, it.y, 14 * dp, shade); canvas.drawCircle(it.x, it.y, 14 * dp, line) }
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val photo = photo ?: return false
        val state = state ?: return false
        if (!isEnabled) { release(); return false }
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                val scale = place(photo)
                val near = state.corners.map { onScreen(it, scale) }.withIndex()
                    .minByOrNull { hypot(it.value.x - event.x, it.value.y - event.y) } ?: return false
                if (hypot(near.value.x - event.x, near.value.y - event.y) > 56 * dp) return false
                grabbed = near.index
                dragging = false
                downX = event.x; downY = event.y
                parent?.requestDisallowInterceptTouchEvent(true)
                magnify(near.value)
            }
            MotionEvent.ACTION_MOVE -> {
                if (grabbed < 0) return false
                val scale = place(photo)
                if (!dragging) {
                    // 톡 누른 흔들림은 옮긴 것으로 치지 않는다. 끌기 시작한 자리부터 따라와 점이 튀지 않는다.
                    if (hypot(event.x - downX, event.y - downY) < 3 * dp) return true
                    dragging = true
                    val now = onScreen(state.corners[grabbed], scale)
                    gripX = now.x - event.x; gripY = now.y - event.y
                    return true
                }
                state.move(grabbed, Point(((event.x + gripX - area.left) / scale).toDouble(), ((event.y + gripY - area.top) / scale).toDouble()))
                invalidate()
                onMove()
                magnify(onScreen(state.corners[grabbed], scale))
            }
            MotionEvent.ACTION_UP -> { release(); performClick() }
            MotionEvent.ACTION_CANCEL -> release()
            MotionEvent.ACTION_POINTER_UP -> if (event.actionIndex == 0) release()
        }
        return true
    }

    override fun performClick(): Boolean { super.performClick(); return true }

    /** 그 점 둘레를 손가락 위쪽에 크게 보인다. */
    private fun magnify(at: PointF) {
        val glass = magnifier ?: Magnifier.Builder(this)
            .setSize((120 * dp).toInt(), (120 * dp).toInt())
            .setCornerRadius(60 * dp)
            .setInitialZoom(2.5f)
            .setDefaultSourceToMagnifierOffset(0, (-110 * dp).toInt())
            .build().also { magnifier = it }
        // 새로 그린 뒤에 찍어야 옮긴 점이 보인다.
        post { if (grabbed >= 0) glass.show(at.x, at.y) }
    }

    private fun release() {
        grabbed = -1
        dragging = false
        magnifier?.dismiss()
    }

    override fun onDetachedFromWindow() { release(); super.onDetachedFromWindow() }
}
