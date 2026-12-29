package com.ceconnection.aoa

import android.app.Activity
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.InputDevice
import android.view.InputEvent
import android.view.KeyEvent
import android.view.MotionEvent
import android.widget.TextView

/** Passive event sink. No input injection or logging. */
class HidCheckActivity : Activity() {
    private lateinit var panel: TextView
    private var owner: AoaClient? = null
    private var grant = 0
    private var running = false
    private var steps = 0
    private var down = false
    private var moved = false
    private var startX = 0f
    private var startY = 0f
    private fun clearPointer() {
        startX = 0f; startY = 0f
        down = false; moved = false
    }
    private var since = 0L
    private val prompts = listOf("移动鼠标", "单击左键", "按住左键拖动再松开", "滚动鼠标滚轮", "单独按下并松开左 Shift")
    private val watch = object : Runnable {
        override fun run() {
            if (valid()) panel.postDelayed(this, 100)
        }
    }
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        owner = ActiveConnection.client
        grant = owner?.activeGrant() ?: 0
        if (grant == 0 || state != null) {
            grant = 0
            owner = null
            finish()
            return
        }
        panel = TextView(this).apply {
            gravity = Gravity.CENTER
            textSize = 21f
            text = "外接键鼠实测\n\n保持电脑投屏窗口聚焦\n请移除其他外接鼠键\n用手指轻触此页开始\n完成或退出将关闭控制"
        }
        setContentView(panel)
    }
    private fun valid(): Boolean {
        if (grant == 0) return false
        if (!hasWindowFocus() || isFinishing || ActiveConnection.client !== owner || owner?.activeGrant() != grant) {
            stopCheck(2); return false
        }
        if (running && SystemClock.uptimeMillis() - since >= 10000) { stopCheck(3); return false }
        return true
    }
    private fun prompt() {
        since = SystemClock.uptimeMillis()
        clearPointer()
        panel.text = "外接键鼠实测  ${steps + 1}/5\n\n${prompts[steps]}\n\n在画面中央操作，每步 10 秒\n手指轻触此页或电脑 F8 停止"
    }
    private fun advance() {
        if (++steps == prompts.size) stopCheck(1) else prompt()
    }
    private fun stopCheck(result: Int) {
        val id = grant
        if (id == 0) return
        grant = 0
        running = false
        clearPointer()
        panel.removeCallbacks(watch)
        owner?.endCheck(id,steps,result)
        owner = null
        val label = when (result) { 1 -> "已观察到全部事件"; 2 -> "已取消"; else -> "超时或意外操作" }
        panel.text = "$label  $steps/5\n\n已结束本次控制\n手指轻触返回"
    }
    private fun external(e: InputEvent, source: Int) = running && valid() &&
        e.eventTime >= since && e.isFromSource(source) && e.device?.let { it.isExternal && !it.isVirtual } == true

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (e.isFromSource(InputDevice.SOURCE_MOUSE)) {
            if (external(e,InputDevice.SOURCE_MOUSE) && steps in 1..2) when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    clearPointer()
                    down = e.buttonState == MotionEvent.BUTTON_PRIMARY
                    if (down) { startX = e.x; startY = e.y }
                }
                MotionEvent.ACTION_MOVE -> if (down && e.buttonState == MotionEvent.BUTTON_PRIMARY &&
                    (kotlin.math.abs(e.x - startX) >= 8f || kotlin.math.abs(e.y - startY) >= 8f)) moved = true
                MotionEvent.ACTION_UP -> {
                    val close = kotlin.math.abs(e.x - startX) < 8f && kotlin.math.abs(e.y - startY) < 8f
                    if (down && e.buttonState == 0 &&
                        ((steps == 1 && !moved && close) || (steps == 2 && moved))) advance()
                    clearPointer()
                }
                MotionEvent.ACTION_CANCEL -> clearPointer()
            }
        } else if (e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN) && e.actionMasked == MotionEvent.ACTION_UP) {
            if (grant == 0) finish()
            else if (running) stopCheck(2)
            else if (valid()) { running = true; prompt(); panel.post(watch) }
        }
        return true
    }
    override fun dispatchGenericMotionEvent(e: MotionEvent): Boolean {
        if (external(e,InputDevice.SOURCE_MOUSE) && e.buttonState == 0) {
            if (steps == 0 && e.actionMasked == MotionEvent.ACTION_HOVER_MOVE) advance()
            else if (steps == 3 && e.actionMasked == MotionEvent.ACTION_SCROLL &&
                e.getAxisValue(MotionEvent.AXIS_VSCROLL) != 0f) advance()
        }
        return true
    }
    override fun dispatchKeyEvent(e: KeyEvent): Boolean {
        if (e.keyCode == KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(e)
        if (external(e,InputDevice.SOURCE_KEYBOARD)) {
            if (steps != 4 || e.keyCode != KeyEvent.KEYCODE_SHIFT_LEFT || e.isCtrlPressed ||
                e.isAltPressed || e.isMetaPressed || e.isCanceled) stopCheck(3)
            else if (e.action == KeyEvent.ACTION_DOWN && e.repeatCount == 0) down = true
            else if (down && e.action == KeyEvent.ACTION_UP) advance()
        }
        return true
    }
    override fun onWindowFocusChanged(focus: Boolean) {
        super.onWindowFocusChanged(focus)
        if (!focus) stopCheck(2)
    }
    override fun onPause() { stopCheck(2); super.onPause() }
}
