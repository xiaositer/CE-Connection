package com.ceconnection.aoa

fun main() {
    check(ChartPattern.gray == List(16) { it * 0x111111 })
    check(ChartPattern.sizes == listOf(12,16,20,24,32,40))
    for (width in listOf(100, 379, 858, 1080, 1440)) {
        for (px in 1..2) {
            val pixels = BooleanArray(width)
            ChartPattern.stripes(width, px) { a,b ->
                check(a % (2 * px) == 0 && b == minOf(a + px, width))
                for (x in a until b) pixels[x] = true
            }
            check(pixels.indices.all { pixels[it] == (it / px % 2 == 0) })
        }
        for (palette in listOf(ChartPattern.colors, ChartPattern.gray)) {
            var next = 0
            ChartPattern.bars(width, palette) { a,b,c ->
                check(a == next && b > a && c in 0..0xffffff)
                next = b
            }
            check(next == width)
        }
    }
    println("ChartPattern checks passed")
}
