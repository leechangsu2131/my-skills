package com.mystorybook.reader

import android.content.Context
import android.util.Log
import com.mystorybook.reader.core.CoverStore
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.concurrent.thread

/** MainActivity와 ParentActivity가 함께 부르는 앱 전체 작업자. 한 번에 하나만 실행한다. */
object SeedCovers {
    interface Listener { fun progress(done: Int, total: Int); fun complete() }
    private val listeners = CopyOnWriteArrayList<Listener>()
    @Volatile private var started = false
    @Volatile private var completed = false

    @Synchronized fun start(context: Context, listener: Listener? = null) {
        if (completed) return                       // 부른 화면이 표지를 스스로 읽는다
        if (listener != null) listeners += listener
        if (started) return
        started = true
        val app = context.applicationContext
        thread(name = "seed-covers") {
            var added = 0; var unchanged = 0; var unusable = 0
            try {
                val names = try { app.assets.list("seed_covers")?.filter { it.endsWith(".jpg", true) }.orEmpty() } catch (_: Exception) { emptyList() }
                val store = Library(app).covers
                names.forEachIndexed { index, name ->
                    var looked = true
                    try {
                        val result = app.assets.open("seed_covers/$name").use { store.seed(name.substringBeforeLast('.'), it.readBytes()) }
                        when (result) {
                            CoverStore.SeedResult.ADDED, CoverStore.SeedResult.REPLACED -> added++
                            CoverStore.SeedResult.UNUSABLE -> unusable++
                            else -> unchanged++
                        }
                        looked = result != CoverStore.SeedResult.ALREADY_SEEN
                    } catch (e: Exception) { unusable++; Log.w(TAG, "표지 미리 넣기 실패: $name", e) }
                    val done = index + 1
                    if (looked) listeners.forEach { it.progress(done, names.size) }
                }
                Log.i(TAG, "표지 미리 넣기: 새로 $added · 그대로 $unchanged · 못 씀 $unusable")
            } finally {
                val waiting = synchronized(this) { completed = true; listeners.toList().also { listeners.clear() } }
                waiting.forEach { it.complete() }
            }
        }
    }
}
