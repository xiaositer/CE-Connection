package com.ceconnection.aoa

internal class ChartTimeline(version: Int) {
    private val names = if (version == 2) listOf("静止","缓速","高速","变速","极限") else listOf("静止","缓速")
    val done = 1 + 2 * names.size
    val end = 6000L + (done - 1) * 12000L
    fun label(step: Int) = if (step == 0) "预热" else names[(step-1)%names.size] + (1+(step-1)/names.size)
    fun moving(step: Int) = step in 1 until done && (step-1)%names.size != 0
    fun step(ms: Long): Int = when {
        ms < 6000 -> 0
        ms >= end -> done
        else -> 1 + ((ms - 6000) / 12000).toInt()
    }
    fun position(ms: Long, travel: Int): Int {
        val s = step(ms)
        if (!moving(s)) return 0
        val mode = (s-1)%names.size
        val cycles = when(mode) { 1 -> 2; 2 -> 7; 3 -> 9; else -> 19 }
        val phase = (ms - 6000) * cycles % 12000
        return if (mode == 3)
            (travel * (1 - kotlin.math.cos(Math.PI * phase / 6000)) / 2).toInt()
        else (minOf(phase, 12000 - phase) * travel / 6000).toInt()
    }
}
