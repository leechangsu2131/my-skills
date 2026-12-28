package com.mystorybook.reader

import android.app.Activity
import android.content.Intent
import android.os.Bundle

/**
 * 앱 아이콘을 길게 눌러 [여러 권 찍기]로 바로 간다(ISSUE-015). 아기 화면을 거치지 않아 바닥의 아는 책을 읽지 않는다.
 * 바로 가기는 자기 작업 묶음을 비우고 열리므로, 하던 녹음·가져오기가 닫히지 않게 다른 묶음(taskAffinity)에서 연다.
 */
class SheetShortcutActivity : Activity() {
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        startActivity(Intent(this, SheetActivity::class.java))
        finish()
    }
}
