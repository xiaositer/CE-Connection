package com.ceconnection.aoa

import android.app.Activity
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView

/** This window contains only synthetic samples. Never pass it connection or capture data. */
class QualityChartActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val scroll = ScrollView(this).apply {
            isVerticalScrollBarEnabled = false
            overScrollMode = View.OVER_SCROLL_NEVER
            addView(ChartView(context))
        }
        val toolbar = LinearLayout(this)
        fun action(label: String, block: () -> Unit) {
            toolbar.addView(Button(this).apply { text = label; setOnClickListener { block() } },
                LinearLayout.LayoutParams(0, -2, 1f))
        }
        action("返回主界面") { finish() }
        action("回到顶部") { scroll.scrollTo(0, 0) }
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
