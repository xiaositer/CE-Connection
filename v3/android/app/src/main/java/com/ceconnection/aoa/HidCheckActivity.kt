package com.ceconnection.aoa

import android.app.Activity
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.InputDevice
import android.view.InputEvent
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.WindowManager
import android.widget.TextView
import kotlin.math.abs

/** Receives real Android events only. Never injects or records input contents. */
class HidCheckActivity : Activity() {
    private lateinit var panel: TextView
    private var owner: AoaClient? = null
    private var grant = 0
    private var running = false
    private var finger = false
    private var steps = 0
    private var down = false
    private var moved = false
    private var misplaced = false
    private var since = 0L
    private var armedAt = -1L
    private var lastNonce = 0
    private var mouseId: Int? = null
    private val prompts = listOf("左 Shift 按下与释放", "鼠标移动至中心", "中心单击", "向右拖动与释放", "滚轮向上")
    private val reasons = listOf("全部通过", "已手动停止", "页面失焦", "授权或连接已结束", "未收到桌面验证",
        "系统未识别外接键盘", "系统未识别外接鼠标", "收到外接触摸事件，非鼠标事件",
        "未收到预期的外接输入", "指针未到达预期位置", "意外输入")
    private val watch = Runnable { pulse() }
    private val challenge: () -> Unit = { if (running) pulse() }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        owner = ActiveConnection.client
        grant = owner?.activeGrant() ?: 0
        if (state != null || owner?.supportsAuto(grant) != true || isInMultiWindowMode) {
            if (grant != 0) owner?.endCheck(grant, 0, 2, 2)
            grant = 0
            owner = null
            finish()
            return
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        panel = TextView(this).apply {
            gravity = Gravity.CENTER
            textSize = 18f
            setPadding(28, 16, 28, 16)
            text = "键鼠自动测试\n\n电脑将自动发送左 Shift、移动、单击、拖动和滚轮。请勿操作键鼠或切换应用，已发出的系统输入可能落到其他窗口。\n\n保持投屏窗口聚焦，移除其他外接键鼠。\n\n用手指轻触此页允许本次测试\n再次轻触或按 F8 停止"
        }
        setContentView(panel)
    }

    private fun valid(): Boolean {
        if (grant == 0) return false
        if (!hasWindowFocus() || isFinishing || isInMultiWindowMode) { stopCheck(2); return false }
        if (ActiveConnection.client !== owner || owner?.activeGrant() != grant) { stopCheck(3); return false }
        if (running && SystemClock.uptimeMillis() - since >= 4000) {
            val source = if (steps == 0) InputDevice.SOURCE_KEYBOARD else InputDevice.SOURCE_MOUSE
            val found = InputDevice.getDeviceIds().any { id ->
                InputDevice.getDevice(id)?.let { it.isExternal && !it.isVirtual && it.supportsSource(source) } == true
            }
            stopCheck(when {
                armedAt < 0 -> 4
                misplaced -> 9
                !found -> if (steps == 0) 5 else 6
                else -> 8
            })
            return false
        }
        return true
    }

    private fun pulse() {
        panel.removeCallbacks(watch)
        if (!running || !valid()) return
        val nonce = owner?.pulse(grant, steps) ?: -1
        if (nonce < 0) { stopCheck(3); return }
        if (nonce != lastNonce) {
            lastNonce = nonce
            armedAt = SystemClock.uptimeMillis()
        }
        panel.postDelayed(watch, 100)
    }

    private fun prompt() {
        since = SystemClock.uptimeMillis()
        armedAt = -1
        down = false
        moved = false
        misplaced = false
        panel.text = "自动测试中  ${steps + 1}/5\n\n${prompts[steps]}\n\n无需操作\n轻触此页或电脑 F8 停止"
        pulse()
    }

    private fun advance() {
        if (++steps == prompts.size) stopCheck(0) else prompt()
    }

    private fun stopCheck(cause: Int) {
        val id = grant
        if (id == 0) return
        grant = 0
        running = false
        finger = false
        panel.removeCallbacks(watch)
        val result = when (cause) { 0 -> 1; in 1..3 -> 2; else -> 3 }
        owner?.onAutoChallenge = null
        owner?.endCheck(id, steps, result, cause)
        owner = null
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val report = prompts.mapIndexed { i, name ->
            val status = when { i < steps -> "通过"; i == steps -> "停止"; else -> "未测" }
            "$status  $name"
        }.joinToString("\n")
        panel.text = "${reasons[cause]}  $steps/5\n\n$report\n\n本次控制已结束，手指轻触返回"
    }

