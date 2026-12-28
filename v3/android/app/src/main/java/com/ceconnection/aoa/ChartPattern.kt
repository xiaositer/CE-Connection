package com.ceconnection.aoa

internal object ChartPattern {
    val sizes = listOf(12, 16, 20, 24, 32, 40)
    val colors = listOf(0xff0000, 0xffff00, 0x00ff00, 0x00ffff, 0x0000ff, 0xff00ff)
    val gray = List(16) { it * 17 * 0x010101 }
    const val repeatHeight = 920
    const val copies = 8

    inline fun stripes(length: Int, px: Int, paint: (Int, Int) -> Unit) {
        for (start in 0 until length step 2 * px) paint(start, minOf(start + px, length))
    }

    inline fun bars(width: Int, palette: List<Int>, paint: (Int, Int, Int) -> Unit) {
        palette.forEachIndexed { i, color ->
            paint(i * width / palette.size, (i + 1) * width / palette.size, color)
        }
    }
}
