package com.mystorybook.reader

import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.LinearLayout
import androidx.core.widget.doAfterTextChanged

/**
 * '책 이름 찾기' 칸. 플로팅 키보드는 화면을 밀어 올리지 않아 가운데 있는 칸을 덮는다(→ ISSUE-020).
 * 그래서 칸은 화면 맨 위에 두고, 찾는 동안(칸을 눌렀거나 글자가 있음)에는 [onSearching] 으로 다른 것을 접는다.
 * [close] 를 누르면 끝난다. [rest] 는 그때 커서를 넘겨받는 바탕 화면(focusableInTouchMode).
 */
class SearchBox(
    private val field: EditText,
    private val close: View,
    private val rest: View,
    private val onSearching: (Boolean) -> Unit,
) {
    var searching = false
        private set

    init {
        field.setOnFocusChangeListener { _, _ -> update() }
        field.doAfterTextChanged { update() }
        close.setOnClickListener { stop() }
    }

    /** 키보드를 내리고 글자를 지워 원래 화면으로. */
    fun stop() {
        field.context.getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(field.windowToken, 0)
        rest.requestFocus()
        field.text.clear()
        update()
    }

    private fun update() {
        val now = field.hasFocus() || field.text.isNotEmpty()
        if (now == searching) return
        searching = now
        close.visibility = if (now) View.VISIBLE else View.GONE
        onSearching(now)
    }
}

/** 찾는 동안 큰 사진을 작게 줄여 결과가 올라오게 한다. 끝나면 남는 높이의 [weight] 몫으로 돌아간다. */
fun View.shrinkWhile(searching: Boolean, weight: Float) {
    val params = layoutParams as LinearLayout.LayoutParams
    params.height = if (searching) (140 * resources.displayMetrics.density).toInt() else 0
    params.weight = if (searching) 0f else weight
    layoutParams = params
}