    private fun external(e: InputEvent, source: Int) = running && valid() && armedAt >= 0 &&
        e.eventTime >= armedAt && e.isFromSource(source) && e.device?.let { it.isExternal && !it.isVirtual } == true

    private fun at(e: MotionEvent, target: Float): Boolean {
        val bounds = windowManager.currentWindowMetrics.bounds
        return abs(e.rawX / bounds.width() - target) <= 0.05f && abs(e.rawY / bounds.height() - 0.5f) <= 0.06f
    }

    private fun mouse(e: MotionEvent): Boolean {
        if (!external(e, InputDevice.SOURCE_MOUSE)) return false
        if (mouseId != null && mouseId != e.deviceId) { stopCheck(10); return false }
        return true
    }

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (e.isFromSource(InputDevice.SOURCE_MOUSE)) {
            if (!mouse(e)) return true
            if (steps !in 2..3) { stopCheck(10); return true }
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    if (e.buttonState != MotionEvent.BUTTON_PRIMARY) stopCheck(10)
                    else if (!at(e, 0.5f)) stopCheck(9)
                    else down = true
                }
                MotionEvent.ACTION_MOVE -> if (down && e.buttonState == MotionEvent.BUTTON_PRIMARY) {
                    if (steps == 2 && !at(e, 0.5f)) stopCheck(9)
                    if (steps == 3 && at(e, 0.65f)) moved = true
                }
                MotionEvent.ACTION_UP -> {
                    if (!down || e.buttonState != 0) stopCheck(10)
                    else if (!at(e, if (steps == 2) 0.5f else 0.65f)) stopCheck(9)
                    else if (steps == 3 && !moved) stopCheck(8)
                    else advance()
                }
                MotionEvent.ACTION_CANCEL -> stopCheck(10)
            }
        } else if (e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)) {
            val device = e.device
            if (device == null || device.isExternal || device.isVirtual) {
                finger = false
                if (running && device?.isExternal == true) stopCheck(7)
                return true
            }
            val clean = e.pointerCount == 1 && e.getToolType(0) == MotionEvent.TOOL_TYPE_FINGER &&
                e.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) == 0
            if (running && e.actionMasked == MotionEvent.ACTION_DOWN) { stopCheck(1); return true }
            when {
                !clean || e.actionMasked == MotionEvent.ACTION_CANCEL -> finger = false
                e.actionMasked == MotionEvent.ACTION_DOWN -> finger = true
                e.actionMasked == MotionEvent.ACTION_UP && finger -> {
                    finger = false
                    if (grant == 0) finish()
                    else if (valid() && !running) {
                        running = true
                        owner?.onAutoChallenge = challenge
                        prompt()
                    }
                }
            }
        }
        return true
    }

    override fun dispatchGenericMotionEvent(e: MotionEvent): Boolean {
        if (mouse(e) && e.buttonState == 0) {
            if (steps == 1 && e.actionMasked in listOf(MotionEvent.ACTION_HOVER_MOVE, MotionEvent.ACTION_HOVER_ENTER)) {
                if (at(e, 0.5f)) { mouseId = e.deviceId; advance() } else misplaced = true
            } else if (steps == 4 && e.actionMasked == MotionEvent.ACTION_SCROLL) {
                if (e.getAxisValue(MotionEvent.AXIS_VSCROLL) <= 0f) stopCheck(10)
                else if (!at(e, 0.5f)) stopCheck(9)
                else advance()
            }
        }
        return true
    }

    override fun dispatchKeyEvent(e: KeyEvent): Boolean {
        if (e.keyCode == KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(e)
        if (external(e, InputDevice.SOURCE_KEYBOARD)) {
            if (steps != 0 || e.keyCode != KeyEvent.KEYCODE_SHIFT_LEFT || e.isCtrlPressed ||
                e.isAltPressed || e.isMetaPressed || e.isCanceled) stopCheck(10)
            else if (!down && e.action == KeyEvent.ACTION_DOWN && e.repeatCount == 0) down = true
            else if (down && e.action == KeyEvent.ACTION_UP) advance()
            else stopCheck(10)
        }
        return true
    }

    override fun onWindowFocusChanged(focus: Boolean) {
        super.onWindowFocusChanged(focus)
        if (!focus) stopCheck(2)
    }
    override fun onPause() { stopCheck(2); super.onPause() }
}
