package com.ceconnection.aoa

import android.app.Activity
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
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

internal fun internalFinger(e: MotionEvent): Boolean =
    e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN) && e.device?.let { !it.isExternal && !it.isVirtual } == true &&
    e.deviceId > 0 && e.pointerCount == 1 && e.getToolType(0) == MotionEvent.TOOL_TYPE_FINGER &&
    e.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) == 0

/** Consumes real Android events in this window only. Never injects or logs input. */
class HidCheckActivity : Activity() {
    private inner class Panel : TextView(this@HidCheckActivity) {
        private val ink = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.rgb(32, 180, 157)
            style = Paint.Style.STROKE
            strokeWidth = resources.displayMetrics.density * 3
        }
        private val trail = Path()
        fun point(x: Float, y: Float) {
            if (trail.isEmpty) {
                trail.moveTo(x, y)
                trail.lineTo(x + 0.1f, y)
            } else trail.lineTo(x, y)
            invalidate()
        }
        fun clearTrail() { trail.reset(); invalidate() }
        override fun onDraw(canvas: Canvas) {
            super.onDraw(canvas)
            if (touch && running && !manual) {
                val origin = IntArray(2)
                getLocationOnScreen(origin)
                val bounds = windowManager.currentWindowMetrics.bounds
                val (x, y) = targets[step]
                canvas.drawCircle(x * bounds.width() - origin[0], y * bounds.height() - origin[1],
                    ink.strokeWidth * 7, ink)
            }
            if (!trail.isEmpty) {
                canvas.drawPath(trail, ink)
                canvas.drawCircle(pointerX, pointerY, ink.strokeWidth * (if (down) 6 else 4), ink)
            }
        }
    }
    private lateinit var panel: Panel
    private var owner: AoaClient? = null
    private var grant = 0
    private var running = false
    private var finger = false
    private var step = 0
    private var skip = 0
    private var down = false
    private var moved = false
    private var startX = 0f
    private var startY = 0f
    private var since = 0L
    private var armedAt = -1L
    private var lastNonce = 0
    private var mouseId: Int? = null
    private var pointerX = 0f
    private var pointerY = 0f
    private var seenAt = -1L
    private val report = HidReport()
    private var touch = false
    private var manual = false
    private var diag: TouchDiag? = null
    private var touchDevice = -1
    private var prompts = listOf("左 Shift", "向右移动", "左键单击", "向右拖动", "滚轮向上")
    private val reasons = listOf("通过", "手动停止", "页面失焦", "授权或连接结束", "桌面验证超时",
        "无外接键盘", "无外接鼠标", "外接触摸源", "未收到预期输入", "指针轨迹异常", "意外输入",
        "信号异常", "心跳中断", "未测", "跳过，未确认指针", "跳过，靠近边缘")
    private val watch = Runnable { pulse() }
    private val challenge: () -> Unit = { if (running) pulse() }
    private val next = Runnable {
        if (running && valid()) {
            if (step == prompts.lastIndex) stopCheck(report.firstFailure)
            else { step++; prompt() }
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        owner = ActiveConnection.client
        grant = owner?.activeGrant() ?: 0
        if (state != null || owner?.supportsAuto(grant) != true || isInMultiWindowMode) {
            if (grant != 0) owner?.endCheck(grant, report, 2)
            grant = 0
            owner = null
            finish()
            return
        }
        touch = owner?.touchMode == true
        manual = touch && intent.getBooleanExtra("manualDiagnostic", false)
        if (touch) prompts = listOf("中心", "左上", "右上", "左下", "右下")
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        panel = Panel().apply {
            gravity = Gravity.CENTER
            textSize = 18f
            setAutoSizeTextTypeUniformWithConfiguration(11, 18, 1, android.util.TypedValue.COMPLEX_UNIT_SP)
            setPadding(28, 16, 28, 16)
            text = if (manual) "外接触控手动诊断\n\n请用手机手指轻触开始，再用电脑在此页中央单击、长按、移动和拖动。\n\n汇总外接、虚拟及来源未知的输入事件。不自动点击。\n再次用手机手指轻触停止，60 秒自动结束。"
            else if (touch) "外接触控实验模式\n\n电脑将自动点击中心和四象限，核对实际落点。请勿切换应用或操作外接设备，已发出的触控可能落到其他窗口。\n\n保持投屏聚焦，用手机手指轻触此页允许本次五点测试。再次轻触或按 F8 停止。"
            else "键鼠自动测试\n\n电脑将自动发送左 Shift、移动、单击、拖动和滚轮。请勿操作键鼠或切换应用，已发出的系统输入可能落到其他窗口。\n\n保持投屏窗口聚焦，移除其他外接键鼠。\n\n用手指轻触此页允许本次测试\n再次轻触或按 F8 停止"
        }
        setContentView(panel)
    }

    private fun inspectDevices() {
        diag?.peak("devices", InputDevice.getDeviceIds().count { id ->
            InputDevice.getDevice(id)?.let { it.isExternal && it.supportsSource(InputDevice.SOURCE_TOUCHSCREEN) } == true
        }.toLong())
    }

    private fun collect(e: MotionEvent) {
        val d = diag ?: return
        val device = e.device
        if (manual && device != null && !device.isExternal && !device.isVirtual) return
        if (device?.isExternal == true) d.count("external")
        if (device?.isVirtual == true) d.count("virtual")
        val screen = e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)
        d.count(when {
            screen -> "screen"
            e.isFromSource(InputDevice.SOURCE_MOUSE) -> "mouse"
            else -> "other"
        })
        if (!screen || device?.isExternal != true || device.isVirtual ||
            e.getToolType(0) != MotionEvent.TOOL_TYPE_FINGER) d.count("source_error")
        device?.getMotionRange(MotionEvent.AXIS_X, e.source)?.let { d.peak("span_x", it.range.toLong()) }
        device?.getMotionRange(MotionEvent.AXIS_Y, e.source)?.let { d.peak("span_y", it.range.toLong()) }
        val action = when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> "down"
            MotionEvent.ACTION_UP -> "up"
            MotionEvent.ACTION_MOVE -> "move"
            MotionEvent.ACTION_CANCEL -> "cancel"
            MotionEvent.ACTION_HOVER_ENTER, MotionEvent.ACTION_HOVER_MOVE, MotionEvent.ACTION_HOVER_EXIT -> "hover"
            MotionEvent.ACTION_BUTTON_PRESS, MotionEvent.ACTION_BUTTON_RELEASE -> "button"
            else -> return
        }
        d.motion(action, e.eventTime, SystemClock.uptimeMillis())
    }

    private fun manualText(title: String): String {
        val d = diag ?: return title
        return "$title\n\n触屏 ${d["screen"]}    鼠标 ${d["mouse"]}    其他 ${d["other"]}\n" +
            "按下 ${d["down"]}    移动 ${d["move"]}    抬起 ${d["up"]}    取消 ${d["cancel"]}\n" +
            "拖动 ${d["drag"]}    长按 ${d["hold"]}    最大分发延时 ${d["lag_ms"]} ms"
    }

    private val manualWatch = object : Runnable {
        override fun run() {
            if (!running || !valid()) return
            val left = 60000 - (SystemClock.uptimeMillis() - since)
            if (left <= 0) { stopCheck(1); return }
            panel.text = manualText("手动诊断   ${(left + 999) / 1000} 秒\n手机手指轻触停止")
            panel.postDelayed(this, 100)
        }
    }

    private fun valid(): Boolean {
        if (grant == 0) return false
        if (!hasWindowFocus() || isFinishing || isInMultiWindowMode) { stopCheck(2); return false }
        if (ActiveConnection.client !== owner || owner?.activeGrant() != grant) { stopCheck(3); return false }
        return true
    }

    private fun timeout() {
        if (armedAt < 0) { stopCheck(4); return }
        if (touch) { stopCheck(8); return }
        val source = if (step == 0) InputDevice.SOURCE_KEYBOARD else InputDevice.SOURCE_MOUSE
        val found = InputDevice.getDeviceIds().any { id ->
            InputDevice.getDevice(id)?.let { it.isExternal && !it.isVirtual && it.supportsSource(source) } == true
        }
        // Never start another action with a key or button still held.
        if (down) stopCheck(8)
        else complete(if (found) 8 else if (step == 0) 5 else 6)
    }

    private fun risk(): Int {
        if (touch || step < 2) return 0
        val id = mouseId ?: return 14
        val device = InputDevice.getDevice(id) ?: return 14
        if (!device.isExternal || device.isVirtual || !device.supportsSource(InputDevice.SOURCE_MOUSE)) return 14
        return pointerRisk(step, pointerX / panel.width, pointerY / panel.height,
            if (seenAt < 0) -1 else SystemClock.uptimeMillis() - seenAt)
    }

    private fun pulse() {
        panel.removeCallbacks(watch)
        if (!running || !valid()) return
        if (report.items[step] == 13 && SystemClock.uptimeMillis() - since >= 4000) {
            timeout()
            if (!running) return
        }
        // Recheck the pointer before echoing the desktop challenge, never change an agreed skip.
        if (armedAt < 0 && skip == 0 && risk() != 0) { stopCheck(9); return }
        val nonce = owner?.pulse(grant, step, skip) ?: -1
        if (nonce < 0) { stopCheck(3); return }
        if (nonce != lastNonce) {
            lastNonce = nonce
            armedAt = SystemClock.uptimeMillis()
            if (skip != 0) complete(skip)
        }
        panel.postDelayed(watch, 100)
    }

    private fun prompt() {
        since = SystemClock.uptimeMillis()
        armedAt = -1
        down = false
        moved = false
        skip = risk()
        render("自动测试  ${step + 1}/5")
        pulse()
    }

    private fun render(title: String) {
        val rows = prompts.mapIndexed { i, name ->
            val code = report.items[i]
            val status = when {
                i == step && running && code == 13 -> if (down) "已按下" else "检测中"
                code == 13 -> reasons[code]
                else -> "${reasons[code]}   ${report.ms[i]} ms"
            }
            val error = if (touch && report.errorBp[i] >= 0) "   偏差 ${report.errorBp[i] / 100.0}%" else ""
            "$name    $status$error"
        }.joinToString("\n\n")
        val hint = if (running) "无需操作，轻触或 F8 停止" else "本次控制已结束，手指轻触返回"
        val errors = report.errorBp.filter { it >= 0 }
        val summary = if (touch && errors.isNotEmpty()) "  最大偏差 ${errors.max() / 100.0}%" else ""
        panel.text = "$title$summary\n\n$rows\n\n$hint"
    }

    private fun complete(code: Int) {
        if (!running || report.items[step] != 13) return
        report.record(step, code, SystemClock.uptimeMillis() - since)
        render("已检测  ${step + 1}/5")
        // Keep pulses alive while the last echo drains, especially for skipped actions.
        panel.postDelayed(next, 180)
    }

    private fun stopCheck(cause: Int) {
        val id = grant
        if (id == 0) return
        grant = 0
        if (running && report.items[step] == 13) report.record(step, cause, SystemClock.uptimeMillis() - since)
        running = false
        finger = false
        panel.removeCallbacks(watch)
        panel.removeCallbacks(next)
        panel.removeCallbacks(manualWatch)
        if (diag != null) inspectDevices()
        owner?.onAutoChallenge = null
        owner?.endCheck(id, report, cause, diag)
        owner = null
        panel.clearTrail()
        pointerX = 0f; pointerY = 0f; startX = 0f; startY = 0f; mouseId = null
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val title = if (cause == 0) "全部通过" else reasons[cause]
        if (manual) {
            panel.text = manualText("诊断结束，轻触返回")
            return
        }
        render("$title   ${report.passed}/5 通过")
    }

    private fun external(e: InputEvent, source: Int) = running && valid() && armedAt >= 0 &&
        skip == 0 && report.items[step] == 13 && e.eventTime >= armedAt && e.eventTime - since < 4000 &&
        e.isFromSource(source) && e.device?.let { it.isExternal && !it.isVirtual } == true

    private fun observe(e: MotionEvent) {
        val origin = IntArray(2)
        panel.getLocationOnScreen(origin)
        pointerX = e.rawX - origin[0]
        pointerY = e.rawY - origin[1]
        seenAt = e.eventTime
        panel.point(pointerX, pointerY)
    }

    private fun mouse(e: MotionEvent): Boolean {
        if (!running || !valid() || e.device?.let { it.isExternal && !it.isVirtual } != true) return false
        if (mouseId != null && mouseId != e.deviceId) { stopCheck(10); return false }
        return external(e, InputDevice.SOURCE_MOUSE)
    }

    private fun touchPoint(e: MotionEvent) {
        if (!external(e, InputDevice.SOURCE_TOUCHSCREEN) || e.pointerCount != 1 ||
            e.getToolType(0) != MotionEvent.TOOL_TYPE_FINGER || (touchDevice >= 0 && touchDevice != e.deviceId) ||
            e.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) != 0) {
            stopCheck(10)
            return
        }
        val bounds = windowManager.currentWindowMetrics.bounds
        val error = touchError(step, e.rawX / bounds.width(), e.rawY / bounds.height())
        report.errorBp[step] = maxOf(report.errorBp[step], error)
        if (error > 300) { stopCheck(9); return }
        observe(e)
        when {
            !down && e.actionMasked == MotionEvent.ACTION_DOWN -> {
                touchDevice = e.deviceId
                down = true
            }
            down && e.actionMasked == MotionEvent.ACTION_MOVE -> Unit
            down && e.actionMasked == MotionEvent.ACTION_UP -> {
                down = false
                complete(0)
            }
            else -> stopCheck(10)
        }
    }

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (touch && running) {
            if (!valid()) return true
            if (internalFinger(e)) stopCheck(1)
            else {
                collect(e)
                if (!manual) touchPoint(e)
            }
            return true
        }
        if (e.isFromSource(InputDevice.SOURCE_MOUSE)) {
            if (!mouse(e)) {
                if (running && e.actionMasked == MotionEvent.ACTION_DOWN) stopCheck(10)
                return true
            }
            if (step !in 2..3) { stopCheck(10); return true }
            observe(e)
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    if (e.buttonState != MotionEvent.BUTTON_PRIMARY || down) stopCheck(10)
                    else if (risk() != 0) stopCheck(9)
                    else {
                        down = true; startX = pointerX; startY = pointerY
                        render("自动测试  ${step + 1}/5")
                    }
                }
                MotionEvent.ACTION_MOVE -> if (down && e.buttonState == MotionEvent.BUTTON_PRIMARY) {
                    if (pointerX - startX >= 2f) moved = true
                    if (step == 2 && (abs(pointerX - startX) > 2f || abs(pointerY - startY) > 2f)) stopCheck(9)
                }
                MotionEvent.ACTION_UP -> {
                    val wasDown = down
                    down = false
                    if (!wasDown || e.buttonState != 0) stopCheck(10)
                    else if (step == 2 && (abs(pointerX - startX) > 2f || abs(pointerY - startY) > 2f)) complete(9)
                    else if (step == 3 && (!moved || pointerX - startX < 2f)) complete(8)
                    else complete(0)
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
            val clean = internalFinger(e)
            if (running && e.actionMasked == MotionEvent.ACTION_DOWN) { stopCheck(1); return true }
            when {
                !clean || e.actionMasked == MotionEvent.ACTION_CANCEL -> finger = false
                e.actionMasked == MotionEvent.ACTION_DOWN -> finger = true
                e.actionMasked == MotionEvent.ACTION_UP && finger -> {
                    finger = false
                    if (grant == 0) finish()
                    else if (valid() && !running) {
                        running = true
                        if (touch) {
                            diag = TouchDiag(manual)
                            inspectDevices()
                        }
                        if (manual) {
                            since = SystemClock.uptimeMillis()
                            if (owner?.markManual(grant) == true) manualWatch.run() else stopCheck(3)
                        } else {
                            owner?.onAutoChallenge = challenge
                            prompt()
                        }
                    }
                }
            }
        }
        return true
    }

    override fun dispatchGenericMotionEvent(e: MotionEvent): Boolean {
        if (touch && running) {
            if (!valid()) return true
            if (manual || e.device?.isExternal == true || e.device?.isVirtual == true) collect(e)
            if (!manual && e.device?.isExternal == true) stopCheck(10)
            return true
        }
        if (!running || !e.isFromSource(InputDevice.SOURCE_MOUSE)) return true
        val accepted = mouse(e)
        if (!running) return true
        if (e.actionMasked == MotionEvent.ACTION_HOVER_EXIT) {
            seenAt = -1
            if (step >= 2 && armedAt < 0 && skip == 0) stopCheck(9)
        } else if (e.buttonState == 0 && (e.actionMasked == MotionEvent.ACTION_HOVER_MOVE ||
                e.actionMasked == MotionEvent.ACTION_HOVER_ENTER)) {
            if (accepted && step == 1) {
                mouseId = e.deviceId
                observe(e)
                complete(0)
            } else if (mouseId == e.deviceId && e.eventTime >= seenAt) {
                observe(e)
                if (step >= 2 && armedAt < 0 && skip == 0 && risk() != 0) stopCheck(9)
            }
        } else if (accepted && step == 4 && e.actionMasked == MotionEvent.ACTION_SCROLL) {
            complete(if (e.getAxisValue(MotionEvent.AXIS_VSCROLL) > 0f && e.buttonState == 0) 0 else 10)
        }
        return true
    }

    override fun dispatchKeyEvent(e: KeyEvent): Boolean {
        if (touch && running && e.device?.isExternal == true) {
            if (!valid()) return true
            diag?.count("other")
            diag?.count("external")
            diag?.count("source_error")
            if (!manual) stopCheck(10)
            return true
        }
        if (e.keyCode == KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(e)
        if (external(e, InputDevice.SOURCE_KEYBOARD)) {
            if (step != 0 || e.keyCode != KeyEvent.KEYCODE_SHIFT_LEFT || e.isCtrlPressed ||
                e.isAltPressed || e.isMetaPressed || e.isCanceled) stopCheck(10)
            else if (!down && e.action == KeyEvent.ACTION_DOWN && e.repeatCount == 0) {
                down = true
                render("左 Shift 已按下")
            } else if (down && e.action == KeyEvent.ACTION_UP) {
                down = false
                complete(0)
            } else stopCheck(10)
        }
        return true
    }

    override fun onWindowFocusChanged(focus: Boolean) {
        super.onWindowFocusChanged(focus)
        if (!focus) stopCheck(2)
    }
    override fun onPause() { stopCheck(2); super.onPause() }
}
