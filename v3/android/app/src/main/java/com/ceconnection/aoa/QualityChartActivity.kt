package com.ceconnection.aoa

import android.app.Activity
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.os.Bundle
import android.os.SystemClock
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView

/** This window contains only synthetic samples. Never pass it connection or capture data. */
class QualityChartActivity : Activity() {
    private lateinit var scroll: ScrollView
    private lateinit var toggle: Button
    private var owner: AoaClient? = null
    private var runId = 0L
    private var started = 0L
    private var travel = 0
    private var previous = -1
    private var timeline = ChartTimeline(1)
    private fun elapsed() = (SystemClock.elapsedRealtime() - started).coerceIn(0L, timeline.end)
    private val tick = object : Runnable {
        override fun run() {
            val current = owner ?: return
            if (!hasWindowFocus() || !current.isStreaming || ActiveConnection.client !== current ||
                isFinishing || isDestroyed) { cancel(); return }
            val ms = elapsed()
            val step = timeline.step(ms)
            if (step == timeline.done) { finishRun(step); return }
            if (previous != step) {
                toggle.text = "停止·" + timeline.label(step)
                previous = step
            }
            scroll.scrollTo(0, timeline.position(ms, travel))
            current.markChart(runId, step, ms)
            if (timeline.moving(step)) scroll.postOnAnimation(this)
            else scroll.postDelayed(this, 100)
        }
    }
    private fun startRun() {
        val current = ActiveConnection.client
        travel = minOf(1840, scroll.getChildAt(0).height - scroll.height)
        if (current == null || !hasWindowFocus() || travel <= 0) return
        runId = current.startChart()
        if (runId == 0L) { toggle.text = "未投屏"; return }
        owner = current
        timeline = ChartTimeline(current.chartVersion)
        previous = -1
        scroll.fling(0)
        scroll.scrollTo(0, 0)
        started = SystemClock.elapsedRealtime()
        tick.run()
    }
    private fun finishRun(step: Int) {
        val current = owner ?: return
        owner = null
        scroll.removeCallbacks(tick)
        current.markChart(runId, step, elapsed())
        scroll.scrollTo(0, 0)
        toggle.text = if (step == timeline.done) "完成·重跑" else "开始跑测"
    }
    private fun cancel() = finishRun(timeline.done + 1)
    override fun onPause() { cancel(); super.onPause() }
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus) cancel()
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        scroll = ScrollView(this).apply {
            setOnTouchListener { _, _ -> owner != null }
            setOnGenericMotionListener { _, _ -> owner != null }
            isVerticalScrollBarEnabled = false
            overScrollMode = View.OVER_SCROLL_NEVER
            addView(ChartView(context))
        }
        val toolbar = LinearLayout(this)
        fun action(label: String, block: () -> Unit) {
            toolbar.addView(Button(this).apply { text = label; setOnClickListener { block() } },
                LinearLayout.LayoutParams(0, -2, 1f))
        }
        action("返回") { cancel(); finish() }
        action("回顶") { cancel(); scroll.scrollTo(0, 0) }
        action("开始跑测") { if (owner != null) cancel() else startRun() }
        toggle = toolbar.getChildAt(2) as Button
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(toolbar)
            addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        })
    }
}

private class ChartView(context: Context) : View(context) {
    private val ink = Paint(Paint.ANTI_ALIAS_FLAG)
    private val fill = Paint()
    init {
        setBackgroundColor(Color.WHITE)
        contentDescription = "手机像素清晰度对照图，向上滑动比较同一图样"
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        setMeasuredDimension(MeasureSpec.getSize(widthMeasureSpec),
            resolveSize(ChartPattern.repeatHeight * ChartPattern.copies, heightMeasureSpec))
    }

    override fun onDraw(canvas: Canvas) {
        val w = width - 32
        if (w < 32) return
        fun box(x: Int, y: Int, right: Int, bottom: Int, rgb: Int) {
            fill.color = Color.BLACK or rgb
            canvas.drawRect(x.toFloat(), y.toFloat(), right.toFloat(), bottom.toFloat(), fill)
        }
        fun label(x: Int, y: Int, px: Int, text: String, color: Int = Color.BLACK, end: Int = w) {
            ink.color = color
            ink.textSize = px.toFloat()
            val count = ink.breakText(text, true, (end - x).coerceAtLeast(0).toFloat(), null)
            canvas.drawText(text, 0, count, x.toFloat(), y.toFloat(), ink)
        }
        canvas.save()
        canvas.translate(16f, 0f)
        repeat(ChartPattern.copies) { i ->
            label(0, 46, 32, "0${i + 1}   手机像素对照  /  上滑比较")
            ChartPattern.sizes.forEachIndexed { j, size ->
                label(0, 94 + 48 * j, size, "${size}px  清晰度 永春明月  Aa 012345")
            }
            box(0, 354, w, 422, 0x20242a)
            ChartPattern.bars(w, ChartPattern.colors) { left, right, color ->
                label(left + 4, 398, 24, "彩字", Color.BLACK or color, right)
            }
            label(0, 464, 26, "1 px  竖线 / 横线")
            label(0, 624, 26, "2 px  竖线 / 横线")
            for (px in 1..2) {
                val top = 482 + (px - 1) * 160
                ChartPattern.stripes(w / 2 - 6, px) { a,b -> box(a,top,b,top + 100,0) }
                ChartPattern.stripes(100, px) { a,b -> box(w / 2 + 6,top + a,w,top + b,0) }
            }
            label(0, 786, 26, "灰阶  0 – 255   /   RGB 色块")
            ChartPattern.bars(w, ChartPattern.gray) { a,b,c -> box(a,800,b,848,c) }
            ChartPattern.bars(w, ChartPattern.colors) { a,b,c -> box(a,852,b,900,c) }
            canvas.translate(0f, ChartPattern.repeatHeight.toFloat())
        }
        canvas.restore()
    }
}
