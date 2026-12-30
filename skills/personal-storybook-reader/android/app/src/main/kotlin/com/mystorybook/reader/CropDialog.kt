package com.mystorybook.reader

import android.content.Context
import android.graphics.Bitmap
import android.view.LayoutInflater
import android.view.WindowManager
import androidx.appcompat.app.AppCompatDialog
import com.mystorybook.reader.core.CropState
import com.mystorybook.reader.databinding.DialogCropBinding
import org.opencv.core.Point
import kotlin.concurrent.thread

/**
 * 찍은(또는 저장한) 사진에 귀퉁이 점 넷을 띄워 맞추는 화면(→ ISSUE-018). 표지를 저장하는 곳은 모두 이것을 쓴다.
 * 단추 셋(skip·asIs·cut)의 글자와 할 일은 부르는 쪽이 정한다. 자르는 단추(cut)는 [CropState.canCut] 일 때만 눌린다.
 * [context] 는 화면(Activity). [idle] 은 저절로 찾은 것도 손댄 것도 없을 때 보여 줄 말.
 */
class CropDialog(
    context: Context,
    title: CharSequence,
    private val photo: Bitmap,
    start: List<Point>,
    private val idle: Int = R.string.crop_not_found,
) : AppCompatDialog(context, R.style.Theme_Storybook) {
    val ui = DialogCropBinding.inflate(LayoutInflater.from(context))
    val state = CropState(photo.width, photo.height, start)
    /** 저절로 찾은 귀퉁이(원본을 남길 때 쓴다). 아직이거나 못 찾았으면 null. */
    var auto: List<Point>? = null
        private set
    /** 저장하는 동안 단추와 점을 막는다. */
    var busy = false
        set(value) { field = value; refresh() }
    private var looking = false
    private var note: Int? = null

    init {
        setContentView(ui.root)
        // 화면 전체를 덮어 아래 화면의 '켜 두기'가 안 먹힐 수 있다. 맞추다 꺼지면 고른 것이 사라진다.
        window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        ui.title.text = title
        ui.photo.show(photo, state) { note = null; refresh() }
        refresh()
    }

    /** 저장이 안 됐을 때처럼 한 번 알려 줄 말. 점을 옮기면 지운다. */
    fun say(message: Int) { note = message; refresh() }

    /** 뒤의 바닥을 갈라 네모를 찾아 본다. 찾는 1~2초 동안에도 점을 끌 수 있다. */
    fun detect() {
        looking = true
        refresh()
        thread(name = "find-cover") {
            val found = CoverShot.find(photo)
            ui.root.post {
                looking = false
                auto = found
                state.detected(found)
                ui.photo.invalidate()
                refresh()
            }
        }
    }

    private fun refresh() {
        ui.hint.setText(note ?: when {
            looking && !state.moved -> R.string.crop_looking
            !state.usable -> R.string.crop_unusable
            state.found || state.moved -> R.string.crop_check
            else -> idle
        })
        ui.photo.isEnabled = !busy
        ui.skip.isEnabled = !busy
        ui.asIs.isEnabled = !busy
        ui.cut.isEnabled = !busy && state.canCut
    }
}
